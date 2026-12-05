// @vitest-environment jsdom
import { createApp, h, nextTick, ref, toRaw, type App } from "vue";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, afterEach, it, expect, vi } from "vitest";
import DrivingSpeedStatus from "./DrivingSpeedStatus.vue";
import { useControllerStore } from "../store";
import { useAutonomyStore } from "@/features/autonomy/store";
import {
  useRobotStore,
  usePopupStore,
  useSettingsStore,
} from "@/features/settings/stores";
import { useKeyboardControls } from "../composables/useKeyboardControls";
import { defaultKeybindinds } from "@/features/settings/defaultKeybindings";
const socket = vi.hoisted(() => ({
  send: vi.fn(),
  onControl: null as ((data: unknown) => void) | null,
}));
let connection = ref(true);
vi.mock("@/composables/useWebsocket", () => ({
  useWebSocket: (options: {
    url: string;
    onMessage: (data: unknown) => void;
  }) => {
    if (options.url === "px/ws") socket.onControl = options.onMessage;
    return {
      initWS: vi.fn(),
      send: socket.send,
      cleanup: vi.fn(),
      connected: connection,
      active: ref(true),
      loading: ref(false),
    };
  },
}));
let app: App, root: HTMLElement;
let controller: ReturnType<typeof useControllerStore>;
let telemetry: ReturnType<typeof useAutonomyStore>;
let settings: ReturnType<typeof useSettingsStore>;
const header = (sequence: number, seconds: number) => ({
  sequence,
  timestamp_monotonic_ns: seconds * 1e9,
  source_timestamp_ns: null,
  frame_id: "base_link",
});
function update(payload: Record<string, unknown>) {
  socket.onControl?.({
    type: "update",
    payload: { ...controller.$state, ...payload },
  });
}
function button(label: string) {
  return root.querySelector<HTMLButtonElement>(
    `button[aria-label="${label}"]`,
  )!;
}
beforeEach(async () => {
  vi.useFakeTimers();
  connection = ref(true);
  socket.send.mockClear();
  const pinia = createPinia();
  setActivePinia(pinia);
  controller = useControllerStore();
  controller.initializeWebSocket();
  settings = useSettingsStore();
  settings.data.keybindings = { ...defaultKeybindinds };
  const robot = useRobotStore();
  robot.data = structuredClone(toRaw(robot.data));
  robot.data.localization_sensors.encoder.enabled = true;
  robot.data.lidar_safety.enabled = true;
  robot.data.ackermann_odometry = {
    ...robot.data.ackermann_odometry,
    wheel_radius_m: 0.05,
    encoder_ticks_per_revolution: 100,
    gear_ratio: 2,
  };
  telemetry = useAutonomyStore();
  update({
    speed: 20,
    direction: 1,
    maxSpeed: 30,
    allowedSpeedLevels: [20, 30, 40, 50],
    estimatedSpeedMps: 0.036,
    motionControlEnabled: true,
    robotMode: "manual",
  });
  root = document.createElement("div");
  document.body.append(root);
  app = createApp({ render: () => h(DrivingSpeedStatus) });
  app.use(pinia);
  app.mount(root);
  await nextTick();
});
afterEach(() => {
  app.unmount();
  controller.clearMotionHeartbeat();
  root.remove();
  vi.useRealTimers();
});
it("uses existing maximum power actions and waits for backend acknowledgement", async () => {
  button("Increase maximum power").click();
  await nextTick();
  expect(socket.send).toHaveBeenLastCalledWith({
    action: "setMaxSpeed",
    payload: 40,
  });
  expect(controller.maxSpeed).toBe(30);
  expect(root.textContent).toContain("30%");
  update({ maxSpeed: 40 });
  await nextTick();
  expect(root.textContent).toContain("40%");
  button("Decrease maximum power").click();
  expect(socket.send).toHaveBeenLastCalledWith({
    action: "setMaxSpeed",
    payload: 30,
  });
});
it("shares default and customized keyboard shortcuts with the displayed buttons", async () => {
  const controls = useKeyboardControls(controller, settings, usePopupStore());
  controls.handleKeyDown(
    new KeyboardEvent("keydown", { key: "=", code: "Equal" }),
  );
  expect(socket.send).toHaveBeenLastCalledWith({
    action: "setMaxSpeed",
    payload: 40,
  });
  controls.handleKeyDown(
    new KeyboardEvent("keydown", { key: "-", code: "Minus" }),
  );
  expect(socket.send).toHaveBeenLastCalledWith({
    action: "setMaxSpeed",
    payload: 20,
  });
  settings.data.keybindings.increaseMaxSpeed = ["q"];
  await nextTick();
  expect(button("Increase maximum power").title).toContain("q");
  controls.handleKeyDown(
    new KeyboardEvent("keydown", { key: "q", code: "KeyQ" }),
  );
  expect(socket.send).toHaveBeenLastCalledWith({
    action: "setMaxSpeed",
    payload: 40,
  });
});
it("keeps applied power, estimated speed, and measured coasting distinct", async () => {
  for (const [sequence, seconds, ticks] of [
    [1, 1, 0],
    [2, 1.5, 100],
  ]) {
    telemetry.latest.encoder = {
      channel: "encoder",
      topic: "/encoder/state",
      payload: {
        header: header(sequence, seconds),
        left: null,
        right: null,
        rear_axle_average: { ticks, delta_ticks: 1 },
      },
    };
  }
  await nextTick();
  expect(root.textContent).toContain("20%");
  expect(root.textContent).toContain("0.036 m/s");
  expect(root.textContent).toContain("0.314 m/s");
  update({ speed: 0, direction: 0, estimatedSpeedMps: 0 });
  await nextTick();
  expect(root.textContent).toContain("0.000 m/s");
  expect(root.textContent).toContain("0.314 m/s");
  await vi.advanceTimersByTimeAsync(1100);
  expect(root.textContent).toContain("No reading");
});
it("shows LiDAR restriction and clears stale safety messages", async () => {
  telemetry.latest.safety = {
    channel: "safety",
    topic: "/safety/state",
    payload: {
      header: header(1, 1),
      forward_blocked: false,
      reverse_blocked: false,
      max_forward_speed_mps: 0.047,
      max_reverse_speed_mps: 0.023,
      nearest_obstacle_m: 0.756,
      nearest_rear_obstacle_m: 0.696,
      considered_points: 50,
      considered_rear_points: 50,
      reason:
        "forward obstacle nearby at 0.756 m; rear obstacle nearby at 0.696 m",
    },
  };
  await nextTick();
  expect(root.textContent).toContain("Forward ≤ 0.047 m/s");
  expect(root.textContent).toContain("obstacle nearby");
  await vi.advanceTimersByTimeAsync(1100);
  expect(root.textContent).toContain("Waiting for fresh LiDAR");
  expect(root.textContent).not.toContain("obstacle nearby");
});
it("explains the calibrated ceiling and disables increases at its limit", async () => {
  update({ maxSpeed: 30, allowedSpeedLevels: [20, 30] });
  await nextTick();
  expect(button("Increase maximum power").disabled).toBe(true);
  expect(root.textContent).toContain("Available power: 20–30%");
  [...root.querySelectorAll("button")]
    .find((b) => b.textContent?.includes("Speed calibration"))!
    .click();
  expect(usePopupStore().robotSection).toBe("guided-calibration");
  expect(usePopupStore().isOpen).toBe(true);
  expect(socket.send).toHaveBeenLastCalledWith({ action: "stop" });
});
it("disables limit buttons and hides stale estimates after disconnect", async () => {
  connection.value = false;
  await nextTick();
  expect(button("Increase maximum power").disabled).toBe(true);
  expect(root.textContent).toContain("Connect to the robot");
  expect(root.textContent).toContain("Unavailable");
  expect(root.textContent).not.toContain("0.036 m/s");
});
