import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock

from app.adapters.video_device_adapter import VideoDeviceAdapter
from app.api import deps
from app.api.endpoints.settings import router
from app.schemas.camera import DeviceStepwise
from app.services.domain.settings_service import SettingsService
from fastapi import FastAPI
from fastapi.testclient import TestClient


class TestPhotoSettings(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.target = Path(directory.name) / "settings.json"
        template = Path(__file__).resolve().parents[3] / "user_settings.json"
        self.original = json.loads(template.read_text())
        self.original["photo"] = {"presets": [], "selected_preset_id": None}
        self.target.write_text(json.dumps(self.original))
        self.service = SettingsService(
            user_settings_file=str(self.target),
            default_user_settings_file=str(template),
        )
        self.mode = DeviceStepwise(
            name="Pi camera",
            device="picamera2:/camera",
            api="picamera2",
            pixel_format="BGRX",
            min_width=320,
            max_width=4608,
            width_step=2,
            min_height=240,
            max_height=2592,
            height_step=2,
            min_fps=15,
            max_fps=60,
            fps_step=5,
        )
        self.adapter = VideoDeviceAdapter(Mock(), Mock(), Mock(), Mock())
        self.list_devices = Mock(return_value=[self.mode])
        self.adapter.list_devices = self.list_devices
        self.connection = Mock(broadcast_json=AsyncMock())
        self.robot = Mock(refresh_robot_settings=AsyncMock())
        app = FastAPI()
        app.state.app_manager = self.connection
        app.include_router(router, prefix="/api")
        app.dependency_overrides[deps.get_settings_service] = lambda: self.service
        app.dependency_overrides[deps.get_robot_communication_service] = (
            lambda: self.robot
        )
        app.dependency_overrides[deps.get_video_device_adapter] = lambda: self.adapter
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def preset(self, fps: float | None = 15) -> dict:
        return {
            "id": "high",
            "name": "High resolution",
            "camera": {
                "device": self.mode.device,
                "width": 4608,
                "height": 2592,
                "fps": fps,
                "pixel_format": "BGRX",
            },
        }

    def test_rejects_unsupported_camera_mode_before_save_or_broadcast(self) -> None:
        for fps in (2, 16, 65):
            with self.subTest(fps=fps):
                response = self.client.post(
                    "/api/settings",
                    json={
                        "photo": {
                            "presets": [self.preset(fps)],
                            "selected_preset_id": "high",
                        }
                    },
                )
                self.assertEqual(response.status_code, 422, response.text)
                self.assertIn("High resolution", response.json()["detail"])
                self.assertEqual(json.loads(self.target.read_text()), self.original)
                self.connection.broadcast_json.assert_not_awaited()
                self.robot.refresh_robot_settings.assert_not_awaited()

    def test_saves_supported_and_automatic_fps(self) -> None:
        for fps in (20, None):
            response = self.client.post(
                "/api/settings",
                json={
                    "photo": {
                        "presets": [self.preset(fps)],
                        "selected_preset_id": "high",
                    }
                },
            )
            self.assertEqual(response.status_code, 200, response.text)
            saved = response.json()["photo"]
            self.assertEqual(saved["presets"][0]["camera"]["fps"], fps)
            self.assertEqual(json.loads(self.target.read_text())["photo"], saved)

    def test_offline_presets_allow_renaming_and_deleting_but_not_activation(
        self,
    ) -> None:
        saved = self.client.post(
            "/api/settings",
            json={
                "photo": {
                    "presets": [self.preset()],
                    "selected_preset_id": None,
                }
            },
        ).json()["photo"]
        self.list_devices.return_value = []
        saved["presets"][0]["name"] = "Rear camera"
        self.assertEqual(
            self.client.post("/api/settings", json={"photo": saved}).status_code, 200
        )
        saved["selected_preset_id"] = "high"
        self.assertEqual(
            self.client.post("/api/settings", json={"photo": saved}).status_code, 422
        )
        self.assertEqual(
            self.client.post(
                "/api/settings",
                json={
                    "photo": {
                        "presets": [],
                        "selected_preset_id": None,
                    }
                },
            ).status_code,
            200,
        )

    def test_unrelated_settings_do_not_probe_cameras(self) -> None:
        self.client.post("/api/settings", json={"robot_model": {"model": "primitive"}})
        self.list_devices.assert_not_called()
