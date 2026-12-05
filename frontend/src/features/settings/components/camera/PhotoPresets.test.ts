// @vitest-environment jsdom
import { createApp, h, nextTick, type App } from "vue";
import { createPinia } from "pinia";
import PrimeVue from "primevue/config";
import Tooltip from "primevue/tooltip";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import PhotoPresets from "@/features/settings/components/camera/PhotoPresets.vue";
import { useCameraStore, useSettingsStore } from "@/features/settings/stores";
import type { Device } from "@/features/settings/interface";

vi.mock("@/api", () => ({
  appApi: {
    get: vi.fn().mockResolvedValue({ exposure_modes: [], focus_modes: [] }),
  },
}));
const ranged: Device = {
  device: "picamera2:/camera",
  name: "Pi camera",
  path: "/camera",
  api: "picamera2",
  pixel_format: "BGRX",
  min_width: 320,
  max_width: 4608,
  width_step: 2,
  min_height: 240,
  max_height: 2592,
  height_step: 2,
  min_fps: 15,
  max_fps: 60,
  fps_step: 5,
};
const usb: Device = {
  device: "v4l2:/dev/video0",
  name: "USB camera",
  path: "/dev/video0",
  api: "v4l2",
  pixel_format: "MJPG",
  width: 1920,
  height: 1080,
  fps: 15,
};
let app: App;
let root: HTMLElement;
let settings: ReturnType<typeof useSettingsStore>;
let camera: ReturnType<typeof useCameraStore>;
const flush = async () => {
  await Promise.resolve();
  await nextTick();
  await nextTick();
};
const button = (label: string) =>
  [...root.querySelectorAll("button")].find(
    (item) => item.textContent?.trim() === label,
  )!;

beforeEach(() => {
  const pinia = createPinia();
  camera = useCameraStore(pinia);
  camera.devices = [ranged, usb];
  settings = useSettingsStore(pinia);
  settings.data = {
    ...settings.data,
    photo: {
      selected_preset_id: "high",
      presets: [
        {
          id: "high",
          name: "High resolution",
          camera: {
            device: ranged.device,
            width: 4608,
            height: 2592,
            fps: 2,
            pixel_format: "BGRX",
          },
          format: ".jpg",
          quality: 95,
          rotation: 0,
          enhance_mode: null,
          settle_seconds: 0.5,
        },
      ],
    },
  };
  root = document.createElement("div");
  document.body.append(root);
  app = createApp({ render: () => h(PhotoPresets) });
  app
    .use(pinia)
    .use(PrimeVue, { unstyled: true })
    .directive("tooltip", Tooltip);
  app.mount(root);
});
afterEach(() => {
  app.unmount();
  root.remove();
});

