import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from app.api import robot_deps
from app.api.robot_runtime import RobotRuntime, RuntimeServices
from app.exceptions.settings import InvalidSettings
from app.managers.file_management.json_data_manager import JsonDataManager
from app.schemas.robot.config import HardwareConfig, PartialHardwareConfig
from app.services.autonomy import (
    NavigationMissionService,
    RobotMode,
    SelectableDriveHardware,
    TopicBus,
    VirtualDriveHardware,
)
from app.services.autonomy.calibration import GuidedCalibrationService
from app.services.autonomy.motion_control_service import ModeTransitionError
from app.services.autonomy.saved_maps import SavedMapStore
from app.services.autonomy.topics import ENCODER_STATE, LIDAR_SCAN, LOCAL_MAP
from tests.services.autonomy.test_navigation_planning import grid
from app.services.control.car_service import CarService
from app.services.control.settings_service import SettingsService


class RobotRuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.config_path = Path(self.directory.name) / "config.json"
        self.baseline = HardwareConfig.model_validate_json(
            (Path(__file__).parents[3] / "config.json").read_text()
        )
        self.config_path.write_text(self.baseline.model_dump_json())
        self.manager = JsonDataManager(str(self.config_path), str(self.config_path))
        self.hardware = MagicMock()
        self.hardware.config = self.baseline.model_copy(deep=True)
        self.hardware.calibration_active = False
        self.hardware.init_hardware.side_effect = lambda *, config, **kwargs: setattr(
            self.hardware, "config", config
        )
        self.settings = SettingsService(self.hardware, self.manager)
        self.bus = TopicBus()
        self.smbus = MagicMock()
        self.drive = SelectableDriveHardware(
            VirtualDriveHardware(), VirtualDriveHardware()
        )
        c, b = self.baseline, self.bus
        steering = robot_deps.build_steering_feedback_service(
            c, self.smbus, topic_bus=b
        )
        motion = robot_deps.build_motion_control_service(c, self.drive, b, steering)
        planning = robot_deps.build_navigation_planning_service(c, b)
        execution = robot_deps.build_navigation_execution_service(
            c, b, motion, planning
        )
        services = RuntimeServices(
            motion,
            steering,
            robot_deps.build_odometry_service(c, b),
            robot_deps.build_localization_sensor_service(c, b, self.smbus),
            robot_deps.build_lidar_safety_service(c, b, motion),
            robot_deps.build_local_mapping_service(c, b),
            planning,
            execution,
            NavigationMissionService(b, planning, execution),
            robot_deps.build_relative_motion_service(c, b, motion),
            robot_deps.build_coherent_simulation_supervisor(c, b),
            robot_deps.build_pose_estimator_supervisor(c, b),
            robot_deps.build_known_world_scan_matcher_supervisor(c, b),
        )
        self.robot = MagicMock(spec=CarService)
        self.robot.px = self.hardware
        self.robot.servo_tuning_active = False
        self.robot.stop_for_settings = AsyncMock()
        self.robot.stop_servo_tuning = AsyncMock()
        self.robot.broadcast = AsyncMock()
        self.guided = GuidedCalibrationService(b, self.hardware, self.settings, motion)
        self.runtime = RobotRuntime(
            services,
            self.robot,
            self.settings,
            self.guided,
            b,
            self.smbus,
            self.drive,
            SavedMapStore(Path(self.directory.name) / "maps"),
        )
        self.guided.apply_settings = self.runtime.merge
        self.addAsyncCleanup(self.runtime.stop)

    def configured(self, *, simulation: bool = False) -> HardwareConfig:
        data = self.baseline.model_dump()
        data["motion_control"].update(
            enabled=True, max_forward_speed_mps=1.0, max_reverse_speed_mps=0.5
        )
        data["ackermann_odometry"].update(
            enabled=True,
            wheelbase_m=0.25,
            wheel_radius_m=0.03,
            encoder_ticks_per_revolution=4096,
            gear_ratio=1,
        )
        data["localization_sensors"]["encoder"] = {
            "enabled": True,
            "sample_frequency_hz": 100,
            "sensors": [
                {"role": "left_wheel", "driver": "mock", "ticks_per_sample": 2}
            ],
        }
        data["localization_sensors"]["lidar"] = {
            "enabled": True,
            "driver": "mock",
            "points_per_scan": 360,
            "distance_m": 1.5,
            "scan_frequency_hz": 10,
        }
        data["local_mapping"]["enabled"] = True
        data["coherent_simulation"]["enabled"] = simulation
        data["pose_estimation"]["enabled"] = simulation
        data["pose_estimation"]["simulation_scan_matching"]["enabled"] = simulation
        return HardwareConfig.model_validate(data)

    async def test_enables_disables_and_reenables_services_without_restart(
        self,
    ) -> None:
        for _ in range(2):
            await self.runtime.save(self.configured())
            services = self.runtime.services
            assert services.motion and services.odometry and services.mapping
            self.assertTrue(services.motion.running)
            self.assertTrue(services.odometry.running)
            self.assertTrue(services.mapping.running)
            self.assertIs(self.guided.motion, services.motion)
            self.assertEqual(services.motion.mode, RobotMode.DISARMED)
            await self.runtime.save(self.baseline)
            self.assertIsNone(self.runtime.services.motion)
            self.assertIsNone(self.runtime.services.mapping)
            self.assertFalse(services.motion.running)
            self.assertFalse(services.mapping.running)
            self.assertEqual(self.bus.stats(LIDAR_SCAN).subscribers, 0)
            self.assertEqual(self.bus.stats(ENCODER_STATE).subscribers, 0)
        self.assertEqual(self.settings.saved_settings, self.baseline)

    async def test_speed_change_preserves_map_sensors_odometry_and_trials(self) -> None:
        await self.runtime.save(self.configured())
        old = self.runtime.services
        trials = self.guided.trials
        assert old.motion
        await old.motion.set_mode(RobotMode.MANUAL)
        old_generation = old.motion.mode_generation
        await self.runtime.merge(
            PartialHardwareConfig.model_validate(
                {"motion_control": {"max_forward_speed_mps": 0.8}}
            )
        )
        new = self.runtime.services
        self.assertIs(new.mapping, old.mapping)
        self.assertIs(new.odometry, old.odometry)
        self.assertIs(new.sensors, old.sensors)
        self.assertIs(self.guided.trials, trials)
        assert new.motion
        self.assertEqual(new.motion.actuation_calibration.max_forward_speed_mps, 0.8)
        self.assertGreater(new.motion.mode_generation, old_generation)
        self.assertEqual(new.motion.mode, RobotMode.DISARMED)
        with self.assertRaises(ModeTransitionError):
            await old.motion.set_mode(RobotMode.MANUAL)

    async def test_failed_sensor_start_restores_file_and_running_services(self) -> None:
        await self.runtime.save(self.configured())
        old = self.runtime.services
        previous = self.config_path.read_bytes()
        with patch.object(robot_deps, "build_localization_sensor_service") as build:
            replacement = MagicMock()
            replacement.start = AsyncMock(side_effect=OSError("sensor disconnected"))
            replacement.stop = AsyncMock()
            replacement.stop_replaced_by = AsyncMock()
            build.return_value = replacement
            with self.assertRaisesRegex(InvalidSettings, "sensor disconnected"):
                await self.runtime.merge(
                    PartialHardwareConfig.model_validate(
                        {
                            "localization_sensors": {
                                "lidar": {"driver": "mock", "distance_m": 2}
                            }
                        }
                    )
                )
        self.assertIs(self.runtime.services, old)
        self.assertEqual(self.config_path.read_bytes(), previous)
        assert old.motion
        self.assertTrue(old.motion.running)
        self.assertEqual(old.motion.mode, RobotMode.DISARMED)
        self.assertFalse(self.runtime.applying)
        self.assertFalse(self.robot.settings_applying)

    async def test_failed_persistence_rolls_back_live_speed(self) -> None:
        await self.runtime.save(self.configured())
        previous = self.settings.saved_settings.model_copy(deep=True)
        old = self.runtime.services
        original = self.settings.persist_applied

        def save(config: HardwareConfig) -> HardwareConfig:
            if config != previous:
                raise OSError("disk full")
            return original(config)

        with patch.object(self.settings, "persist_applied", side_effect=save):
            with self.assertRaisesRegex(InvalidSettings, "disk full"):
                await self.runtime.merge(
                    PartialHardwareConfig.model_validate(
                        {"motion_control": {"max_forward_speed_mps": 0.8}}
                    )
                )
        self.assertIs(self.runtime.services, old)
        self.assertEqual(
            HardwareConfig.model_validate_json(self.config_path.read_text()), previous
        )
        assert old.motion
        self.assertTrue(old.motion.running)
        self.assertEqual(old.motion.mode, RobotMode.DISARMED)

    async def test_switches_physical_and_simulated_publishers(self) -> None:
        await self.runtime.save(self.configured())
        await self.runtime.save(self.configured(simulation=True))
        sim = self.runtime.services
        self.assertTrue(self.drive.simulation_enabled)
        self.assertTrue(sim.simulation.running)
        self.assertTrue(sim.pose.running)
        self.assertTrue(sim.scan_matching.running)
        await asyncio.sleep(0.03)
        self.assertIsNotNone(self.bus.latest(LIDAR_SCAN))
        await self.runtime.save(self.configured())
        self.assertFalse(self.drive.simulation_enabled)
        self.assertFalse(sim.simulation.running)
        self.assertTrue(
            all(
                s.running
                for s in self.runtime.services.sensors.status.sensors
                if s.enabled
            )
        )

    async def test_rejects_active_calibration_without_stopping_it(self) -> None:
        self.hardware.calibration_active = True
        with self.assertRaisesRegex(InvalidSettings, "active calibration"):
            await self.runtime.save(self.configured())
        self.robot.stop_for_settings.assert_not_awaited()
        self.assertEqual(self.config_path.read_text(), self.baseline.model_dump_json())

    async def test_geometry_change_archives_map_and_creates_empty_session(self) -> None:
        await self.runtime.save(self.configured())
        old = self.runtime.services
        assert old.mapping
        source = grid(2, 2)
        old.mapping.load_frozen_grid(source)
        await self.runtime.merge(
            PartialHardwareConfig.model_validate(
                {"ackermann_odometry": {"wheelbase_m": 0.26}}
            )
        )
        saved = self.runtime.maps.list()
        self.assertEqual(len(saved), 1)
        self.assertEqual(self.runtime.maps.load(saved[0].id).grid.data, source.data)
        new = self.runtime.services
        assert new.mapping
        self.assertIsNot(new.mapping, old.mapping)
        self.assertFalse(new.mapping.status.has_map)
        self.assertEqual(new.mapping.status.state.value, "idle")
        latest = self.bus.latest(LOCAL_MAP)
        assert latest
        self.assertTrue(all(cell == -1 for cell in latest.data))

    async def test_disabling_mapping_archives_without_losing_measurements(self) -> None:
        await self.runtime.save(self.configured())
        old = self.runtime.services.mapping
        assert old
        source = grid(2, 2)
        old.load_frozen_grid(source)
        await self.runtime.merge(
            PartialHardwareConfig.model_validate({"local_mapping": {"enabled": False}})
        )
        self.assertIsNone(self.runtime.services.mapping)
        self.assertEqual(len(self.runtime.maps.list()), 1)
        self.assertIsNone(self.bus.latest(LOCAL_MAP))
        self.assertEqual(
            self.settings.saved_settings.ackermann_odometry.wheelbase_m, 0.25
        )

    async def test_archive_failure_keeps_live_map_and_original_settings(self) -> None:
        await self.runtime.save(self.configured())
        old = self.runtime.services
        assert old.mapping
        old.mapping.load_frozen_grid(grid(2, 2))
        with patch.object(
            self.runtime.maps, "save", side_effect=OSError("map disk full")
        ):
            with self.assertRaisesRegex(InvalidSettings, "map disk full"):
                await self.runtime.merge(
                    PartialHardwareConfig.model_validate(
                        {"local_mapping": {"enabled": False}}
                    )
                )
        self.assertIs(self.runtime.services, old)
        self.assertTrue(old.mapping.status.has_map)
        self.assertTrue(self.settings.saved_settings.local_mapping.enabled)

    async def test_matcher_source_change_preserves_pose_estimator_and_map(self) -> None:
        await self.runtime.save(self.configured(simulation=True))
        old = self.runtime.services
        with patch.object(
            robot_deps,
            "build_simulation_world",
            side_effect=AssertionError("unexpected world construction"),
        ):
            data = self.runtime.applied.model_dump()
            data["pose_estimation"]["simulation_scan_matching"]["enabled"] = False
            data["pose_estimation"]["occupancy_map_scan_matching"]["enabled"] = True
            await self.runtime.save(HardwareConfig.model_validate(data))
        self.assertIs(self.runtime.services.mapping, old.mapping)
        self.assertIs(self.runtime.services.pose, old.pose)
        matcher = self.runtime.services.scan_matching.service
        assert matcher
        self.assertEqual(matcher.reference, "occupancy_map")

    async def test_lidar_change_does_not_restart_encoder_or_odometry(self) -> None:
        await self.runtime.save(self.configured())
        old = self.runtime.services
        encoder = old.sensors._publishers["encoder"]
        with patch.object(encoder, "stop", wraps=encoder.stop) as stop:
            await self.runtime.merge(
                PartialHardwareConfig.model_validate(
                    {
                        "localization_sensors": {
                            "lidar": {"driver": "mock", "distance_m": 2}
                        }
                    }
                )
            )
        stop.assert_not_called()
        self.assertIs(self.runtime.services.sensors._publishers["encoder"], encoder)
        self.assertIs(self.runtime.services.odometry, old.odometry)

    async def test_rollback_failure_keeps_control_blocked(self) -> None:
        await self.runtime.save(self.configured())
        old = self.runtime.services
        with patch.object(
            self.settings, "persist_applied", side_effect=OSError("disk offline")
        ):
            with self.assertRaisesRegex(InvalidSettings, "could not be restored"):
                await self.runtime.merge(
                    PartialHardwareConfig.model_validate(
                        {"motion_control": {"max_forward_speed_mps": 0.8}}
                    )
                )
        self.assertTrue(self.robot.settings_applying)
        self.assertIsNotNone(self.runtime.error)
        assert old.motion
        self.assertFalse(old.motion.running)
        with self.assertRaises(InvalidSettings):
            await self.runtime.save(self.baseline)

    async def test_interrupted_hardware_update_finishes_before_rollback(self) -> None:
        import threading

        entered, release = threading.Event(), threading.Event()
        original = self.settings.activate_hardware

        def activate(config: HardwareConfig, *, force: bool = False) -> None:
            if config.motion_control.enabled:
                entered.set()
                release.wait(2)
            original(config, force=force)

        with patch.object(self.settings, "activate_hardware", side_effect=activate):
            task = asyncio.create_task(self.runtime.save(self.configured()))
            self.assertTrue(await asyncio.to_thread(entered.wait, 2))
            task.cancel()
            release.set()
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertEqual(self.settings.saved_settings, self.baseline)
        self.assertIsNone(self.runtime.services.motion)
        self.assertFalse(self.runtime.applying)

    async def test_http_saves_broadcast_applied_settings_and_use_current_services(
        self,
    ) -> None:
        from fastapi import FastAPI
        from httpx import ASGITransport, AsyncClient
        from app.api.control.settings import router as settings_router
        from app.api.control.sensors import router as sensors_router

        app = FastAPI()
        app.state.robot_runtime = self.runtime
        app.include_router(settings_router)
        app.include_router(sensors_router)
        connection = MagicMock(broadcast_json=AsyncMock())
        app.dependency_overrides[robot_deps.get_robot_settings_service] = (
            lambda: self.settings
        )
        app.dependency_overrides[robot_deps.get_connection_manager] = lambda: connection
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://robot"
        ) as client:
            enabled = await client.put(
                "/px/api/settings/config",
                json=self.configured().model_dump(mode="json"),
            )
            self.assertEqual(enabled.status_code, 200, enabled.text)
            status = await client.get("/px/api/map/session")
            self.assertEqual(status.json()["state"], "idle")
            connection.broadcast_json.assert_awaited_once()
            self.assertEqual(
                connection.broadcast_json.call_args.args[0]["payload"], enabled.json()
            )
            disabled = await client.patch(
                "/px/api/settings/config", json={"local_mapping": {"enabled": False}}
            )
            self.assertEqual(disabled.status_code, 200, disabled.text)
            status = await client.get("/px/api/map/session")
            self.assertEqual(status.json()["state"], "disabled")
            self.runtime.applying = True
            busy = await client.get("/px/api/map/session")
            self.assertEqual(busy.status_code, 409)
            self.runtime.applying = False
