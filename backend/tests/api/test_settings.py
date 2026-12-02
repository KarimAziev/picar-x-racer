import json
import math
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from app.api import robot_deps, runtime_deps
from app.api.robot_runtime import RobotRuntime
from app.control_server import app as control_app
from app.exceptions.settings import InvalidSettings
from app.schemas.robot.config import HardwareConfig, PartialHardwareConfig
from app.schemas.robot.navigation import NavigationConfig
from app.services.autonomy import TopicBus
from app.services.connection_service import ConnectionService
from app.services.control.settings_service import SettingsService
from fastapi.testclient import TestClient
from pydantic import ValidationError


class TestPartialRobotSettings(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        config_path = Path(__file__).resolve().parents[3] / "config.json"
        with config_path.open() as config_file:
            cls.config = json.load(config_file)

    def setUp(self) -> None:
        self.settings_service = Mock(spec=SettingsService)
        self.runtime = Mock(spec=RobotRuntime)
        self.runtime.merge = AsyncMock(side_effect=lambda settings, **kwargs: settings)
        self.runtime.save = AsyncMock(side_effect=lambda settings: settings)
        control_app.dependency_overrides[runtime_deps.get_runtime] = (
            lambda: self.runtime
        )
        self.connection_service = Mock(spec=ConnectionService)
        self.connection_service.broadcast_json = AsyncMock()
        control_app.dependency_overrides[robot_deps.get_robot_settings_service] = (
            lambda: self.settings_service
        )
        control_app.dependency_overrides[robot_deps.get_connection_manager] = (
            lambda: self.connection_service
        )
        self.client = TestClient(control_app)

    def tearDown(self) -> None:
        control_app.dependency_overrides.clear()

    def test_accepts_camera_pan_servo_without_batteries(self) -> None:
        response = self.client.patch(
            "/px/api/settings/config",
            json={"cam_pan_servo": self.config["cam_pan_servo"]},
        )

        self.assertEqual(response.status_code, 200, response.text)
        submitted = self.runtime.merge.call_args.args[0]
        self.assertEqual(submitted.model_fields_set, {"cam_pan_servo"})
        self.connection_service.broadcast_json.assert_awaited_once()

    def test_rejects_explicit_null_batteries(self) -> None:
        with self.assertRaisesRegex(ValidationError, "Batteries must be a list"):
            PartialHardwareConfig.model_validate({"batteries": None})

        response = self.client.patch(
            "/px/api/settings/config", json={"batteries": None}
        )

        self.assertEqual(response.status_code, 422, response.text)
        self.runtime.merge.assert_not_called()

    def test_mapping_patch_response_preserves_untouched_configuration(self) -> None:
        settings = {
            name: {**self.config[name], "enabled": False}
            for name in (
                "motion_control",
                "ackermann_odometry",
                "local_mapping",
                "lidar_safety",
                "coherent_simulation",
                "pose_estimation",
            )
        }
        response = self.client.patch("/px/api/settings/config", json=settings)

        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(set(payload), set(settings))
        self.connection_service.broadcast_json.assert_awaited_once_with(
            {"type": "robot_partial_settings", "payload": payload}
        )
        merged = {**self.config, **payload}
        for name in self.config.keys() - settings.keys():
            self.assertEqual(merged[name], self.config[name], name)
        for name in settings:
            self.assertFalse(merged[name]["enabled"])

    def test_partial_response_preserves_explicit_null_and_empty_values(self) -> None:
        settings = {"led": None, "batteries": []}
        response = self.client.patch("/px/api/settings/config", json=settings)

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), settings)
        self.connection_service.broadcast_json.assert_awaited_once_with(
            {"type": "robot_partial_settings", "payload": settings}
        )

    def test_partial_response_includes_runtime_added_calibration_progress(self) -> None:
        applied = PartialHardwareConfig.model_validate(
            {
                "local_mapping": {"enabled": False},
                "calibration_progress": {},
            }
        )
        self.runtime.merge.side_effect = None
        self.runtime.merge.return_value = applied
        response = self.client.patch(
            "/px/api/settings/config", json={"local_mapping": {"enabled": False}}
        )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            response.json(), applied.model_dump(mode="json", exclude_unset=True)
        )
        self.assertIn("calibration_progress", response.json())
        self.connection_service.broadcast_json.assert_awaited_once_with(
            {"type": "robot_partial_settings", "payload": response.json()}
        )

    def test_mounting_guide_patch_supplies_driver_and_completion_step(self) -> None:
        self.runtime.merge.side_effect = lambda settings, **kwargs: settings
        response = self.client.patch(
            "/px/api/settings/config?calibration_step=imu_mount",
            json={
                "localization_sensors": {
                    "imu": {"driver": "lsm9ds1", "transform": {"z_m": 0.0438}}
                }
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(
            self.runtime.merge.call_args.kwargs,
            {"calibration_step": "imu_mount"},
        )
        self.connection_service.broadcast_json.assert_awaited_once()

    def test_settings_patch_cannot_mark_a_trial_based_guide_complete(self) -> None:
        response = self.client.patch(
            "/px/api/settings/config?calibration_step=speed",
            json={"motion_control": {"enabled": False}},
        )
        self.assertEqual(response.status_code, 422, response.text)
        self.runtime.merge.assert_not_called()

    def test_reports_partial_hardware_configuration_conflict(self) -> None:
        self.runtime.merge.side_effect = InvalidSettings(
            "Conflicting configurations for shared PWM device"
        )

        response = self.client.patch(
            "/px/api/settings/config",
            json={"cam_pan_servo": self.config["cam_pan_servo"]},
        )

        self.assertEqual(response.status_code, 409, response.text)
        self.assertIn("Conflicting configurations", response.json()["detail"])
        self.connection_service.broadcast_json.assert_not_awaited()

    def test_reports_full_hardware_initialization_failure(self) -> None:
        self.runtime.save.side_effect = InvalidSettings(
            "Unable to apply hardware settings: device offline"
        )

        response = self.client.put(
            "/px/api/settings/config",
            json=self.config,
        )

        self.assertEqual(response.status_code, 409, response.text)
        self.assertIn("device offline", response.json()["detail"])
        self.connection_service.broadcast_json.assert_not_awaited()


class TestSimulationSettingsHotReload(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        config_path = Path(__file__).resolve().parents[3] / "config.json"
        cls.root_config = json.loads(config_path.read_text())

    def make_configs(self) -> tuple[HardwareConfig, HardwareConfig]:
        physical_data = deepcopy(self.root_config)
        physical_data["motion_control"] = {
            "enabled": True,
            "control_frequency_hz": 20,
            "command_timeout_ms": 250,
            "max_forward_speed_mps": 1.0,
            "max_reverse_speed_mps": 0.5,
        }
        physical_data["ackermann_odometry"] = {
            "enabled": True,
            "wheelbase_m": 0.25,
            "wheel_radius_m": 0.03,
            "encoder_ticks_per_revolution": 4096,
            "gear_ratio": 1.0,
            "max_steering_age_ms": 250,
        }
        physical_data["localization_sensors"]["encoder"] = {
            "enabled": True,
            "sample_frequency_hz": 100,
            "sensors": [
                {
                    "role": "left_wheel",
                    "driver": "mock",
                    "ticks_per_sample": 2,
                }
            ],
        }
        physical_data["localization_sensors"]["lidar"] = {
            "enabled": True,
            "driver": "mock",
            "points_per_scan": 360,
            "distance_m": 1.5,
            "scan_frequency_hz": 10,
        }
        physical_data["local_mapping"] = {"enabled": True}
        simulated_data = deepcopy(physical_data)
        simulated_data["coherent_simulation"]["enabled"] = True
        simulated_data["pose_estimation"]["enabled"] = True
        simulated_data["pose_estimation"]["simulation_scan_matching"]["enabled"] = True
        return (
            HardwareConfig.model_validate(physical_data),
            HardwareConfig.model_validate(simulated_data),
        )

    def test_mapping_builder_tracks_pose_estimation_preference(self) -> None:
        physical_config, simulated_config = self.make_configs()

        raw_mapping = robot_deps.build_local_mapping_service(
            physical_config, TopicBus()
        )
        fused_mapping = robot_deps.build_local_mapping_service(
            simulated_config, TopicBus()
        )

        self.assertIsNotNone(raw_mapping)
        self.assertIsNotNone(fused_mapping)
        assert raw_mapping is not None
        assert fused_mapping is not None
        self.assertEqual(raw_mapping.status.preferred_pose_source.value, "odometry")
        self.assertEqual(
            fused_mapping.status.preferred_pose_source.value,
            "localization",
        )

    def test_simulator_checks_larger_of_body_envelope_and_legacy_radius(self) -> None:
        _, config = self.make_configs()
        config.navigation = NavigationConfig(
            use_body_clearance=True,
            body_length_m=0.57,
            body_width_m=0.3,
            rear_overhang_m=0.1,
        )
        world = Mock()
        world.collides_circle.return_value = True
        for legacy_radius in (0.1, 0.75):
            with self.subTest(radius=legacy_radius):
                config.coherent_simulation.vehicle_radius_m = legacy_radius
                with patch.object(
                    robot_deps, "build_simulation_world", return_value=world
                ):
                    with self.assertRaisesRegex(ValueError, "initial pose collides"):
                        robot_deps.build_coherent_simulation_supervisor(
                            config, TopicBus()
                        )
                self.assertAlmostEqual(
                    world.collides_circle.call_args.args[2],
                    max(legacy_radius, math.hypot(0.47, 0.15)),
                )

    def test_observed_map_requires_dependencies_and_exclusive_source(self) -> None:
        _, simulated = self.make_configs()
        data = simulated.model_dump(mode="json")
        data["pose_estimation"]["occupancy_map_scan_matching"]["enabled"] = True
        with self.assertRaises(ValidationError):
            HardwareConfig.model_validate(data)
        data["pose_estimation"]["simulation_scan_matching"]["enabled"] = False
        data["coherent_simulation"]["enabled"] = False
        self.assertTrue(
            HardwareConfig.model_validate(
                data
            ).pose_estimation.occupancy_map_scan_matching.enabled
        )
        for section in ("local_mapping", "pose_estimation"):
            invalid = deepcopy(data)
            invalid[section]["enabled"] = False
            with self.assertRaises(ValidationError):
                HardwareConfig.model_validate(invalid)
        data["localization_sensors"]["lidar"]["enabled"] = False
        with self.assertRaises(ValidationError):
            HardwareConfig.model_validate(data)
