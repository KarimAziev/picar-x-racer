import unittest

from app.adapters.picamera_camera_controls import (
    picamera_control_capabilities,
    picamera_control_values,
)
from app.exceptions.camera import CameraDeviceError
from app.schemas.camera_controls import CameraControls
from pydantic import ValidationError


class TestPicameraGain(unittest.TestCase):
    info = {
        "AeEnable": (False, True, True),
        "ExposureTime": (26, 220000000, 20000),
        "AnalogueGain": (1.12, 16.0, 1.0),
        "ExposureTimeMode": (0, 1, 0),
        "AnalogueGainMode": (0, 1, 0),
    }

    def test_independent_modes_do_not_disable_auto_gain_with_manual_exposure(self):
        caps = picamera_control_capabilities(self.info)
        self.assertTrue(caps.independent_gain)
        self.assertEqual(caps.gain_modes, ["auto", "manual"])
        controls = CameraControls(
            exposure_mode="manual", exposure_time_us=66666, gain_mode="auto"
        )
        caps.validate_controls(controls)
        self.assertEqual(
            picamera_control_values(controls, caps),
            {
                "ExposureTimeMode": 1,
                "ExposureTime": 66666,
                "AnalogueGainMode": 0,
            },
        )

    def test_manual_gain_and_range_validation(self):
        caps = picamera_control_capabilities(self.info)
        controls = CameraControls(gain_mode="manual", analogue_gain=4)
        caps.validate_controls(controls)
        self.assertEqual(
            picamera_control_values(controls, caps),
            {"AnalogueGainMode": 1, "AnalogueGain": 4},
        )
        with self.assertRaises(CameraDeviceError):
            caps.validate_controls(CameraControls(gain_mode="manual", analogue_gain=17))
        for data in [
            {"gain_mode": "manual"},
            {"analogue_gain": 4},
            {"gain_mode": "auto", "analogue_gain": 4},
            {"gain_mode": "manual", "analogue_gain": float("nan")},
        ]:
            with self.subTest(data=data), self.assertRaises(ValidationError):
                CameraControls.model_validate(data)

    def test_legacy_combined_modes_reject_mixed_requests(self):
        info = {
            key: value for key, value in self.info.items() if not key.endswith("Mode")
        }
        caps = picamera_control_capabilities(info)
        self.assertFalse(caps.independent_gain)
        with self.assertRaises(CameraDeviceError):
            caps.validate_controls(
                CameraControls(
                    exposure_mode="manual", exposure_time_us=10000, gain_mode="auto"
                )
            )
        controls = CameraControls(
            exposure_mode="manual",
            exposure_time_us=10000,
            gain_mode="manual",
            analogue_gain=4,
        )
        caps.validate_controls(controls)
        self.assertEqual(
            picamera_control_values(controls, caps),
            {"AeEnable": False, "ExposureTime": 10000, "AnalogueGain": 4},
        )
