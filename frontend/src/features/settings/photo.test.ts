import { describe, expect, it } from "vitest";
import type {
  DeviceStepwise,
  DiscreteDevice,
} from "@/features/settings/interface";
import { photoModeErrors, supportsPhotoMode } from "@/features/settings/photo";

const ranged: DeviceStepwise = {
  device: "picamera2:/camera",
  api: "picamera2",
  path: "/camera",
  pixel_format: "BGRX",
  min_width: 320,
  max_width: 4608,
  min_height: 240,
  max_height: 2592,
  width_step: 2,
  height_step: 2,
  min_fps: 15,
  max_fps: 60,
  fps_step: 5,
};
const usb: DiscreteDevice = {
  device: "v4l2:/dev/video0",
  api: "v4l2",
  path: "/dev/video0",
  pixel_format: "MJPG",
  width: 1920,
  height: 1080,
  fps: 15,
};

describe("photo camera capabilities", () => {
  it("rejects FPS below the advertised minimum and off the advertised step", () => {
    const camera = { device: ranged.device, width: 4608, height: 2592, fps: 2 };
    expect(photoModeErrors(camera, ranged).fps).toContain("15");
    expect(supportsPhotoMode(camera, ranged)).toBe(false);
    expect(supportsPhotoMode({ ...camera, fps: 16 }, ranged)).toBe(false);
    expect(supportsPhotoMode({ ...camera, fps: 20 }, ranged)).toBe(true);
    expect(supportsPhotoMode({ ...camera, fps: null }, ranged)).toBe(true);
  });

  it("checks dimensions and formats as one mode", () => {
    expect(supportsPhotoMode({ ...usb, width: 4608 }, usb)).toBe(false);
    expect(supportsPhotoMode({ ...usb, pixel_format: "YUYV" }, usb)).toBe(
      false,
    );
    expect(supportsPhotoMode({ ...usb, device: ranged.device }, usb)).toBe(
      false,
    );
    expect(supportsPhotoMode({ ...usb, fps: 30 }, usb)).toBe(false);
    expect(supportsPhotoMode({ ...usb, fps: null }, usb)).toBe(true);
    expect(
      supportsPhotoMode(
        { device: ranged.device, width: 4607, height: 2592 },
        ranged,
      ),
    ).toBe(false);
  });
});
