"""Libcamera exposure, gain, and focus controls for Picamera2."""

from typing import Mapping, Sequence

from app.schemas.camera_controls import (
    CameraControls,
    CameraControlCapabilities,
    ControlRange,
)


def picamera_control_capabilities(
    info: Mapping[str, Sequence[float]]
) -> CameraControlCapabilities:
    caps = CameraControlCapabilities()
    caps.independent_gain = all(
        key in info and info[key][0] <= 0 and info[key][1] >= 1
        for key in ("ExposureTimeMode", "AnalogueGainMode")
    )
    if "AeEnable" in info or caps.independent_gain:
        caps.exposure_modes.append("auto")
        if "ExposureTime" in info:
            low, high = info["ExposureTime"][:2]
            caps.exposure_modes.append("manual")
            caps.exposure_time_us = ControlRange(min=low, max=high, step=1, unit="µs")
    if "AnalogueGain" in info and (caps.independent_gain or "AeEnable" in info):
        low, high = info["AnalogueGain"][:2]
        caps.gain_modes = ["auto", "manual"]
        caps.analogue_gain = ControlRange(min=low, max=high, unit="×")
    if "AfMode" in info:
        low, high = info["AfMode"][:2]
        if low <= 2 <= high:
            caps.focus_modes.append("auto")
        if low <= 0 <= high and "LensPosition" in info:
            low, high = info["LensPosition"][:2]
            caps.focus_modes.append("manual")
            caps.focus_position = ControlRange(min=low, max=high, unit="dioptres")
    return caps


def picamera_control_values(
    controls: CameraControls, capabilities: CameraControlCapabilities
) -> dict[str, float | int | bool]:
    values: dict[str, float | int | bool] = {}
    if controls.exposure_mode is not None:
        if capabilities.independent_gain:
            values["ExposureTimeMode"] = 1 if controls.exposure_mode == "manual" else 0
        else:
            values["AeEnable"] = controls.exposure_mode == "auto"
        if controls.exposure_time_us is not None:
            values["ExposureTime"] = controls.exposure_time_us
    if controls.gain_mode is not None:
        if capabilities.independent_gain:
            values["AnalogueGainMode"] = 1 if controls.gain_mode == "manual" else 0
        else:
            values["AeEnable"] = controls.gain_mode == "auto"
        if controls.analogue_gain is not None:
            values["AnalogueGain"] = controls.analogue_gain
    if controls.focus_mode is not None:
        values["AfMode"] = 2 if controls.focus_mode == "auto" else 0
        if controls.focus_position is not None:
            values["LensPosition"] = controls.focus_position
    return values
