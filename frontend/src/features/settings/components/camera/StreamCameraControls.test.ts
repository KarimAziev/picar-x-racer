// @vitest-environment jsdom
import { createApp, h, nextTick, type App } from "vue";
import { createPinia } from "pinia";
import PrimeVue from "primevue/config";
import Tooltip from "primevue/tooltip";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import StreamCameraControls from "@/features/settings/components/camera/StreamCameraControls.vue";
import { useCameraStore } from "@/features/settings/stores";
import type { CameraControlCapabilities } from "@/features/settings/camera-controls";

const caps: CameraControlCapabilities = {
  exposure_modes: ["auto", "manual"],
  exposure_time_us: { min: 26, max: 1_000_000, step: 1, unit: "µs" },
  gain_modes: ["auto", "manual"],
  analogue_gain: { min: 1.122807, max: 16, unit: "×" },
  independent_gain: true,
  focus_modes: ["auto", "manual"],
  focus_position: { min: 0, max: 10, unit: "dioptres" },
};
vi.mock("@/api", () => ({
  appApi: {
    get: vi.fn((path: string) =>
      Promise.resolve(path.includes("/controls") ? caps : null),
    ),
  },
}));
let app: App;
let root: HTMLDivElement;
let camera: ReturnType<typeof useCameraStore>;
const flush = async () => {
  await Promise.resolve();
  await nextTick();
  await nextTick();
};
beforeEach(async () => {
  const pinia = createPinia();
  camera = useCameraStore(pinia);
  camera.data = {
    device: "picamera2:/camera",
    fps: 15,
    controls: {
      exposure_mode: "manual",
      exposure_time_us: 10000,
      gain_mode: "manual",
      analogue_gain: 4,
      focus_mode: "manual",
      focus_position: 2,
    },
  };
  root = document.createElement("div");
  document.body.append(root);
  app = createApp({ render: () => h(StreamCameraControls) });
  app
    .use(pinia)
    .use(PrimeVue, { unstyled: true })
    .directive("tooltip", Tooltip);
  app.mount(root);
  await flush();
});
afterEach(() => {
  app.unmount();
  root.remove();
});

describe("camera controls immediate validation", () => {
  it.each([
    ["exposure-time", "80000"],
    ["analogue-gain", "17"],
    ["focus-position", "20"],
  ])("blocks applying invalid %s before blur", async (field, value) => {
    const apply = [...root.querySelectorAll("button")].find(
      (b) => b.textContent?.trim() === "Apply camera controls",
    )!;
    expect(apply.disabled).toBe(false);
    const update = vi
      .spyOn(camera, "updateData")
      .mockResolvedValue(camera.data);
    const input = root.querySelector<HTMLInputElement>(
      `#stream-controls-${field}`,
    )!;
    input.focus();
    input.setSelectionRange(0, input.value.length);
    [...value].forEach((key) =>
      input.dispatchEvent(
        new KeyboardEvent("keypress", { key, bubbles: true, cancelable: true }),
      ),
    );
    await flush();
    expect(document.activeElement).toBe(input);
    expect(apply.disabled).toBe(true);
    expect(input.getAttribute("aria-invalid")).toBe("true");
    apply.click();
    expect(update).not.toHaveBeenCalled();
  });
});
