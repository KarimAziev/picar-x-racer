// @vitest-environment jsdom
import { createApp, h, nextTick, ref, toRaw, type App } from "vue";
import { createPinia, setActivePinia } from "pinia";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import Speedometer from "./Speedometer.vue";
import { useControllerStore } from "../store";
import { useAutonomyStore } from "@/features/autonomy/store";
import { useRobotStore } from "@/features/settings/stores";

let connected = ref(true);
vi.mock("@/composables/useWebsocket", () => ({
  useWebSocket: () => ({
    connected,
    initWS: vi.fn(),
    cleanup: vi.fn(),
    send: vi.fn(),
  }),
}));
const context = {
  setTransform: vi.fn(),
  clearRect: vi.fn(),
  beginPath: vi.fn(),
  moveTo: vi.fn(),
  lineTo: vi.fn(),
  arc: vi.fn(),
  closePath: vi.fn(),
  fill: vi.fn(),
  stroke: vi.fn(),
  fillRect: vi.fn(),
  fillText: vi.fn(),
};
let app: App, root: HTMLElement;
let telemetry: ReturnType<typeof useAutonomyStore>;
let robot: ReturnType<typeof useRobotStore>;
let controller: ReturnType<typeof useControllerStore>;
const header = (sequence: number) => ({
  sequence,
  timestamp_monotonic_ns: sequence * 100000000,
  source_timestamp_ns: null,
  frame_id: "sensor",
});
function publish(sequence: number, ticks: number) {
  telemetry.latest.lidar = {
    channel: "lidar",
    topic: "/scan",
    payload: {
      header: header(sequence),
      angle_min_rad: -Math.PI,
      angle_max_rad: Math.PI,
      angle_increment_rad: Math.PI / 2,
      range_min_m: 0.05,
      range_max_m: 10,
      ranges_m: [0.45, null, 1.35, 2],
      intensities: null,
    },
  };
  telemetry.latest.encoder = {
    channel: "encoder",
    topic: "/encoder/state",
    payload: {
      header: header(sequence),
      left: null,
      right: null,
      rear_axle_average: { ticks, delta_ticks: 0 },
    },
  };
}
async function draw() {
  await nextTick();
  await vi.advanceTimersByTimeAsync(20);
}
beforeEach(() => {
  vi.useFakeTimers();
  vi.clearAllMocks();
  connected = ref(true);
  const pinia = createPinia();
  setActivePinia(pinia);
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      disconnect() {}
    },
  );
  vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) =>
    setTimeout(() => callback(0), 1),
  );
  vi.stubGlobal("cancelAnimationFrame", clearTimeout);
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(
    () => context as unknown as CanvasRenderingContext2D,
  );
  robot = useRobotStore();
  robot.data = structuredClone(toRaw(robot.data));
  robot.data.localization_sensors.lidar.enabled = false;
  robot.data.localization_sensors.encoder.enabled = true;
  robot.data.ackermann_odometry = {
    ...robot.data.ackermann_odometry,
    wheel_radius_m: 0.05,
    encoder_ticks_per_revolution: 100,
    gear_ratio: 2,
  };
  controller = useControllerStore();
  controller.initializeWebSocket();
  telemetry = useAutonomyStore();
  root = document.createElement("div");
  app = createApp({ render: () => h(Speedometer) });
  app.use(pinia).mount(root);
});
afterEach(() => {
  app.unmount();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it("combines enabled sensors while keeping power, measured speed and distance distinct", async () => {
  expect(root.querySelector("canvas")).toBeNull();
  robot.data.localization_sensors.lidar.enabled = true;
  controller.direction = -1;
  controller.speed = 30;
  await draw();
  expect(root.textContent).toContain("Waiting forLiDAR");
  publish(1, 100);
  publish(2, 90);
  await draw();
  expect(root.querySelector(".power-reading")?.textContent).toContain("-30%");
  expect(
    root.querySelector('[aria-label="Measured speed"]')?.textContent,
  ).toContain("Encoder:");
  expect(
    root.querySelector('[aria-label="Measured speed"]')?.textContent,
  ).toContain("-0.57 km/h");
  expect(root.textContent).toContain("0.45 m");
  expect(context.arc.mock.calls.some((call) => call[2] === 1.7)).toBe(true);
  const radius = root.querySelector<HTMLSelectElement>(
    'select[aria-label="Driving radar radius"]',
  )!;
  radius.value = "5";
  radius.dispatchEvent(new Event("change", { bubbles: true }));
  await draw();
  expect(context.fillText.mock.calls.some((call) => call[0] === "5.0 m")).toBe(
    true,
  );
});

it("clears stale scan points and readings, recovers, and removes disabled sensors", async () => {
  robot.data.localization_sensors.lidar.enabled = true;
  await draw();
  publish(1, 100);
  publish(2, 100);
  await draw();
  expect(root.textContent).toContain("0 km/h");
  context.arc.mockClear();
  context.clearRect.mockClear();
  await vi.advanceTimersByTimeAsync(1100);
  await draw();
  expect(root.textContent).toContain("Waiting forLiDAR");
  expect(root.textContent).not.toContain("0.45 m");
  expect(context.clearRect).toHaveBeenCalled();
  expect(context.arc).not.toHaveBeenCalled();
  publish(3, 100);
  publish(4, 100);
  await draw();
  expect(root.textContent).not.toContain("Waiting forLiDAR");
  expect(root.textContent).toContain("0.45 m");
  robot.data.localization_sensors.lidar.enabled = false;
  robot.data.localization_sensors.encoder.enabled = false;
  await draw();
  expect(root.querySelector("canvas")).toBeNull();
  expect(root.textContent).not.toContain("Nearest LiDAR:");
  expect(root.textContent).not.toContain("Encoder:");
  connected.value = false;
  await draw();
  expect(root.querySelector(".plain-value")?.textContent).toBe("—");
});
