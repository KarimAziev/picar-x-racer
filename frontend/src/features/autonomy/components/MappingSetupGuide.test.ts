// @vitest-environment jsdom
import { createApp, h, nextTick, toRaw, type App } from "vue";
import { createPinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import MappingSetupGuide from "@/features/autonomy/components/MappingSetupGuide.vue";
import { useRobotStore } from "@/features/settings/stores";
import {
  directManualSettings,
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
  for (let i = 0; i < 12; i++) await Promise.resolve();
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
    expect(root.textContent).toContain("restart the robot application");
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
  it("switches to direct drive in one save and keeps calibration and sensors", async () => {
    measurements();
    Object.assign(store.data, mappingSettings(toRaw(store.data)));
    store.data.lidar_safety.enabled = true;
    store.data.pose_estimation.enabled = true;
    store.data.pose_estimation.occupancy_map_scan_matching.enabled = true;
    store.data.calibration_progress = {
      speed: { "motion_control.max_forward_speed_mps": 0.15 },
      stopping: {
        "lidar_safety.stop_distance_m": store.data.lidar_safety.stop_distance_m,
      },
    };
    const before = structuredClone(toRaw(store.data));
    await flush();
    expect(root.textContent).toContain(
      "Switching turns off mapping and automatic LiDAR stops",
    );
    const button = [...root.querySelectorAll("button")].find((b) =>
      b.textContent?.includes("Use direct manual drive"),
    )!;
    button.click();
    await flush();
    expect(patch).toHaveBeenCalledTimes(1);
    expect(patch).toHaveBeenCalledWith(
      "px/api/settings/config",
      directManualSettings(before),
    );
    for (const key of [
      "motion_control",
      "ackermann_odometry",
      "local_mapping",
      "lidar_safety",
      "coherent_simulation",
      "pose_estimation",
    ] as const) {
      expect(store.data[key].enabled).toBe(false);
      expect(store.data[key]).toMatchObject({
        ...before[key],
        enabled: false,
        ...(key === "pose_estimation"
          ? {
              occupancy_map_scan_matching: {
                ...before.pose_estimation.occupancy_map_scan_matching,
                enabled: false,
              },
            }
          : {}),
      });
    }
    expect(store.data.calibration_progress).toEqual(
      before.calibration_progress,
    );
    expect(store.data.localization_sensors).toEqual(
      before.localization_sensors,
    );
    expect(store.data.motors).toEqual(before.motors);
    expect(root.textContent).toContain("Direct manual drive settings saved");
    expect(root.textContent).toContain("Enable mapping");
    await store.enableMapping(store.data);
    expect(store.data.motion_control.max_forward_speed_mps).toBe(0.15);
    expect(store.data.ackermann_odometry.wheel_radius_m).toBe(0.033);
    expect(store.data.local_mapping.enabled).toBe(true);
    expect(store.data.lidar_safety.enabled).toBe(true);
  });
  it("keeps calibrated drive enabled when switching fails", async () => {
    measurements();
    Object.assign(store.data, mappingSettings(toRaw(store.data)));
    const before = structuredClone(toRaw(store.data));
    patch.mockRejectedValue(new Error("Connection lost"));
    await flush();
    [...root.querySelectorAll("button")]
      .find((b) => b.textContent?.includes("Use direct manual drive"))!
      .click();
    await flush();
    expect(store.data).toEqual(before);
    expect(root.querySelector('[role="alert"]')?.textContent).toBeTruthy();
    expect(root.textContent).not.toContain(
      "Direct manual drive settings saved",
    );
  });
  it("disables simulation and its pose correction together", () => {
    store.data.coherent_simulation.enabled = true;
    store.data.pose_estimation.enabled = true;
    store.data.pose_estimation.simulation_scan_matching.enabled = true;
    const patch = directManualSettings(store.data);
    expect(patch.coherent_simulation?.enabled).toBe(false);
    expect(patch.pose_estimation?.enabled).toBe(false);
    expect(patch.pose_estimation?.simulation_scan_matching.enabled).toBe(false);
    expect(patch.pose_estimation?.occupancy_map_scan_matching.enabled).toBe(
      false,
    );
  });
  it("offers direct drive when motion control was unchecked before its dependencies", async () => {
    store.data.motion_control.enabled = false;
    store.data.local_mapping.enabled = true;
    await flush();
    [...root.querySelectorAll("button")]
      .find((b) => b.textContent?.includes("Use direct manual drive"))!
      .click();
    await flush();
    expect(patch).toHaveBeenCalledTimes(1);
    expect(store.data.local_mapping.enabled).toBe(false);
    expect(store.data.motion_control.enabled).toBe(false);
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
