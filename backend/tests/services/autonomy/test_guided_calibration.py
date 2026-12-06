import asyncio
import json
import math
import unittest
from pathlib import Path
from unittest.mock import MagicMock, AsyncMock

from app.schemas.autonomy import (
    EncoderReading,
    EncoderState,
    LaserScan,
    MessageHeader,
    SteeringPosition,
)
from app.schemas.autonomy.calibration import (
    CalibrationApply,
    CalibrationFinish,
    CalibrationHeartbeat,
    CalibrationStart,
)
from app.schemas.robot.config import HardwareConfig, PartialHardwareConfig
from app.schemas.robot.localization_sensors import (
    AS5600LEncoderConfig,
    AS5048AEncoderConfig,
    MockEncoderConfig,
)
from app.services.autonomy.calibration import (
    CalibrationError,
    GuidedCalibrationService,
    Observation,
    Session,
    config_fingerprint,
    fit_speed,
)
from app.services.autonomy.topic_bus import TopicBus
from app.services.autonomy.motion_control_service import MotionControlService
from app.services.autonomy.messages import RobotMode
from app.services.autonomy.topics import ENCODER_STATE, LIDAR_SCAN, STEERING_POSITION
from app.services.control.settings_service import SettingsService
from app.services.control.calibration_progress import calibration_snapshot


class FakeHardware:
    def __init__(self):
        self.calibration_interrupted = False
        self.owner = None
        self.power = 0
        self.commands: list[tuple[int, float | None]] = []
        self.fail = False

    def acquire_calibration(self, owner: str):
        if self.owner:
            raise RuntimeError("Already owned")
        self.owner = owner
        self.power = 0
        self.calibration_interrupted = False

    def calibration_command(
        self, owner: str, power: int, steering_degrees: float | None = None
    ):
        if owner != self.owner or self.calibration_interrupted or self.fail:
            raise RuntimeError("Hardware unavailable")
        self.power = power
        self.commands.append((power, steering_degrees))

    def release_calibration(self, owner: str):
        if self.owner == owner:
            self.power = 0
            self.owner = None


def configuration() -> HardwareConfig:
    data = json.loads((Path(__file__).resolve().parents[4] / "config.json").read_text())
    data["localization_sensors"]["encoder"] = {
        "enabled": True,
        "sensors": [{"driver": "as5048a", "role": "rear_axle_average"}],
    }
    data["localization_sensors"]["lidar"].update(
        enabled=True, range_min_m=0.05, range_max_m=12
    )
    data["navigation"].update(body_length_m=0.4, body_width_m=0.2, rear_overhang_m=0.1)
    return HardwareConfig.model_validate(data)


def observation(
    t: float, ticks: int = 0, wall: float | None = None, gyro: float | None = None
) -> Observation:
    return Observation(
        t,
        (ticks,),
        round(t * 100),
        wall,
        t if wall is not None else None,
        gyro,
        t if gyro is not None else None,
        None,
    )


