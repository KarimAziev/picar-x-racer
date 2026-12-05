import asyncio
import json
import math
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any, List, Tuple, Union, cast
from unittest.mock import AsyncMock

from app.schemas.robot.config import HardwareConfig
from app.services.autonomy import (
    ActuationCalibration,
    HardwareController,
    LinearActuatorTranslator,
    MotionArbiter,
    MotionControlService,
    MotionLimits,
    MotionSource,
    RobotMode,
    SelectableDriveHardware,
    TopicBus,
    VirtualDriveHardware,
)
from app.services.autonomy.topics import MOTION_COMMANDED
from app.services.control.car_service import CarService
from app.types.car import PicarState


class FakePicarxAdapter:
    calibration_active = False

    def __init__(self) -> None:
        self.calls: List[Tuple[str, Union[int, float, None]]] = []
        self._state: PicarState = {
            "speed": 0,
            "direction": 0,
            "steering_servo_angle": 0.0,
            "cam_pan_angle": 0.0,
            "cam_tilt_angle": 0.0,
        }

    @property
    def state(self) -> PicarState:
        return self._state

    def forward(self, speed: int) -> None:
        self.calls.append(("forward", speed))
        self._state["speed"] = speed
        self._state["direction"] = 1

    def backward(self, speed: int) -> None:
        self.calls.append(("backward", speed))
        self._state["speed"] = speed
        self._state["direction"] = -1

    def stop(self) -> None:
        self.calls.append(("stop", None))
        self._state["speed"] = 0
        self._state["direction"] = 0

    def set_dir_servo_angle(self, value: float) -> None:
        self.calls.append(("steer", value))
        self._state["steering_servo_angle"] = value


