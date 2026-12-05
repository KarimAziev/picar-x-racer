import { createApp, h, ref } from "vue";
import { createPinia } from "pinia";
import PrimeVue from "primevue/config";
import Tooltip from "primevue/tooltip";
import PhotoPresets from "@/features/settings/components/camera/PhotoPresets.vue";
import { useCameraStore, useSettingsStore } from "@/features/settings/stores";
import { RoboPreset, pt } from "@/config/theme";
import type { Device } from "@/features/settings/interface";
import "@/assets/main.css";
import "primeicons/primeicons.css";

const pinia = createPinia();
const camera = useCameraStore(pinia);
const settings = useSettingsStore(pinia);
const saved = ref("");
const devices: Device[] = [
  {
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
  },
  {
    device: "v4l2:/dev/video0",
    name: "USB camera",
    path: "/dev/video0",
    api: "v4l2",
    pixel_format: "MJPG",
    width: 1920,
    height: 1080,
    fps: 15,
  },
  {
    device: "v4l2:/dev/video0",
    name: "USB camera",
    path: "/dev/video0",
    api: "v4l2",
    pixel_format: "MJPG",
    width: 640,
    height: 480,
    fps: 30,
  },
];
camera.devices = devices;
camera.data = {
  device: devices[0].device,
  width: 640,
  height: 480,
  fps: 30,
  pixel_format: "BGRX",
};
camera.fetchControlCapabilities = async (device) => {
  camera.controlCapabilities[device] = { exposure_modes: [], focus_modes: [] };
};
camera.fetchDevices = async () => {
  camera.devices = [...devices];
  return true;
};
settings.savePhotoSettings = async (photo) => {
  settings.data.photo = photo;
  saved.value = JSON.stringify(photo, null, 2);
  return true;
};
settings.data.photo = {
  selected_preset_id: "high",
  presets: [
    {
      id: "high",
      name: "High resolution",
      camera: {
        device: devices[0].device,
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
};
const app = createApp({
  setup: () => () =>
    h(
      "main",
      {
        style:
          "max-width: 740px; margin: auto; padding: 24px; font-family: system-ui; color: var(--p-text-color); background: var(--p-content-background)",
      },
      [
        h("h1", { class: "text-xl mb-4" }, "Photo preset review fixtures"),
        h(
          "p",
          { class: "mb-4 text-sm" },
          "Enumerated camera fixtures. Saves update this page only; no hardware commands are sent.",
        ),
        h(PhotoPresets),
        h(
          "pre",
          {
            class: "mt-4 text-xs overflow-auto",
            "aria-label": "Saved fixture settings",
          },
          saved.value,
        ),
      ],
    ),
});
app
  .use(pinia)
  .use(PrimeVue, {
    theme: { preset: RoboPreset, options: { darkModeSelector: ".p-dark" } },
    pt,
  })
  .directive("tooltip", Tooltip);
app.mount("#app");