class TestGuidedCalibration(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.now = 10.0
        self.config = configuration()
        self.settings = MagicMock(spec=SettingsService)
        self.settings.saved_settings = self.config
        self.hardware = FakeHardware()
        self.bus = TopicBus()
        self.service = GuidedCalibrationService(
            self.bus, self.hardware, self.settings, clock=lambda: self.now
        )
        self.publish()

    async def asyncTearDown(self):
        await self.service.stop()

    async def test_automatic_run_drives_stops_and_records_without_hold(self):
        result = await self.service.start(
            CalibrationStart(
                kind="speed",
                automatic=True,
                clear_path_confirmed=True,
            )
        )
        identifier = result.session_id
        assert identifier is not None
        await self.service.heartbeat(identifier, CalibrationHeartbeat(sequence=1))
        session = self.service.session
        assert session is not None
        await self.service._automatic_tick(session)
        self.assertEqual(self.hardware.power, 20)
        for index in range(1, 46):
            self.now = 10 + index * 0.1
            self.publish(ticks=min(index, 30) * 10, distance=3 - min(index, 30) * 0.02)
            session.observations.append(self.service.observation(self.config))
            await self.service._automatic_tick(session)
            if self.service.session is None:
                break
        self.assertIsNone(self.service.session)
        self.assertEqual(self.hardware.power, 0)
        self.assertTrue(self.service.trials[-1].accepted)
        self.assertAlmostEqual(self.service.trials[-1].mean_speed_mps or 0, 0.2)
        self.assertEqual(self.service.status().max_power_percent, 30)

        from fastapi import FastAPI
        from httpx import ASGITransport, AsyncClient
        from app.api import robot_deps
        from app.api.control.calibration import router

        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[robot_deps.get_guided_calibration_service] = (
            lambda: self.service
        )
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            terminal = await client.post(
                f"/px/api/calibration/{identifier}/heartbeat",
                json={"sequence": 2, "drive": False},
            )
        self.assertEqual(terminal.status_code, 200)
        self.assertFalse(terminal.json()["active"])
        self.assertTrue(terminal.json()["trials"][-1]["accepted"])
        self.assertIsNone(self.hardware.owner)

    async def test_automatic_run_waits_for_client_and_expires_without_heartbeat(self):
        result = await self.service.start(
            CalibrationStart(
                kind="speed",
                automatic=True,
                clear_path_confirmed=True,
            )
        )
        session = self.service.session
        assert session is not None and result.session_id is not None
        await self.service._automatic_tick(session)
        self.assertEqual(self.hardware.power, 0)
        await self.service.heartbeat(
            result.session_id, CalibrationHeartbeat(sequence=1)
        )
        await self.service._automatic_tick(session)
        self.assertEqual(self.hardware.power, 20)
        self.now += 0.4
        self.publish()
        await asyncio.sleep(0.08)
        self.assertEqual(self.hardware.power, 0)
        self.assertIsNone(self.service.session)

    async def test_automatic_boundary_stops_then_records_instead_of_discarding(self):
        result = await self.service.start(
            CalibrationStart(
                kind="speed",
                automatic=True,
                clear_path_confirmed=True,
            )
        )
        assert result.session_id is not None
        await self.service.heartbeat(
            result.session_id, CalibrationHeartbeat(sequence=1)
        )
        session = self.service.session
        assert session is not None
        await self.service._automatic_tick(session)
        for index in range(1, 26):
            self.now = 10 + index * 0.1
            self.publish(ticks=index * 10, distance=1.0 - index * 0.02)
            session.observations.append(self.service.observation(self.config))
        session.heartbeat = self.now
        await asyncio.sleep(0.07)
        self.assertEqual(self.hardware.power, 0)
        self.assertIsNotNone(self.service.session)
        self.assertIsNotNone(session.released)
        self.assertFalse(self.service.trials)

    def test_settling_uses_recent_stationary_readings_after_coasting(self):
        session = self.speed_session()
        session.observations = session.observations[:31]
        session.observations.extend(
            observation(13 + i * 0.1, 300, 3.4 - min(i, 9) * 0.01) for i in range(1, 21)
        )
        self.now = 15
        self.assertTrue(self.service._settled(session))
        trial = self.service.analyze(session, CalibrationFinish())
        self.assertTrue(trial.accepted)
        self.assertAlmostEqual(trial.stopping_distance_m or 0, 0.09)

    async def test_automatic_unsettled_timeout_preserves_rejection(self):
        session = self.speed_session()
        session.request.automatic = True
        session.observations = session.observations[:31]
        self.service.session = session
        self.hardware.acquire_calibration(session.id)
        self.now = 18.1
        await self.service._automatic_tick(session)
        self.assertIsNone(self.service.session)
        self.assertEqual(self.hardware.power, 0)
        self.assertIn("5 seconds", self.service.trials[-1].reason)

    async def test_saved_speed_curves_allow_stopping_at_calibrated_power(self):
        self.config.motion_control = self.config.motion_control.model_validate(
            {
                **self.config.motion_control.model_dump(),
                "max_forward_speed_mps": 0.15,
                "max_reverse_speed_mps": 0.14,
                "forward_speed_curve": [
                    {"power_percent": 20, "speed_mps": 0.06},
                    {"power_percent": 30, "speed_mps": 0.15},
                ],
                "reverse_speed_curve": [
                    {"power_percent": 20, "speed_mps": 0.06},
                    {"power_percent": 30, "speed_mps": 0.14},
                ],
            }
        )
        self.service = GuidedCalibrationService(
            self.bus, self.hardware, self.settings, clock=lambda: self.now
        )
        self.assertEqual(self.service.status("stopping").max_power_percent, 30)
        with self.assertRaisesRegex(CalibrationError, "at or below 30%"):
            await self.service.start(
                CalibrationStart(
                    kind="stopping", power_percent=40, clear_path_confirmed=True
                )
            )
        result = await self.service.start(
            CalibrationStart(
                kind="stopping", power_percent=30, clear_path_confirmed=True
            )
        )
        self.assertTrue(result.active)
        self.assertEqual(self.hardware.power, 0)

    def test_uncalibrated_power_ceiling_starts_at_twenty(self):
        self.assertEqual(self.service.status("speed").max_power_percent, 20)

    async def test_recalibration_can_observe_raw_steering_outside_existing_table(self):
        self.bus.publish(
            STEERING_POSITION,
            SteeringPosition(
                header=MessageHeader(
                    sequence=1,
                    timestamp_monotonic_ns=round(self.now * 1e9),
                    frame_id="base_link",
                ),
                sensor_angle_deg=210,
                wheel_angle_rad=None,
            ),
        )
        self.assertEqual(self.service.observation(self.config).sensor_angle, 210)

    def publish(self, ticks: int = 0, distance: float = 3):
        header = MessageHeader(
            sequence=round(self.now * 100),
            timestamp_monotonic_ns=round(self.now * 1e9),
            frame_id="base_link",
        )
        self.bus.publish(
            ENCODER_STATE,
            EncoderState(
                header=header,
                rear_axle_average=EncoderReading(ticks=ticks, delta_ticks=0),
            ),
        )
        ranges = tuple(
            distance / max(abs(math.cos(math.radians(i))), 0.1)
            for i in range(-180, 180)
        )
        self.bus.publish(
            LIDAR_SCAN,
            LaserScan(
                header=header,
                angle_min_rad=-math.pi,
                angle_max_rad=math.pi - math.pi / 180,
                angle_increment_rad=math.pi / 180,
                range_min_m=0.05,
                range_max_m=50,
                ranges_m=ranges,
            ),
        )

    def session(self, kind="wheel_distance", **kwargs) -> Session:
        request = CalibrationStart.model_validate(
            {"kind": kind, "clear_path_confirmed": True, **kwargs}
        )
        return Session(
            "trial", request, self.config, config_fingerprint(self.config), 10, 10
        )

    async def test_emergency_stop_during_hardware_acquisition_aborts_start(self):
        motion = MagicMock(spec=MotionControlService)
        motion.mode = RobotMode.DISARMED
        motion.autonomy_owner = None
        motion.set_mode = AsyncMock()
        motion.stop = AsyncMock()
        self.service.motion = motion
        acquire = self.hardware.acquire_calibration

        def interrupted_acquire(owner: str):
            acquire(owner)
            motion.mode = RobotMode.ESTOP

        self.hardware.acquire_calibration = interrupted_acquire
        with self.assertRaisesRegex(CalibrationError, "during startup"):
            await self.service.start(
                CalibrationStart(kind="wheel_distance", clear_path_confirmed=True)
            )
        self.assertIsNone(self.hardware.owner)
        self.assertIsNone(self.service.session)
        self.assertEqual(motion.mode, RobotMode.ESTOP)

    async def test_legacy_obstacle_avoidance_blocks_calibration(self):
        self.service.autonomous_active = lambda: True
        with self.assertRaisesRegex(CalibrationError, "Avoid obstacles"):
            await self.service.start(
                CalibrationStart(kind="wheel_distance", clear_path_confirmed=True)
            )
        self.assertIsNone(self.hardware.owner)

    async def test_passive_measurement_does_not_move_steering_or_motors(self):
        result = await self.service.start(
            CalibrationStart(kind="wheel_distance", clear_path_confirmed=True)
        )
        assert result.session_id
        await self.service.heartbeat(
            result.session_id, CalibrationHeartbeat(sequence=1)
        )
        self.assertEqual(self.hardware.commands, [(0, None)])
        with self.assertRaisesRegex(CalibrationError, "motors stopped"):
            await self.service.heartbeat(
                result.session_id, CalibrationHeartbeat(sequence=2, drive=True)
            )
        self.assertEqual(self.hardware.power, 0)

    async def test_exclusive_session_and_explicit_ready_check(self):
        with self.assertRaisesRegex(CalibrationError, "Confirm"):
            await self.service.start(CalibrationStart(kind="wheel_distance"))
        await self.service.start(
            CalibrationStart(kind="wheel_distance", clear_path_confirmed=True)
        )
        with self.assertRaisesRegex(CalibrationError, "Another calibration"):
            await self.service.start(
                CalibrationStart(kind="wheel_distance", clear_path_confirmed=True)
            )

    async def test_powered_trial_without_motion_control_or_odometry(self):
        self.assertFalse(self.config.motion_control.enabled)
        self.assertFalse(self.config.ackermann_odometry.enabled)
        result = await self.service.start(
            CalibrationStart(kind="speed", clear_path_confirmed=True)
        )
        assert result.session_id
        await self.service.heartbeat(
            result.session_id, CalibrationHeartbeat(sequence=1, drive=True)
        )
        self.assertEqual(self.hardware.power, 20)
        await self.service.heartbeat(
            result.session_id, CalibrationHeartbeat(sequence=3, drive=False)
        )
        self.assertEqual(self.hardware.power, 0)
        with self.assertRaisesRegex(CalibrationError, "Out-of-order"):
            await self.service.heartbeat(
                result.session_id, CalibrationHeartbeat(sequence=2, drive=True)
            )
        with self.assertRaisesRegex(CalibrationError, "One movement"):
            await self.service.heartbeat(
                result.session_id, CalibrationHeartbeat(sequence=4, drive=True)
            )
        self.assertEqual(self.hardware.power, 0)

    async def test_late_heartbeat_cannot_revive_drive(self):
        result = await self.service.start(
            CalibrationStart(kind="speed", clear_path_confirmed=True)
        )
        assert result.session_id
        await self.service.heartbeat(
            result.session_id, CalibrationHeartbeat(sequence=1, drive=True)
        )
        self.now += 0.36
        self.publish()
        with self.assertRaisesRegex(CalibrationError, "expired"):
            await self.service.heartbeat(
                result.session_id, CalibrationHeartbeat(sequence=2, drive=True)
            )
        self.assertEqual(self.hardware.power, 0)
        self.assertIsNone(self.service.session)

    async def test_watchdog_stops_when_browser_disappears(self):
        result = await self.service.start(
            CalibrationStart(kind="speed", clear_path_confirmed=True)
        )
        assert result.session_id
        await self.service.heartbeat(
            result.session_id, CalibrationHeartbeat(sequence=1, drive=True)
        )
        self.now += 0.36
        await asyncio.sleep(0.08)
        self.assertEqual(self.hardware.power, 0)
        self.assertIsNone(self.service.session)
        self.assertFalse(self.service.trials[-1].accepted)

    async def test_stale_sensors_stop_before_next_command(self):
        result = await self.service.start(
            CalibrationStart(kind="speed", clear_path_confirmed=True)
        )
        assert result.session_id
        await self.service.heartbeat(
            result.session_id, CalibrationHeartbeat(sequence=1, drive=True)
        )
        self.now += 0.28
        with self.assertRaisesRegex(CalibrationError, "fresh wheel"):
            await self.service.heartbeat(
                result.session_id, CalibrationHeartbeat(sequence=2, drive=True)
            )
        self.assertEqual(self.hardware.power, 0)
        self.assertIsNone(self.service.session)

    async def test_boundary_and_hardware_error_stop_trial(self):
        for hardware_failure in (False, True):
            with self.subTest(hardware_failure=hardware_failure):
                self.publish()
                self.hardware.fail = False
                result = await self.service.start(
                    CalibrationStart(kind="speed", clear_path_confirmed=True)
                )
                assert result.session_id
                await self.service.heartbeat(
                    result.session_id, CalibrationHeartbeat(sequence=1, drive=True)
                )
                if hardware_failure:
                    self.hardware.fail = True
                else:
                    self.publish(distance=0.5)
                with self.assertRaises(CalibrationError):
                    await self.service.heartbeat(
                        result.session_id, CalibrationHeartbeat(sequence=2, drive=True)
                    )
                self.assertEqual(self.hardware.power, 0)
                self.assertIsNone(self.service.session)

    async def test_external_stop_is_not_rearmed(self):
        result = await self.service.start(
            CalibrationStart(kind="speed", clear_path_confirmed=True)
        )
        assert result.session_id
        await self.service.heartbeat(
            result.session_id, CalibrationHeartbeat(sequence=1, drive=True)
        )
        self.hardware.calibration_interrupted = True
        result = await self.service.heartbeat(
            result.session_id, CalibrationHeartbeat(sequence=2, drive=True)
        )
        self.assertFalse(result.active)
        self.assertEqual(self.hardware.power, 0)

    async def test_changed_configuration_invalidates_running_measurement(self):
        await self.service.start(
            CalibrationStart(kind="wheel_distance", clear_path_confirmed=True)
        )
        self.settings.saved_settings = self.config.model_copy(deep=True)
        self.settings.saved_settings.ackermann_odometry.gear_ratio = 2
        await asyncio.sleep(0.08)
        self.assertIsNone(self.service.session)
        self.assertIn("settings changed", self.service.trials[-1].reason)

    async def test_shutdown_releases_hardware(self):
        await self.service.start(
            CalibrationStart(kind="wheel_distance", clear_path_confirmed=True)
        )
        await self.service.stop()
        self.assertIsNone(self.hardware.owner)
        self.assertIsNone(self.service.session)

    def test_power_limit_and_mock_sensor_blockers(self):
        self.config.coherent_simulation.enabled = True
        self.assertIn(
            "Turn off Coherent",
            self.service.blockers(
                CalibrationStart(kind="speed"),
                self.config,
                self.service.observation(self.config),
            )[0],
        )

    async def test_initial_power_limit_is_enforced(self):
        with self.assertRaisesRegex(CalibrationError, "20%"):
            await self.service.start(
                CalibrationStart(
                    kind="speed", power_percent=80, clear_path_confirmed=True
                )
            )

    async def test_serialized_lidar_diagnostics_identify_wall_and_recovery(self):
        ready = self.service.status("speed").model_dump(mode="json")
        self.assertEqual(ready["lidar"]["state"], "ready")
        self.assertGreaterEqual(ready["lidar"]["forward_points"], 7)
        self.assertAlmostEqual(ready["lidar"]["wall_distance_m"], 3)
        self.config.localization_sensors.lidar.transform.yaw_rad = 0.3
        tilted = self.service.status("speed").model_dump(mode="json")
        self.assertEqual(tilted["lidar"]["state"], "angled_wall")
        self.assertAlmostEqual(
            abs(tilted["lidar"]["wall_angle_deg"]), math.degrees(0.3)
        )
        self.assertIn(tilted["lidar"]["message"], tilted["blockers"])
        self.assertIsNone(tilted["wall_distance_m"])
        self.now += 0.4
        stale = self.service.status("speed").model_dump(mode="json")
        self.assertEqual(stale["lidar"]["state"], "stale")
        self.assertIsNone(stale["front_clearance_m"])
        self.assertIsNone(stale["lidar"]["wall_angle_deg"])
        self.config.localization_sensors.lidar.enabled = False
        disabled = self.service.status("speed").lidar
        assert disabled is not None
        self.assertEqual(disabled.state, "disabled")

    async def test_close_rear_obstacle_is_distinct_from_wall_detection(self):
        scan = self.bus.latest(LIDAR_SCAN)
        assert scan is not None
        ranges = list(scan.ranges_m)
        for index in range(15):
            ranges[index] = 0.45
        self.bus.publish(
            LIDAR_SCAN, scan.model_copy(update={"ranges_m": tuple(ranges)})
        )
        status = self.service.status("speed", stop_distance_m=0.65)
        self.assertEqual(status.blockers, [])
        self.assertAlmostEqual(status.rear_clearance_m or 0, 0.45)
        self.assertAlmostEqual(status.wall_distance_m or 0, 3)
        self.service._check_drive(
            self.session("speed", direction="forward", stop_distance_m=0.65)
        )
        with self.assertRaisesRegex(CalibrationError, "stopping boundary"):
            self.service._check_drive(
                self.session("speed", direction="reverse", stop_distance_m=0.65)
            )

    async def test_wall_fit_rejects_stale_or_tilted_plane(self):
        self.assertAlmostEqual(self.service.observation(self.config).wall_m or 0, 3)
        self.config.localization_sensors.lidar.transform.yaw_rad = 0.3
        self.assertIsNone(self.service.observation(self.config).wall_m)
        self.config.localization_sensors.lidar.transform.yaw_rad = 0
        self.now += 0.4
        self.assertIsNone(self.service.observation(self.config).wall_m)

    async def test_wall_fit_accepts_wall_with_distant_edge_returns(self):
        self.config.localization_sensors.lidar.transform.x_m = 0.08779
        self.publish(distance=0.95)
        scan = self.bus.latest(LIDAR_SCAN)
        assert scan is not None
        ranges = list(scan.ranges_m)
        for angle in (-17, -16, -15):
            ranges[180 + angle] = 3.7
        ranges[180 - 18] = math.inf
        self.bus.publish(
            LIDAR_SCAN, scan.model_copy(update={"ranges_m": tuple(ranges)})
        )
        self.assertAlmostEqual(
            self.service.observation(self.config).wall_m or 0, 1.03779
        )
        self.assertEqual(self.service.status("speed").blockers, [])

    async def test_wall_fit_rejects_split_surfaces_and_sparse_returns(self):
        scan = self.bus.latest(LIDAR_SCAN)
        assert scan is not None
        for sparse in (False, True):
            with self.subTest(sparse=sparse):
                ranges = tuple(
                    (
                        (math.inf if abs(angle) > 2 else 1.0)
                        if sparse
                        else (1.0 if angle < 0 else 2.0)
                        / max(math.cos(math.radians(angle)), 0.1)
                    )
                    for angle in range(-180, 180)
                )
                self.bus.publish(
                    LIDAR_SCAN, scan.model_copy(update={"ranges_m": ranges})
                )
                self.assertIsNone(self.service.observation(self.config).wall_m)
                status = self.service.status("speed").model_dump(mode="json")
                self.assertEqual(
                    status["lidar"]["state"],
                    "too_few_points" if sparse else "uneven_wall",
                )
                self.assertIn(status["lidar"]["message"], status["blockers"])

    async def test_wall_fit_keeps_close_obstacle_in_driving_stop_check(self):
        scan = self.bus.latest(LIDAR_SCAN)
        assert scan is not None
        ranges = list(scan.ranges_m)
        ranges[180] = 0.4
        self.bus.publish(
            LIDAR_SCAN, scan.model_copy(update={"ranges_m": tuple(ranges)})
        )
        self.assertAlmostEqual(self.service.observation(self.config).wall_m or 0, 3)
        with self.assertRaisesRegex(CalibrationError, "stopping boundary"):
            self.service._check_drive(self.session("speed"))

    def test_distance_measurement_and_repeatability(self):
        session = self.session()
        session.observations = [observation(10, 0), observation(11, 1000)]
        trial = self.service.analyze(session, CalibrationFinish(measured_distance_m=1))
        self.assertAlmostEqual(trial.distance_per_tick_m or 0, 0.001)
        self.service.trials = [trial, trial.model_copy(update={"id": "second"})]
        update = self.service.proposed_update(
            CalibrationApply(trial_ids=["trial", "second"])
        )
        self.assertAlmostEqual(
            update["ackermann_odometry"]["wheel_radius_m"],
            0.001 * 16384 / (2 * math.pi),
        )
        self.settings.merge_if_current.assert_not_called()
        self.service.trials[1].distance_per_tick_m = 0.002
        with self.assertRaisesRegex(CalibrationError, "5%"):
            self.service.proposed_update(
                CalibrationApply(trial_ids=["trial", "second"])
            )

    def test_rejects_reversed_and_missing_wheel_readings(self):
        session = self.session()
        session.observations = [observation(10, 0), observation(11, -1000)]
        with self.assertRaisesRegex(CalibrationError, "forward"):
            self.service.analyze(session, CalibrationFinish(measured_distance_m=1))
        session.observations = [
            observation(10, 0),
            Observation(11, None, None, None, None, None, None, None),
        ]
        with self.assertRaisesRegex(CalibrationError, "readings stopped"):
            self.service.analyze(session, CalibrationFinish(measured_distance_m=1))

    def test_stationary_bias_uses_distinct_sensor_samples(self):
        session = self.session("imu_bias")
        session.observations = [
            observation(10 + i * 0.05, gyro=0.012) for i in range(81)
        ]
        trial = self.service.analyze(session, CalibrationFinish())
        self.assertAlmostEqual(trial.gyro_bias_radps or 0, 0.012)
        session.observations = [observation(10, gyro=0.012)] * 100
        with self.assertRaisesRegex(CalibrationError, "fresh IMU"):
            self.service.analyze(session, CalibrationFinish())

    def test_stationary_bias_accepts_bounded_magnetic_encoder_noise(self):
        session = self.session("imu_bias")
        session.observations = [
            observation(10 + i * 0.05, ticks=(-5, 9, 0)[i % 3], gyro=-0.034)
            for i in range(81)
        ]
        trial = self.service.analyze(session, CalibrationFinish())
        self.assertAlmostEqual(trial.gyro_bias_radps or 0, -0.034)

    def test_stationary_bias_rejects_excursion_even_when_wheels_return(self):
        session = self.session("imu_bias")
        session.observations = [
            observation(10 + i * 0.05, ticks=min(i, 80 - i), gyro=0.012)
            for i in range(81)
        ]
        with self.assertRaisesRegex(CalibrationError, "wheels moved"):
            self.service.analyze(session, CalibrationFinish())

    def test_distance_accepts_noise_but_rejects_accumulated_reversal(self):
        session = self.session()
        for samples, accepted in (
            ([0, -5, 9, 1000, 995, 1000], True),
            ([0, 1000, 990, 980, 970, 1100], False),
        ):
            with self.subTest(samples=samples):
                session.observations = [
                    observation(10 + i * 0.05, ticks=value)
                    for i, value in enumerate(samples)
                ]
                if accepted:
                    trial = self.service.analyze(
                        session, CalibrationFinish(measured_distance_m=1)
                    )
                    self.assertAlmostEqual(trial.distance_per_tick_m or 0, 0.001)
                else:
                    with self.assertRaisesRegex(CalibrationError, "backward movement"):
                        self.service.analyze(
                            session, CalibrationFinish(measured_distance_m=1)
                        )

    def test_distance_tolerates_stationary_jitter_throughout_magnetic_trials(self):
        for sensor in (
            AS5048AEncoderConfig(role="rear_axle_average"),
            AS5600LEncoderConfig(role="rear_axle_average"),
        ):
            with self.subTest(driver=sensor.driver):
                self.config.localization_sensors.encoder.sensors = [sensor]
                session = self.session()
                samples = [453688]
                for offset in (0, 500, 1000):
                    samples.extend(
                        453688 + offset + jitter
                        for jitter in [0, 5, 1, -3, -9, 0, 9, 0, -9, 0] * 20
                    )
                session.observations = [
                    observation(10 + i * 0.05, ticks=value)
                    for i, value in enumerate(samples)
                ]
                trial = self.service.analyze(
                    session, CalibrationFinish(measured_distance_m=1)
                )
                self.assertTrue(trial.accepted)
                self.assertAlmostEqual(trial.distance_per_tick_m or 0, 0.001)

    def test_distance_reversal_allowance_scales_with_trial_counts(self):
        session = self.session()
        for excursion, accepted in ((100, True), (101, False)):
            with self.subTest(excursion=excursion):
                # Small individual negative steps must still expose a real reversal.
                samples = [0, 5000, *range(4999, 5000 - excursion - 1, -1), 10000]
                session.observations = [
                    observation(10 + i * 0.05, ticks=value)
                    for i, value in enumerate(samples)
                ]
                if accepted:
                    trial = self.service.analyze(
                        session, CalibrationFinish(measured_distance_m=1)
                    )
                    self.assertAlmostEqual(trial.distance_per_tick_m or 0, 0.0001)
                else:
                    with self.assertRaisesRegex(CalibrationError, "backward movement"):
                        self.service.analyze(
                            session, CalibrationFinish(measured_distance_m=1)
                        )

    def test_distance_checks_each_wheel_with_its_own_noise_allowance(self):
        self.config.localization_sensors.encoder.sensors = [
            AS5600LEncoderConfig(role="right_wheel"),
            AS5048AEncoderConfig(role="left_wheel"),
        ]
        for right_excursion, accepted in ((18, True), (19, False)):
            with self.subTest(right_excursion=right_excursion):
                session = self.session()
                session.observations = [
                    Observation(10 + i * 0.05, ticks, i, None, None, None, None, None)
                    for i, ticks in enumerate(
                        [(0, 0), (500, 500), (477, 500 - right_excursion), (1000, 1000)]
                    )
                ]
                if accepted:
                    self.assertTrue(
                        self.service.analyze(
                            session, CalibrationFinish(measured_distance_m=1)
                        ).accepted
                    )
                else:
                    with self.assertRaisesRegex(CalibrationError, "backward movement"):
                        self.service.analyze(
                            session, CalibrationFinish(measured_distance_m=1)
                        )

    def test_stationary_noise_limit_matches_each_encoder_resolution_and_role(self):
        self.config.localization_sensors.encoder.sensors = [
            AS5600LEncoderConfig(role="right_wheel"),
            AS5048AEncoderConfig(role="left_wheel"),
        ]
        session = self.session("imu_bias")
        for right_excursion, accepted in ((6, True), (7, False)):
            with self.subTest(right_excursion=right_excursion):
                session.observations = [
                    Observation(
                        10 + i * 0.05,
                        (23 if i % 2 else 0, right_excursion if i % 2 else 0),
                        i,
                        None,
                        None,
                        0.012,
                        10 + i * 0.05,
                        None,
                    )
                    for i in range(81)
                ]
                if accepted:
                    self.assertTrue(
                        self.service.analyze(session, CalibrationFinish()).accepted
                    )
                else:
                    with self.assertRaisesRegex(CalibrationError, "wheels moved"):
                        self.service.analyze(session, CalibrationFinish())

    def test_non_magnetic_encoder_does_not_get_noise_allowance(self):
        self.config.localization_sensors.encoder.sensors = [
            MockEncoderConfig(role="rear_axle_average"),
        ]
        session = self.session("imu_bias")
        session.observations = [
            observation(10 + i * 0.05, ticks=i % 2, gyro=0.012) for i in range(81)
        ]
        with self.assertRaisesRegex(CalibrationError, "wheels moved"):
            self.service.analyze(session, CalibrationFinish())

    def test_stationary_bias_rejects_gaps_and_sensor_count_changes(self):
        session = self.session("imu_bias")
        session.observations = [
            observation(10 + i * 0.05, gyro=0.012) for i in range(81)
        ]
        for ticks, message in ((None, "readings stopped"), ((0, 0), "sensors changed")):
            session.observations[40] = Observation(
                12, ticks, 40, None, None, 0.012, 12, None
            )
            with self.assertRaisesRegex(CalibrationError, message):
                self.service.analyze(session, CalibrationFinish())

    def speed_session(self, reverse=False) -> Session:
        session = self.session("speed", direction="reverse" if reverse else "forward")
        session.drive_started, session.released = 10, 13
        sign = 1 if reverse else -1
        session.observations = [
            observation(
                10 + i * 0.1,
                int(min(i, 30) * 10 * -sign),
                4 + sign * 0.2 * min(i * 0.1, 3),
            )
            for i in range(41)
        ]
        self.now = 14
        return session

    def test_speed_uses_distance_and_sensor_time_in_both_directions(self):
        for reverse in (False, True):
            trial = self.service.analyze(
                self.speed_session(reverse), CalibrationFinish()
            )
            self.assertAlmostEqual(trial.mean_speed_mps or 0, 0.2)
            self.assertAlmostEqual(trial.minimum_speed_mps or 0, 0.2)
            self.assertAlmostEqual(trial.maximum_speed_mps or 0, 0.2)

    def test_wrong_motor_direction_does_not_unlock_higher_power(self):
        session = self.speed_session()
        session.request.direction = "reverse"
        with self.assertRaisesRegex(CalibrationError, "opposite"):
            self.service.analyze(session, CalibrationFinish())

    def heading_run(self, direction: str, speed: float):
        session = self.session("speed", direction=direction)
        session.drive_started = 10
        session.released = 13
        transform = self.config.localization_sensors.lidar.transform
        transform.x_m, transform.y_m, transform.yaw_rad = 0.09, -0.03, 0.12
        session.config = self.config.model_copy(deep=True)
        sign = 1 if direction == "forward" else -1
        rate = 0.04
        for index in range(51):
            t = index * 0.1
            moving_t = min(t, 3)
            heading = rate * moving_t
            world_x = sign * speed * math.sin(heading) / rate
            laser_x = (
                world_x
                + transform.x_m * math.cos(heading)
                - transform.y_m * math.sin(heading)
            )
            self.now = 10 + t
            self.publish(ticks=round(sign * speed * moving_t * 10000))
            scan = self.bus.latest(LIDAR_SCAN)
            assert scan is not None
            ranges = []
            for ray in range(len(scan.ranges_m)):
                world_angle = (
                    heading
                    + transform.yaw_rad
                    + scan.angle_min_rad
                    + ray * scan.angle_increment_rad
                )
                cosine = math.cos(world_angle)
                ranges.append((4 - laser_x) / cosine if cosine > 0.01 else math.inf)
            self.bus.publish(
                LIDAR_SCAN, scan.model_copy(update={"ranges_m": tuple(ranges)})
            )
            session.observations.append(self.service.observation(self.config))
        return session

    async def test_speed_measurement_compensates_small_heading_drift_in_both_directions(
        self,
    ):
        for direction in ("forward", "reverse"):
            with self.subTest(direction=direction):
                session = self.heading_run(direction, 0.06)
                trial = self.service.analyze(session, CalibrationFinish())
                self.assertTrue(trial.accepted)
                self.assertAlmostEqual(trial.mean_speed_mps or 0, 0.06, places=4)
                self.assertLess(
                    (trial.maximum_speed_mps or 0) - (trial.minimum_speed_mps or 0),
                    0.001,
                )
                self.assertLess(trial.stopping_distance_m or 0, 0.001)

    async def test_rotation_alone_cannot_be_accepted_as_travel(self):
        session = self.heading_run("reverse", 0)
        with self.assertRaisesRegex(CalibrationError, "No measurable movement"):
            self.service.analyze(session, CalibrationFinish())

    async def test_single_level_refinement_preserves_saved_points_and_checks_monotonicity(
        self,
    ):
        data = self.config.motion_control.model_dump()
        data.update(
            {
                f"{direction}_speed_curve": [
                    {"power_percent": power, "speed_mps": power * 0.01}
                    for power in (20, 30, 50)
                ]
                for direction in ("forward", "reverse")
            }
        )
        data.update(max_forward_speed_mps=0.5, max_reverse_speed_mps=0.5)
        self.config.motion_control = type(self.config.motion_control).model_validate(
            data
        )
        self.config.calibration_progress["speed"] = calibration_snapshot(
            self.config, "speed"
        )
        session = self.session("speed", direction="reverse", power_percent=40)
        self.service.trials = [
            self.service._trial(session, True, "Measured", mean_speed_mps=0.4)
            for _ in range(2)
        ]
        self.service.trials[1].id = "repeat"
        selection = CalibrationApply(
            trial_ids=[trial.id for trial in self.service.trials]
        )
        result = self.service.proposed_update(selection)["motion_control"]
        self.assertEqual(
            [point["power_percent"] for point in result["forward_speed_curve"]],
            [20, 30, 50],
        )
        self.assertEqual(
            [point["power_percent"] for point in result["reverse_speed_curve"]],
            [20, 30, 40, 50],
        )
        self.assertEqual(result["max_reverse_speed_mps"], 0.5)
        for trial in self.service.trials:
            trial.mean_speed_mps = 0.2
        with self.assertRaisesRegex(CalibrationError, "increas"):
            self.service.proposed_update(selection)
        for trial in self.service.trials:
            trial.mean_speed_mps = 0.4

        async def apply_settings(
            changes: PartialHardwareConfig, *, calibration_step=None, expected=None
        ) -> PartialHardwareConfig:
            self.config.motion_control = self.config.motion_control.model_validate(
                {
                    **self.config.motion_control.model_dump(),
                    **changes.model_dump(exclude_unset=True)["motion_control"],
                }
            )
            self.config.calibration_progress["speed"] = calibration_snapshot(
                self.config, "speed"
            )
            return changes

        self.service.apply_settings = apply_settings
        applied = await self.service.apply(selection)
        self.assertTrue(applied.speed_curves_reusable)
        self.assertEqual(
            [p.power_percent for p in self.config.motion_control.reverse_speed_curve],
            [20, 30, 40, 50],
        )

        # New trials can match the current setup while persisted curves do not.
        self.config.steering_servo.calibration_offset = (
            self.config.steering_servo.calibration_offset or 0
        ) + 1
        self.service.trials = [
            self.service._trial(
                self.session("speed", direction="reverse", power_percent=40),
                True,
                "Measured",
                mean_speed_mps=0.4,
            ).model_copy(update={"id": f"fresh-{n}"})
            for n in range(2)
        ]
        self.assertFalse(self.service.status().speed_curves_reusable)
        with self.assertRaisesRegex(CalibrationError, "at least two power levels"):
            self.service.proposed_update(
                CalibrationApply(trial_ids=[t.id for t in self.service.trials])
            )

    def test_speed_curve_requires_repeat_trials_and_increasing_levels(self):
        trial = self.service.analyze(self.speed_session(), CalibrationFinish())
        self.service.trials = [
            trial.model_copy(
                update={
                    "id": f"{direction}-{power}-{n}",
                    "direction": direction,
                    "power_percent": power,
                    "mean_speed_mps": power * 0.01,
                }
            )
            for direction in ("forward", "reverse")
            for power in (20, 30)
            for n in (1, 2)
        ]
        update = self.service.proposed_update(
            CalibrationApply(trial_ids=[t.id for t in self.service.trials])
        )
        self.assertEqual(update["motion_control"]["max_forward_speed_mps"], 0.3)
        self.assertEqual(
            update["motion_control"]["reverse_speed_curve"][0]["power_percent"], 20
        )
        with self.assertRaisesRegex(CalibrationError, "two trials"):
            self.service.proposed_update(
                CalibrationApply(trial_ids=[t.id for t in self.service.trials[:-1]])
            )

    def test_review_rejects_trials_from_different_settings(self):
        trial = self.service.analyze(self.speed_session(), CalibrationFinish())
        self.service.trials = [trial]
        self.config.ackermann_odometry.gear_ratio = 2
        with self.assertRaisesRegex(CalibrationError, "settings changed"):
            self.service.proposed_update(CalibrationApply(trial_ids=[trial.id]))

    async def test_apply_saves_reviewed_measurement_without_enabling_features(self):
        session = self.session("imu_bias")
        trial = self.service._trial(session, True, "Measured", gyro_bias_radps=0.012)
        self.service.trials = [trial, trial.model_copy(update={"id": "repeat"})]
        saved = PartialHardwareConfig.model_validate(
            {"pose_estimation": {"imu_yaw_bias_radps": 0.012}}
        )
        apply_settings = AsyncMock(return_value=saved)
        self.service.apply_settings = apply_settings
        result = await self.service.apply(
            CalibrationApply(trial_ids=[trial.id, "repeat"])
        )
        apply_settings.assert_awaited_once_with(
            saved, expected=self.config, calibration_step="imu_bias"
        )
        self.assertEqual(
            result.saved_config, {"pose_estimation": {"imu_yaw_bias_radps": 0.012}}
        )
        self.assertFalse(self.config.pose_estimation.enabled)

    async def test_speed_apply_reuses_highest_power_coasting_for_stopping_review(self):
        self.service.trials = [
            self.service._trial(
                self.session("speed", direction=direction, power_percent=power),
                True,
                "Measured",
                mean_speed_mps=power / 100,
                stopping_distance_m=0.03,
            ).model_copy(update={"id": f"{direction}-{power}-{n}"})
            for direction in ("forward", "reverse")
            for power in (20, 30, 40, 50)
            for n in (1, 2)
        ]

        async def apply_settings(
            changes: PartialHardwareConfig, *, calibration_step=None, expected=None
        ) -> PartialHardwareConfig:
            self.config.motion_control = self.config.motion_control.model_validate(
                {
                    **self.config.motion_control.model_dump(),
                    **changes.model_dump(exclude_unset=True)["motion_control"],
                }
            )
            return changes

        self.service.apply_settings = apply_settings
        await self.service.apply(
            CalibrationApply(trial_ids=[t.id for t in self.service.trials])
        )
        stopping = [t for t in self.service.trials if t.kind == "stopping"]
        self.assertEqual(len(stopping), 4)
        self.assertTrue(
            all(
                t.power_percent == 50
                and t.config_fingerprint == config_fingerprint(self.config)
                for t in stopping
            )
        )
        proposal = self.service.proposed_update(
            CalibrationApply(trial_ids=[t.id for t in stopping])
        )
        self.assertGreaterEqual(
            proposal["lidar_safety"]["stop_distance_m"], 0.3 + 0.03 + 0.5 * 0.35 + 0.1
        )

    async def test_apply_failure_preserves_trials(self):
        session = self.session("imu_bias")
        trial = self.service._trial(session, True, "Measured", gyro_bias_radps=0.012)
        self.service.trials = [trial, trial.model_copy(update={"id": "repeat"})]
        motion = MagicMock(spec=MotionControlService)
        motion.set_mode = AsyncMock()
        motion.calibration_active = False
        self.service.motion = motion
        self.service.apply_settings = AsyncMock(side_effect=RuntimeError("disk full"))
        trials = list(self.service.trials)
        with self.assertRaisesRegex(RuntimeError, "disk full"):
            await self.service.apply(CalibrationApply(trial_ids=[trial.id, "repeat"]))
        self.assertFalse(motion.calibration_active)
        self.assertEqual(self.service.trials, trials)

    def test_stopping_review_includes_body_response_margin_and_rejects_lower_speed(
        self,
    ):
        self.config.motion_control.max_forward_speed_mps = 0.2
        self.config.motion_control.max_reverse_speed_mps = 0.2
        self.config.lidar_safety.stop_distance_m = 1
        self.config.lidar_safety.slow_distance_m = 2
        trials = []
        for direction in ("forward", "reverse"):
            session = self.session("stopping", direction=direction)
            for n in range(2):
                trials.append(
                    self.service._trial(
                        session,
                        True,
                        "Measured",
                        mean_speed_mps=0.2,
                        stopping_distance_m=0.03,
                    ).model_copy(update={"id": f"{direction}{n}"})
                )
        self.service.trials = trials
        selection = CalibrationApply(trial_ids=[t.id for t in trials])
        self.assertEqual(
            self.service.proposed_update(selection),
            {"lidar_safety": {"stop_distance_m": 1, "slow_distance_m": 2}},
        )
        trials[0].mean_speed_mps = 0.1
        with self.assertRaisesRegex(CalibrationError, "highest calibrated speed"):
            self.service.proposed_update(selection)

    async def test_failed_hardware_stop_latches_calibration_fault(self):
        status = await self.service.start(
            CalibrationStart(kind="wheel_distance", clear_path_confirmed=True)
        )
        assert status.session_id
        self.hardware.release_calibration = MagicMock(
            side_effect=RuntimeError("bus failed")
        )
        with self.assertRaisesRegex(CalibrationError, "stop could not be confirmed"):
            await self.service.cancel(status.session_id)
        with self.assertRaisesRegex(CalibrationError, "Disconnect motor power"):
            await self.service.start(
                CalibrationStart(kind="wheel_distance", clear_path_confirmed=True)
            )

    def test_steering_table_detects_reversed_sensor_direction(self):
        self.config.localization_sensors.steering.center_angle_deg = 180
        session = self.session("steering_range")
        self.service.trials = [
            self.service._trial(
                session,
                True,
                "Measured",
                sensor_angle_deg=180 - angle,
                steering_degrees=angle,
            ).model_copy(update={"id": str(angle)})
            for angle in (-20, 0, 20)
        ]
        update = self.service.proposed_update(
            CalibrationApply(trial_ids=[t.id for t in self.service.trials])
        )
        steering = update["localization_sensors"]["steering"]
        PartialHardwareConfig.model_validate(update)
        self.assertTrue(steering["invert_direction"])
        self.assertAlmostEqual(
            steering["calibration_points"][0]["wheel_angle_rad"], math.radians(-20)
        )
        self.assertEqual(steering["calibration_points"][0]["sensor_offset_deg"], -20)

    def test_steering_center_handles_reversed_servo(self):
        for reverse, mode, expected in (
            (False, "sum", 5),
            (True, "sum", -5),
            (False, "negative", -5),
            (True, "negative", 5),
        ):
            self.config.steering_servo = self.config.steering_servo.model_validate(
                {
                    **self.config.steering_servo.model_dump(),
                    "reverse": reverse,
                    "calibration_mode": mode,
                    "calibration_offset": 0,
                }
            )
            session = self.session("steering_center")
            self.service.trials = [
                self.service._trial(
                    session, True, "Measured", sensor_angle_deg=180, steering_degrees=5
                )
            ]
            update = self.service.proposed_update(
                CalibrationApply(trial_ids=[session.id])
            )
            self.assertEqual(update["steering_servo"]["calibration_offset"], expected)
            PartialHardwareConfig.model_validate(update)

    def test_distance_fit_handles_irregular_timestamps(self):
        self.assertAlmostEqual(
            fit_speed([(10, 3), (10.1, 2.98), (10.7, 2.86), (11, 2.8)]), -0.2
        )
