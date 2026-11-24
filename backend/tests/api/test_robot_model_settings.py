import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock

from app.api import deps
from app.api.endpoints.settings import router
from app.services.domain.settings_service import SettingsService
from fastapi import FastAPI
from fastapi.testclient import TestClient


class TestRobotModelSettings(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.target = Path(directory.name) / "settings.json"
        template = Path(__file__).resolve().parents[3] / "user_settings.json"
        self.original = json.loads(template.read_text())
        self.original.pop("robot_model", None)
        self.target.write_text(json.dumps(self.original))
        self.service = SettingsService(
            user_settings_file=str(self.target),
            default_user_settings_file=str(template),
        )
        self.connection = Mock(broadcast_json=AsyncMock())
        app = FastAPI()
        app.state.app_manager = self.connection
        app.include_router(router, prefix="/api")
        app.dependency_overrides[deps.get_settings_service] = lambda: self.service
        app.dependency_overrides[deps.get_robot_communication_service] = lambda: Mock(
            refresh_robot_settings=AsyncMock()
        )
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_existing_settings_default_to_primitive(self) -> None:
        response = self.client.get("/api/settings")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["robot_model"]["model"], "primitive")
        self.assertTrue(response.json()["robot_model"]["ai_hat"])

    def test_model_and_empty_stack_persist_and_broadcast(self) -> None:
        preferences = {
            "model": "rc_robot",
            "ai_hat": False,
            "servo_driver_hat": False,
            "motor_driver_hat": False,
            "gpio_expansion_board": False,
        }
        response = self.client.post("/api/settings", json={"robot_model": preferences})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["robot_model"], preferences)
        persisted = json.loads(self.target.read_text())
        self.assertEqual(persisted.pop("robot_model"), preferences)
        self.assertEqual(persisted, self.original)
        self.assertEqual(
            self.client.get("/api/settings").json()["robot_model"], preferences
        )
        self.connection.broadcast_json.assert_awaited_once_with(
            {"type": "settings", "payload": {"robot_model": preferences}}
        )

    def test_partial_update_preserves_hat_selection(self) -> None:
        self.client.post("/api/settings", json={"robot_model": {"ai_hat": False}})
        response = self.client.post(
            "/api/settings", json={"robot_model": {"model": "rc_robot"}}
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertFalse(response.json()["robot_model"]["ai_hat"])
        self.assertEqual(response.json()["robot_model"]["model"], "rc_robot")

    def test_invalid_model_is_rejected_without_writing(self) -> None:
        for preferences in [{"model": "other"}, None, {"ai_hat": None}]:
            with self.subTest(preferences=preferences):
                response = self.client.post(
                    "/api/settings", json={"robot_model": preferences}
                )
                self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(json.loads(self.target.read_text()), self.original)
        self.connection.broadcast_json.assert_not_awaited()