describe("photo preset editing", () => {
  it("shows camera bounds and rejects a saved unsupported FPS before saving", async () => {
    button("Edit").click();
    await flush();
    expect(button("Save preset").disabled).toBe(true);
    expect(root.textContent).toContain("Should be between 15 and 60");
    const slider = root.querySelector(
      '[role="slider"][aria-label="FPS slider"]',
    )!;
    expect(slider.getAttribute("aria-valuemin")).toBe("15");
    expect(slider.getAttribute("aria-valuemax")).toBe("60");
    slider.dispatchEvent(
      new KeyboardEvent("keydown", { key: "End", code: "End", bubbles: true }),
    );
    await flush();
    expect(button("Save preset").disabled).toBe(false);
    const save = vi
      .spyOn(settings, "savePhotoSettings")
      .mockResolvedValue(false);
    button("Save preset").click();
    await flush();
    expect(save.mock.calls[0][0].presets[0].camera.fps).toBe(60);
  });

  it("uses discrete USB modes without offering arbitrary dimensions or FPS", async () => {
    settings.data.photo.presets[0].camera = { ...usb };
    button("Edit").click();
    await flush();
    expect(root.querySelector('[role="slider"]')).toBeNull();
    expect(root.querySelector("#photo-width")).toBeNull();
    expect(root.querySelector("#photo-fps")).toBeNull();
    expect(root.textContent).toContain("1920x1080");
    expect(root.textContent).toContain("15FPS");
    expect(button("Save preset").disabled).toBe(false);
  });

  it("keeps an offline preset visible and offers rediscovery", async () => {
    camera.devices = [];
    button("Edit").click();
    await flush();
    expect(root.textContent).toContain("Camera modes are unavailable");
    expect(button("Refresh cameras")).toBeTruthy();
    expect(button("Save preset").disabled).toBe(false);
  });

  it("restores the saved mode when reopening an edited preset on the same camera", async () => {
    camera.devices = [
      ranged,
      { ...ranged, pixel_format: "YUYV", min_fps: 1, max_fps: 30, fps_step: 1 },
    ];
    button("Edit").click();
    await flush();
    root.querySelector<HTMLElement>("#photo-mode")!.click();
    await flush();
    [...document.querySelectorAll<HTMLElement>('[role="option"]')]
      .find((option) => option.textContent?.includes("YUYV"))!
      .click();
    await flush();
    expect(
      root
        .querySelector('[role="slider"][aria-label="FPS slider"]')
        ?.getAttribute("aria-valuemin"),
    ).toBe("1");
    button("Edit").click();
    await flush();
    expect(root.querySelector("#photo-mode")?.textContent).toContain("BGRX");
    expect(
      root
        .querySelector('[role="slider"][aria-label="FPS slider"]')
        ?.getAttribute("aria-valuemin"),
    ).toBe("15");
    expect(button("Save preset").disabled).toBe(true);
  });

  it("keeps the draft and shows a server rejection next to the form", async () => {
    settings.data.photo.presets[0].camera.fps = 15;
    button("Edit").click();
    await flush();
    vi.spyOn(settings, "savePhotoSettings").mockImplementation(async () => {
      settings.photoSettingsError =
        "The camera was disconnected. Reconnect it and try again.";
      return false;
    });
    button("Save preset").click();
    await flush();
    expect(root.querySelector('[role="alert"]')?.textContent).toContain(
      "disconnected",
    );
    expect(root.querySelector<HTMLInputElement>("#photo-name")?.value).toBe(
      "High resolution",
    );
    const refresh = vi
      .spyOn(camera, "fetchDevices")
      .mockImplementation(async () => {
        camera.devices = [{ ...ranged, min_fps: 20 }];
        return true;
      });
    button("Refresh cameras").click();
    await flush();
    expect(refresh).toHaveBeenCalledOnce();
    expect(button("Save preset").disabled).toBe(true);
    expect(root.textContent).toContain("Should be between 20 and 60");
    expect(root.querySelector<HTMLInputElement>("#photo-name")?.value).toBe(
      "High resolution",
    );
  });

  it.each(["offline", "unsupported"])(
    "allows editing and deleting an inactive %s preset after activation fails",
    async (kind) => {
      settings.data.photo.selected_preset_id = null;
      if (kind === "offline") camera.devices = [];
      await flush();
      const save = vi
        .spyOn(settings, "savePhotoSettings")
        .mockImplementation(async () => {
          settings.photoSettingsError =
            "The preset camera mode is unavailable.";
          return false;
        });
      root.querySelector<HTMLElement>("#photo-preset")!.click();
      await flush();
      [...document.querySelectorAll<HTMLElement>('[role="option"]')]
        .find((option) => option.textContent?.includes("High resolution"))!
        .click();
      await flush();
      expect(settings.data.photo.selected_preset_id).toBeNull();
      expect(root.querySelector<HTMLInputElement>("#photo-name")?.value).toBe(
        "High resolution",
      );
      if (kind === "offline") {
        button("Save preset").click();
        await flush();
        expect(save.mock.calls.at(-1)?.[0].selected_preset_id).toBeNull();
      }
      button("Delete preset").click();
      await flush();
      expect(save.mock.calls.at(-1)?.[0]).toEqual({
        presets: [],
        selected_preset_id: null,
      });
    },
  );
});

describe("photo numeric input before blur", () => {
  it.each([
    ["photo-settle", "10"],
    ["photo-quality", "101"],
  ])("blocks saving an out-of-range %s as it is typed", async (id, value) => {
    settings.data.photo!.presets[0].camera.fps = 15;
    button("Edit").click();
    await flush();
    const save = vi
      .spyOn(settings, "savePhotoSettings")
      .mockResolvedValue(false);
    const input = root.querySelector<HTMLInputElement>(`#${id}`)!;
    input.focus();
    input.setSelectionRange(0, input.value.length);
    for (const key of value) {
      input.dispatchEvent(
        new KeyboardEvent("keypress", { key, bubbles: true, cancelable: true }),
      );
    }
    await flush();
    expect(document.activeElement).toBe(input);
    expect(button("Save preset").disabled).toBe(true);
    button("Save preset").click();
    expect(save).not.toHaveBeenCalled();
  });
});
