// @vitest-environment jsdom
import { createApp, h, nextTick, toRaw, type App } from "vue";
import { createPinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import MappingSetupGuide from "@/features/autonomy/components/MappingSetupGuide.vue";
import { useRobotStore } from "@/features/settings/stores";
import {
  mappingRequirements,
  mappingSettings,
} from "@/features/autonomy/mappingSetup";
import type { Data } from "@/features/settings/stores/robot";

const { patch } = vi.hoisted(() => ({ patch: vi.fn() }));
vi.mock("@/api", () => ({ robotApi: { patch } }));
let app: App;
let root: HTMLElement;
let store: ReturnType<typeof useRobotStore>;
const open = vi.fn();
async function flush() {
  await Promise.resolve();
  await nextTick();
  await Promise.resolve();
  await nextTick();
}
function measurements() {
  store.data.motion_control.max_forward_speed_mps = 0.15;
  store.data.motion_control.max_reverse_speed_mps = 0.14;
  store.data.ackermann_odometry.wheelbase_m = 0.258;
  store.data.ackermann_odometry.wheel_radius_m = 0.033;
  store.data.ackermann_odometry.encoder_ticks_per_revolution = 16384;
  store.data.localization_sensors.lidar.range_min_m = 0.05;
  store.data.localization_sensors.lidar.range_max_m = 12;
  store.data.localization_sensors.encoder.sensors = [
    {
      driver: "mock",
      role: "rear_axle_average",
      initial_ticks: 0,
      ticks_per_sample: 1,
      invert_direction: false,
    },
  ];
}
beforeEach(() => {
  patch.mockReset();
  open.mockReset();
  patch.mockImplementation(
    async (_path: string, payload: Partial<Data>) => payload,
  );
  const pinia = createPinia();
  store = useRobotStore(pinia);
  store.data = structuredClone(toRaw(store.data));
  root = document.createElement("div");
  document.body.append(root);
  app = createApp({
    setup: () => () =>
      h(MappingSetupGuide, { data: store.data, onOpenSection: open }),
  });
  app.use(pinia);
  app.mount(root);
});
afterEach(() => {
  app.unmount();
  root.remove();
});
describe("mapping setup", () => {
  it("shows only missing measurements and connections", async () => {
    expect(root.textContent).toContain("Measure driving speed");
    expect(
      [...root.querySelectorAll("button")].some((b) =>
        b.textContent?.includes("Enable mapping"),
      ),
    ).toBe(false);
    const link = [...root.querySelectorAll("button")].find((b) =>
      b.textContent?.includes("Measure driving speed"),
    )!;
    link.click();
    expect(open).toHaveBeenCalledWith("guided-calibration");
    expect(patch).not.toHaveBeenCalled();
  });
  it("enables mapping and dependencies in one save without requiring stopping calibration", async () => {
    measurements();
    await flush();
    expect(mappingRequirements(store.data)).toEqual([]);
    const before = structuredClone(toRaw(store.data));
    expect(before.calibration_progress).toBeUndefined();
    const enable = [...root.querySelectorAll("button")].find((b) =>
      b.textContent?.includes("Enable mapping"),
    )!;
    enable.click();
    await flush();
    expect(patch).toHaveBeenCalledTimes(1);
    expect(patch).toHaveBeenCalledWith(
      "px/api/settings/config",
      mappingSettings(before),
    );
    expect(store.data.motion_control.enabled).toBe(true);
    expect(store.data.ackermann_odometry.enabled).toBe(true);
    expect(store.data.local_mapping.enabled).toBe(true);
    expect(store.data.localization_sensors.lidar.enabled).toBe(true);
    expect(store.data.localization_sensors.encoder.enabled).toBe(true);
    expect(store.data.ackermann_odometry.wheel_radius_m).toBe(0.033);
    expect(store.data.lidar_safety).toEqual(before.lidar_safety);
    expect(store.data.motors).toEqual(before.motors);
    expect(root.textContent).toContain("Mapping settings saved");
    expect(root.textContent).toContain("Restart the robot application");
  });
  it("leaves saved settings unchanged when the save fails", async () => {
    measurements();
    await flush();
    const before = structuredClone(toRaw(store.data));
    patch.mockRejectedValue(new Error("Connection lost"));
    const enable = [...root.querySelectorAll("button")].find((b) =>
      b.textContent?.includes("Enable mapping"),
    )!;
    enable.click();
    await flush();
    expect(store.data).toEqual(before);
    expect(root.querySelector('[role="alert"]')?.textContent).toBeTruthy();
    expect(root.textContent).not.toContain("Mapping settings saved");
  });
  it("does not send incomplete configuration", async () => {
    const result = await store.enableMapping(store.data);
    expect(result.ok).toBe(false);
    expect(patch).not.toHaveBeenCalled();
  });
  it("uses simulation without enabling physical encoders", () => {
    measurements();
    store.data.coherent_simulation.enabled = true;
    store.data.localization_sensors.encoder.enabled = false;
    store.data.localization_sensors.encoder.sensors = [];
    expect(mappingRequirements(store.data)).toEqual([]);
    expect(
      mappingSettings(store.data).localization_sensors?.encoder.enabled,
    ).toBe(false);
    expect(mappingSettings(store.data).coherent_simulation?.enabled).toBe(true);
  });
});
