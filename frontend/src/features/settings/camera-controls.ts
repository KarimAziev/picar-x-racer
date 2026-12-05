import { isNil, isNumber } from "@/util/guards";

export type CameraControlMode = "auto" | "manual";

export interface CameraControls {
  exposure_mode?: CameraControlMode | null;
  exposure_time_us?: number | null;
  gain_mode?: CameraControlMode | null;
  analogue_gain?: number | null;
  focus_mode?: CameraControlMode | null;
  focus_position?: number | null;
}

export interface CameraControlRange {
  min: number;
  max: number;
  step?: number | null;
  unit: string;
}

export interface CameraControlCapabilities {
  exposure_modes: CameraControlMode[];
  exposure_time_us?: CameraControlRange | null;
  gain_modes?: CameraControlMode[];
  analogue_gain?: CameraControlRange | null;
  independent_gain?: boolean;
  focus_modes: CameraControlMode[];
  focus_position?: CameraControlRange | null;
  message?: string | null;
}

export const cameraRangeError = (
  value: number | null | undefined,
  range?: CameraControlRange | null,
): string | undefined => {
  if (!isNumber(value) || !Number.isFinite(value)) return "Enter a number.";
  if (!range) return "This control is unavailable.";
  if (value < range.min || value > range.max)
    return `Enter a value from ${range.min} to ${range.max} ${range.unit}.`;
  const steps = range.step ? (value - range.min) / range.step : 0;
  if (Math.abs(steps - Math.round(steps)) >= 1e-6)
    return `Use increments of ${range.step} ${range.unit} from ${range.min}.`;
};

export const exposureRange = (
  capabilities?: CameraControlCapabilities,
  fps?: number | null,
): CameraControlRange | undefined => {
  const range = capabilities?.exposure_time_us;
  if (!range) return;
  const limit = Math.floor(
    Math.min(range.max, 1_000_000, fps ? 1_000_000 / fps : 1_000_000),
  );
  const step = range.step || 1;
  return {
    ...range,
    max: range.min + Math.floor((limit - range.min) / step) * step,
  };
};

export const cameraControlErrors = (
  controls: CameraControls,
  capabilities?: CameraControlCapabilities,
  fps?: number | null,
) => {
  const errors: Partial<Record<keyof CameraControls, string>> = {};
  const fields = [
    {
      mode: "exposure_mode",
      value: "exposure_time_us",
      modes: capabilities?.exposure_modes ?? [],
      range: exposureRange(capabilities, fps),
    },
    {
      mode: "gain_mode",
      value: "analogue_gain",
      modes: capabilities?.gain_modes ?? [],
      range: capabilities?.analogue_gain,
    },
    {
      mode: "focus_mode",
      value: "focus_position",
      modes: capabilities?.focus_modes ?? [],
      range: capabilities?.focus_position,
    },
  ] as const;
  fields.forEach(({ mode, value, modes, range }) => {
    const selected = controls[mode];
    if (!isNil(selected) && !modes.includes(selected))
      errors[mode] = "Choose a supported mode.";
    if (selected === "manual") {
      const error = cameraRangeError(controls[value], range);
      if (error) errors[value] = error;
    } else if (!isNil(controls[value]))
      errors[value] = "Choose Manual to set this value.";
  });
  if (
    isNumber(controls.exposure_time_us) &&
    !Number.isInteger(controls.exposure_time_us)
  )
    errors.exposure_time_us = "Enter a whole number of microseconds.";
  if (
    !isNil(controls.gain_mode) &&
    capabilities?.gain_modes?.length &&
    !capabilities.independent_gain &&
    controls.gain_mode !== controls.exposure_mode
  )
    errors.gain_mode =
      "This camera requires exposure and gain to use the same mode.";
  return errors;
};

export const validCameraControls = (
  controls: CameraControls,
  capabilities?: CameraControlCapabilities,
  fps?: number | null,
) => Object.keys(cameraControlErrors(controls, capabilities, fps)).length === 0;

export interface CameraMetadata {
  device: string;
  captured_at: number;
  exposure_time_us?: number | null;
  analogue_gain?: number | null;
  digital_gain?: number | null;
  frame_duration_us?: number | null;
}