class TestCarServiceMotionControl(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        config_path = Path(__file__).resolve().parents[4] / "config.json"
        config_data = json.loads(config_path.read_text())
        config_data["motion_control"] = {
            "enabled": True,
            "control_frequency_hz": 20,
            "command_timeout_ms": 250,
            "max_forward_speed_mps": 1.0,
            "max_reverse_speed_mps": 0.5,
        }
        self.config = HardwareConfig.model_validate(config_data)
        self.hardware = FakePicarxAdapter()
        self.virtual_hardware = VirtualDriveHardware()
        self.selectable_hardware = SelectableDriveHardware(
            self.hardware,
            self.virtual_hardware,
        )
        steering_radians = math.radians(30)
        limits = MotionLimits(1.0, 0.5, steering_radians)
        controller = HardwareController(
            self.selectable_hardware,
            LinearActuatorTranslator(
                ActuationCalibration(
                    max_forward_speed_mps=1.0,
                    max_reverse_speed_mps=0.5,
                    max_abs_steering_angle_rad=steering_radians,
                    max_forward_command=100,
                    max_reverse_command=100,
                )
            ),
        )
        self.topic_bus = TopicBus()
        self.motion = MotionControlService(
            MotionArbiter(limits),
            controller,
            topic_bus=self.topic_bus,
            drive_hardware=self.selectable_hardware,
        )
        self.car = CarService.__new__(CarService)
        self.car._shutting_down = False
        self.car.px = cast(Any, self.hardware)
        self.car.config = self.config
        self.car.motion_control_service = self.motion
        self.car._motion_sequences = {}
        self.car._desired_steering_degrees = 0.0
        self.car.max_speed = 80
        self.car.avoid_obstacles_mode = False
        self.car.distance_service = cast(Any, SimpleNamespace(distance=None))
        self.car.auto_measure_distance_mode = False
        self.car.led_blinking = False

    async def asyncSetUp(self) -> None:
        await self.motion.set_mode(RobotMode.MANUAL)
        self.hardware.calls.clear()

    async def test_settings_stop_waits_for_an_in_flight_control_action(self) -> None:
        self.car._avoid_task = None
        await self.car.handle_move({"direction": 1, "speed": 20})
        self.car.settings_applying = True
        async with self.car.command_lock:
            stop = asyncio.create_task(self.car.stop_for_settings())
            await asyncio.sleep(0)
            self.assertFalse(stop.done())
        await stop
        self.assertIn(("stop", None), self.hardware.calls)

    async def test_settings_failure_is_broadcast_as_fault(self) -> None:
        broadcaster = AsyncMock()
        self.car.connection_manager = cast(
            Any, SimpleNamespace(broadcast_json=broadcaster)
        )
        self.car.settings_applying = True
        self.car.settings_error = "Settings could not be restored"
        await self.car.broadcast()
        state = broadcaster.call_args.args[0]["payload"]
        self.assertEqual(state["robotMode"], "fault")
        self.assertEqual(state["motionFault"], "Settings could not be restored")

    async def test_external_actuation_is_broadcast_without_a_control_request(
        self,
    ) -> None:
        broadcaster = AsyncMock()
        self.car.connection_manager = cast(
            Any, SimpleNamespace(broadcast_json=broadcaster)
        )
        self.car.start_state_broadcast()
        try:
            await asyncio.sleep(0.15)
            broadcaster.reset_mock()
            self.hardware.calibration_active = True
            self.hardware.set_dir_servo_angle(17)
            self.hardware.forward(20)
            await asyncio.sleep(0.15)
            payload = broadcaster.call_args.args[0]["payload"]
            self.assertEqual(payload["servoAngle"], 17)
            self.assertEqual(payload["speed"], 20)
            self.assertEqual(payload["robotMode"], "calibration")
            broadcaster.reset_mock()
            await asyncio.sleep(0.15)
            broadcaster.assert_not_called()
            await self.car.broadcast()
            self.assertEqual(broadcaster.call_args.args[0]["payload"]["servoAngle"], 17)
            self.hardware.stop()
            self.hardware.calibration_active = False
            await asyncio.sleep(0.15)
            self.assertEqual(broadcaster.call_args.args[0]["payload"]["speed"], 0)
        finally:
            await self.car.stop_state_broadcast()
        broadcaster.reset_mock()
        self.hardware.set_dir_servo_angle(-10)
        await asyncio.sleep(0.15)
        broadcaster.assert_not_called()

    async def test_watchdog_stop_reaches_broadcast_without_another_request(
        self,
    ) -> None:
        broadcaster = AsyncMock()
        self.car.connection_manager = cast(
            Any, SimpleNamespace(broadcast_json=broadcaster)
        )
        await self.car.handle_move({"direction": 1, "speed": 50})
        await self.car.broadcast(only_changed=True)
        self.assertEqual(broadcaster.call_args.args[0]["payload"]["speed"], 50)
        await asyncio.sleep(0.3)
        await self.motion.step()
        await self.car.broadcast(only_changed=True)
        self.assertEqual(broadcaster.call_args.args[0]["payload"]["speed"], 0)

    async def test_estimated_speed_uses_applied_power_and_survives_broadcast(
        self,
    ) -> None:
        broadcaster = AsyncMock()
        self.car.connection_manager = cast(
            Any, SimpleNamespace(broadcast_json=broadcaster)
        )
        await self.car.handle_move({"direction": 1, "speed": 40})
        await self.car.broadcast()
        payload = json.loads(json.dumps(broadcaster.call_args.args[0]))["payload"]
        self.assertEqual(payload["speed"], 40)
        self.assertEqual(payload["estimatedSpeedMps"], 0.4)
        await self.car.handle_move({"direction": -1, "speed": 40})
        self.assertEqual(self.car.current_state["estimatedSpeedMps"], -0.2)
        await self.car.handle_stop()
        self.assertEqual(self.car.current_state["estimatedSpeedMps"], 0)

    def test_estimated_speed_uses_active_curve_and_unknown_power_is_unavailable(
        self,
    ) -> None:
        self.motion = MotionControlService(
            MotionArbiter(MotionLimits(0.5, 0.4, math.radians(30))),
            HardwareController(
                self.hardware,
                LinearActuatorTranslator(
                    ActuationCalibration(
                        max_forward_speed_mps=0.5,
                        max_reverse_speed_mps=0.4,
                        max_abs_steering_angle_rad=math.radians(30),
                        forward_speed_curve=((20, 0.05), (50, 0.5)),
                        reverse_speed_curve=((20, 0.04), (50, 0.4)),
                    )
                ),
            ),
        )
        self.car.motion_control_service = self.motion
        self.hardware.forward(30)
        self.assertAlmostEqual(self.car.current_state["estimatedSpeedMps"] or 0, 0.2)
        self.hardware.backward(30)
        self.assertAlmostEqual(self.car.current_state["estimatedSpeedMps"] or 0, -0.16)
        self.hardware.forward(60)
        self.assertIsNone(self.car.current_state["estimatedSpeedMps"])
        self.car.motion_control_service = None
        self.assertIsNone(self.car.current_state["estimatedSpeedMps"])

    async def test_limit_presets_follow_running_calibration(self) -> None:
        self.motion = MotionControlService(
            MotionArbiter(MotionLimits(1, 0.5, math.radians(30))),
            HardwareController(
                self.hardware,
                LinearActuatorTranslator(
                    ActuationCalibration(
                        max_forward_speed_mps=1,
                        max_reverse_speed_mps=0.5,
                        max_abs_steering_angle_rad=math.radians(30),
                        forward_speed_curve=((20, 0.1), (30, 0.2), (40, 0.3)),
                        reverse_speed_curve=((20, 0.1), (30, 0.2)),
                    )
                ),
            ),
        )
        self.car.motion_control_service = self.motion
        self.assertEqual(self.car.current_state["allowedSpeedLevels"], [20, 30])
        self.assertEqual(self.car.current_state["maxSpeed"], 30)
        await self.car.handle_max_speed(100)
        self.assertEqual(self.car.max_speed, 30)
        await self.car.handle_max_speed(10)
        self.assertEqual(self.car.max_speed, 20)
        await self.car.handle_max_speed(25)
        self.assertEqual(self.car.max_speed, 20)
        self.car.motion_control_service = None
        self.assertEqual(self.car.allowed_speed_levels, list(range(10, 101, 10)))
        await self.car.handle_max_speed(40)
        self.assertEqual(self.car.current_state["maxSpeed"], 40)

    async def test_stop_interrupts_calibration_without_arming_motion(self):
        self.hardware.calibration_active = True
        self.motion.calibration_active = True
        self.hardware.calls.clear()
        await self.car.handle_stop()
        self.assertEqual(self.hardware.calls, [("stop", None)])

    async def test_manual_percent_command_crosses_si_boundary_without_drift(
        self,
    ) -> None:
        await self.car.handle_move({"direction": 1, "speed": 50})

        self.assertEqual(self.hardware.calls, [("forward", 50)])
        result = self.motion.last_result
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.command.source, MotionSource.MANUAL)
        self.assertEqual(result.command.linear_speed_mps, 0.5)

    async def test_motion_runtime_starts_disarmed(self) -> None:
        await self.car.start_motion_control()
        try:
            self.assertEqual(self.motion.mode, RobotMode.DISARMED)
            self.assertTrue(self.motion.running)
            self.assertIsNotNone(self.motion.last_result)
            assert self.motion.last_result is not None
            self.assertTrue(self.motion.last_result.command.is_stop)
            self.assertEqual(
                self.motion.last_result.command.reason,
                "robot is disarmed",
            )
        finally:
            await self.motion.stop()

    async def test_manual_power_round_trips_through_measured_curves(self) -> None:
        forward = ((20, 0.05856), (30, 0.14475))
        reverse = ((20, 0.06097), (30, 0.14662))
        motion = self.config.motion_control
        self.config.motion_control = motion.model_validate(
            {
                **motion.model_dump(),
                "max_forward_speed_mps": forward[-1][1],
                "max_reverse_speed_mps": reverse[-1][1],
                "forward_speed_curve": [
                    {"power_percent": power, "speed_mps": speed}
                    for power, speed in forward
                ],
                "reverse_speed_curve": [
                    {"power_percent": power, "speed_mps": speed}
                    for power, speed in reverse
                ],
            }
        )
        self.motion = MotionControlService(
            MotionArbiter(
                MotionLimits(forward[-1][1], reverse[-1][1], math.radians(30))
            ),
            HardwareController(
                self.selectable_hardware,
                LinearActuatorTranslator(
                    ActuationCalibration(
                        max_forward_speed_mps=forward[-1][1],
                        max_reverse_speed_mps=reverse[-1][1],
                        max_abs_steering_angle_rad=math.radians(30),
                        forward_speed_curve=forward,
                        reverse_speed_curve=reverse,
                    )
                ),
            ),
        )
        self.car.motion_control_service = self.motion
        self.car.max_speed = 30
        await self.motion.set_mode(RobotMode.MANUAL)
        for direction, operation in [(1, "forward"), (-1, "backward")]:
            for power in (20, 25, 30, 100):
                with self.subTest(direction=direction, power=power):
                    await self.car.handle_stop()
                    self.hardware.calls.clear()
                    await self.car.handle_move({"direction": direction, "speed": power})
                    self.assertEqual(self.hardware.calls, [(operation, min(power, 30))])
            await self.car.handle_move({"direction": direction, "speed": 10})
            self.assertEqual(self.hardware.state["speed"], 0)
        self.car.max_speed = 100
        for direction in (1, -1):
            await self.car.handle_move({"direction": direction, "speed": 100})
            self.assertEqual(self.hardware.state["speed"], 30)

    async def test_repeated_command_refreshes_intent_without_rewriting_hardware(
        self,
    ) -> None:
        await self.car.handle_move({"direction": 1, "speed": 50})
        await self.car.handle_move({"direction": 1, "speed": 50})

        self.assertEqual(self.hardware.calls, [("forward", 50)])
        result = self.motion.last_result
        self.assertIsNotNone(result)
        assert result is not None
        self.assertIsNotNone(result.selected_intent)
        assert result.selected_intent is not None
        self.assertEqual(result.selected_intent.sequence, 2)

    async def test_manual_command_respects_application_speed_limit(self) -> None:
        await self.car.handle_move({"direction": 1, "speed": 100})

        self.assertEqual(self.hardware.calls, [("forward", 80)])
        result = self.motion.last_result
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.command.linear_speed_mps, 0.8)

    async def test_steering_and_stop_also_use_hardware_controller(self) -> None:
        await self.car.handle_move({"direction": 1, "speed": 40})
        self.hardware.calls.clear()

        await self.car.handle_set_servo_dir_angle(15)
        await self.car.handle_stop()

        self.assertEqual(self.hardware.calls[0][0], "steer")
        self.assertAlmostEqual(cast(float, self.hardware.calls[0][1]), 15.0)
        self.assertEqual(self.hardware.calls[-1], ("stop", None))

    async def test_simulated_steering_preserves_virtual_motion_and_ui_state(
        self,
    ) -> None:
        await self.motion.set_simulation_enabled(True)
        await self.motion.set_mode(RobotMode.MANUAL)

        await self.car.handle_move({"direction": 1, "speed": 40})
        await self.car.handle_set_servo_dir_angle(-15)

        self.assertEqual(self.hardware.state["speed"], 0)
        self.assertEqual(self.virtual_hardware.speed, 40)
        self.assertEqual(
            self.virtual_hardware.direction.value,
            "forward",
        )
        self.assertAlmostEqual(self.virtual_hardware.steering_angle_deg, -15)
        self.assertEqual(self.car.current_state["speed"], 40)
        self.assertEqual(self.car.current_state["direction"], 1)
        self.assertAlmostEqual(self.car.current_state["servoAngle"], -15)
        commanded = self.topic_bus.latest(MOTION_COMMANDED)
        self.assertIsNotNone(commanded)
        assert commanded is not None
        self.assertAlmostEqual(commanded.steering_angle_rad, math.radians(-15))

        await self.car.handle_stop()

        self.assertEqual(self.virtual_hardware.speed, 0)
        self.assertEqual(self.car.current_state["speed"], 0)
        self.assertEqual(self.car.current_state["direction"], 0)
        self.assertAlmostEqual(self.car.current_state["servoAngle"], -15)

    async def test_emergency_stop_handler_latches_until_clear(self) -> None:
        await self.car.handle_move({"direction": 1, "speed": 40})

        await self.car.handle_emergency_stop("web operator")

        self.assertEqual(self.motion.mode, RobotMode.ESTOP)
        self.assertEqual(self.motion.estop_reason, "web operator")
        self.assertEqual(self.hardware.calls[-1], ("stop", None))

        await self.car.handle_clear_emergency_stop()

        self.assertEqual(self.motion.mode, RobotMode.DISARMED)

    async def test_safety_modes_cannot_be_selected_through_generic_mode_action(
        self,
    ) -> None:
        for mode in ["estop", "fault"]:
            with self.subTest(mode=mode):
                with self.assertRaisesRegex(ValueError, "dedicated"):
                    await self.car.handle_set_robot_mode(mode)


if __name__ == "__main__":
    unittest.main()
