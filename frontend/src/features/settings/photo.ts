import { cameraRangeError } from "@/features/settings/camera-controls";
import type { CameraSettings, Device } from "@/features/settings/interface";
import { isNil, isNumber } from "@/util/guards";
import {
  isStepwiseDevice,
  validateStepwiseData,
} from "@/features/settings/components/camera/util";

export function photoCameraSettings(mode: Device): PhotoPreset["camera"] {
  const lastStep = (min: number, max: number, step: number) =>
    min + Math.floor((max - min) / Math.max(1, step)) * Math.max(1, step);
  return {
    device: mode.device,
    width: isStepwiseDevice(mode)
      ? lastStep(mode.min_width, mode.max_width, mode.width_step)
      : mode.width,
    height: isStepwiseDevice(mode)
      ? lastStep(mode.min_height, mode.max_height, mode.height_step)
      : mode.height,
    fps: isStepwiseDevice(mode) ? null : mode.fps,
    pixel_format: mode.pixel_format,
    media_type: mode.media_type,
    use_gstreamer: false,
  };
}

export function photoModeErrors(
  camera: CameraSettings,
  mode: Device,
): Partial<Record<"width" | "height" | "fps", string>> {
  if (isStepwiseDevice(mode)) {
    return validateStepwiseData(mode, {
      width: camera.width,
      height: camera.height,
      ...(isNil(camera.fps) ? {} : { fps: camera.fps }),
    });
  }
  return {
    ...(camera.width === mode.width
      ? {}
      : { width: `Use ${mode.width} pixels for this mode.` }),
    ...(camera.height === mode.height
      ? {}
      : { height: `Use ${mode.height} pixels for this mode.` }),
    ...(isNil(camera.fps) ||
    isNil(mode.fps) ||
    (isNumber(camera.fps) && Math.abs(camera.fps - mode.fps) < 0.01)
      ? {}
      : { fps: `Use ${mode.fps} FPS for this mode.` }),
  };
}

export function supportsPhotoMode(camera: CameraSettings, mode: Device) {
  return (
    camera.device === mode.device &&
    (!camera.pixel_format || camera.pixel_format === mode.pixel_format) &&
    (!camera.media_type || camera.media_type === mode.media_type) &&
    Object.keys(photoModeErrors(camera, mode)).length === 0
  );
}

export interface PhotoPreset {
  id: string;
  name: string;
  camera: CameraSettings & { device: string; width: number; height: number };
  format: ".jpg" | ".png";
  quality: number;
  rotation: number;
  enhance_mode: string | null;
  settle_seconds: number;
}

export interface PhotoSettings {
  presets: PhotoPreset[];
  selected_preset_id: string | null;
}

export type PhotoPresetDraft = Omit<
  PhotoPreset,
  "quality" | "settle_seconds"
> & {
  quality: number | null | undefined;
  settle_seconds: number | null | undefined;
};

export function photoOutputErrors(
  draft: Pick<PhotoPresetDraft, "quality" | "settle_seconds">,
) {
  const errors: Partial<Record<"quality" | "settle_seconds", string>> = {};
  const quality = cameraRangeError(draft.quality, {
    min: 0,
    max: 100,
    step: 1,
    unit: "",
  });
  const settle = cameraRangeError(draft.settle_seconds, {
    min: 0,
    max: 5,
    unit: "seconds",
  });
  if (quality) errors.quality = quality;
  if (settle) errors.settle_seconds = settle;
  return errors;
}
