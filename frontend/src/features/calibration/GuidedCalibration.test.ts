// @vitest-environment jsdom
import { createApp, h, ref, nextTick, toRaw, type App } from "vue";
import { createPinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import GuidedCalibration from "@/features/calibration/GuidedCalibration.vue";
import type { Trial } from "@/features/calibration/session";
import { useRobotStore } from "@/features/settings/stores";
const { get, post } = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("@/api", () => ({ robotApi: { get, post } }));
let app: App, root: HTMLElement;
let store: ReturnType<typeof useRobotStore>;
const suspended = ref(false);
const status = {
  active: false,
  session_id: null,
  kind: "wheel_distance",
  driving: false,
  elapsed_s: 4,
  max_power_percent: 20,
  encoder_ticks: 120,
  wall_distance_m: 3,
  gyro_radps: 0,
  sensor_angle_deg: 0,
  blockers: [],
  trials: [],
};
async function flush() {
  for (let i = 0; i < 8; i++) await Promise.resolve();
  await nextTick();
}
function button(text: string) {
  const result = [...root.querySelectorAll("button")].find((b) =>
    b.textContent?.includes(text),
  );
  if (!result) throw new Error(`Button not found: ${text}`);
  return result;
}
function speedTrials(
  direction: Trial["direction"],
  power: number,
  speeds: number[],
): Trial[] {
  return speeds.map((speed, index) => ({
    id: `${direction}-${power}-${index}`,
    kind: "speed",
    accepted: true,
    reason: "Steady speed measured. Repeat this power level before applying.",
    direction,
    power_percent: power,
    mean_speed_mps: speed,
    duration_s: 4,
    distance_m: null,
    minimum_speed_mps: speed,
    maximum_speed_mps: speed,
    distance_per_tick_m: null,
    gyro_bias_radps: null,
    sensor_angle_deg: null,
    steering_degrees: null,
    stopping_distance_m: null,
  }));
}
function confirmReady() {
  const ready = root.querySelector<HTMLInputElement>("label.my-4 input")!;
  ready.checked = true;
  ready.dispatchEvent(new Event("change"));
}
beforeEach(() => {
  get.mockReset();
  post.mockReset();
  get.mockResolvedValue(status);
  post.mockImplementation(async (path: string) =>
    path.endsWith("/start") || path.endsWith("/heartbeat")
      ? { ...status, active: true, session_id: "owned" }
      : status,
  );
  root = document.createElement("div");
  document.body.append(root);
  suspended.value = false;
  app = createApp({
    setup: () => () => h(GuidedCalibration, { suspended: suspended.value }),
  });
  const pinia = createPinia();
  store = useRobotStore(pinia);
  store.data = structuredClone(toRaw(store.data));
  app.use(pinia);
  app.mount(root);
});
afterEach(() => {
  app.unmount();
  root.remove();
});
describe("guided calibration workflow", () => {
  it("restores stopping results at the required speed and excludes slow accepted runs", async () => {
    store.data.motion_control = {
      ...store.data.motion_control,
      max_forward_speed_mps: 0.145,
      max_reverse_speed_mps: 0.147,
      forward_speed_curve: [{ power_percent: 30, speed_mps: 0.145 }],
      reverse_speed_curve: [{ power_percent: 30, speed_mps: 0.147 }],
    };
    const trials = [
      ...speedTrials("forward", 20, [0.06, 0.061]),
      ...speedTrials("reverse", 20, [0.06, 0.061]),
      ...speedTrials("forward", 30, [0.145, 0.144, 0.136]),
      ...speedTrials("reverse", 30, [0.145, 0.146]),
      ...speedTrials("reverse", 40, [0.26]),
    ].map((trial): Trial => ({
      ...trial,
      kind: "stopping",
      stopping_distance_m: 0.03,
    }));
    get.mockResolvedValue({ ...status, max_power_percent: 50, trials });
    button("Stopping distance").click();
    await flush();
    expect(root.textContent).toContain("Measurements ready to review");
    expect(root.textContent).toContain("Forward at 30%: 2/2");
    expect(root.textContent).toContain("Reverse at 30%: 2/2");
    expect(
      root.querySelectorAll('input[type="checkbox"]:checked'),
    ).toHaveLength(5);
    expect(
      root.querySelector<HTMLInputElement>('input[value="forward-20-0"]')
        ?.disabled,
    ).toBe(true);
    expect(
      root.querySelector<HTMLInputElement>('input[value="forward-30-2"]')
        ?.disabled,
    ).toBe(true);
    expect(root.textContent).toContain("Below required starting speed");
    button("Review selected trials").click();
    await flush();
    expect(post).toHaveBeenCalledWith("px/api/calibration/preview", {
      trial_ids: [
        "forward-30-0",
        "forward-30-1",
        "reverse-30-0",
        "reverse-30-1",
        "reverse-40-0",
      ],
    });
    expect(
      post.mock.calls.some(
        ([path]) => path.endsWith("/start") || path.endsWith("/apply"),
      ),
    ).toBe(false);
  });

  it("sets the calibrated power and missing direction when preparing stopping trials", async () => {
    store.data.motion_control = {
      ...store.data.motion_control,
      max_forward_speed_mps: 0.145,
      max_reverse_speed_mps: 0.147,
      forward_speed_curve: [{ power_percent: 30, speed_mps: 0.145 }],
      reverse_speed_curve: [{ power_percent: 35, speed_mps: 0.147 }],
    };
    const trials = speedTrials("forward", 30, [0.145, 0.144]).map(
      (trial): Trial => ({
        ...trial,
        kind: "stopping",
        stopping_distance_m: 0.03,
      }),
    );
    get.mockResolvedValue({ ...status, max_power_percent: 40, trials });
    button("Stopping distance").click();
    await flush();
    expect(root.querySelector("select")?.value).toBe("reverse");
    expect(
      root.querySelector<HTMLInputElement>('input[type="number"]')?.value,
    ).toBe("35");
    expect(root.textContent).toContain("2 successful trials remaining");
    expect(button("Start trial").disabled).toBe(true);
    confirmReady();
    await flush();
    button("Start trial").click();
    await flush();
    expect(post).toHaveBeenCalledWith(
      "px/api/calibration/start",
      expect.objectContaining({
        kind: "stopping",
        direction: "reverse",
        power_percent: 35,
      }),
    );
  });

  it("restores complete speed measurements with consistent selections for review", async () => {
    const trials = [
      ...speedTrials("forward", 20, [0.06, 0.059]),
      ...speedTrials("reverse", 20, [0.061, 0.062, 0.09]),
      ...speedTrials("forward", 30, [0.14, 0.145]),
      ...speedTrials("reverse", 30, [0.141, 0.152]),
    ];
    get.mockResolvedValue({ ...status, max_power_percent: 40, trials });
    button("Driving speed").click();
    await flush();
    expect(root.textContent).toContain("Measurements ready to review");
    expect(root.querySelector('[aria-current="step"]')?.textContent).toContain(
      "Review",
    );
    expect(
      root.querySelector<HTMLInputElement>('input[value="reverse-20-2"]')
        ?.checked,
    ).toBe(false);
    expect(
      root.querySelectorAll('input[type="checkbox"]:checked'),
    ).toHaveLength(8);
    button("Review selected trials").click();
    await flush();
    expect(post).toHaveBeenCalledWith("px/api/calibration/preview", {
      trial_ids: expect.arrayContaining(
        trials
          .filter((trial) => trial.id !== "reverse-20-2")
          .map((trial) => trial.id),
      ),
    });
    expect(
      post.mock.calls.some(
        ([path]) => path.endsWith("/start") || path.endsWith("/apply"),
      ),
    ).toBe(false);
  });

  it("prepares the next direction and power after recording a completed pair", async () => {
    const existing = [
      ...speedTrials("forward", 20, [0.06, 0.059]),
      ...speedTrials("reverse", 20, [0.061]),
    ];
    const recorded = { ...existing[2], id: "owned", mean_speed_mps: 0.062 };
    get.mockResolvedValue({
      ...status,
      max_power_percent: 30,
      trials: existing,
    });
    post.mockImplementation(async (path: string) =>
      path.endsWith("/finish")
        ? { ...status, max_power_percent: 30, trials: [...existing, recorded] }
        : {
            ...status,
            max_power_percent: 30,
            active: true,
            session_id: "owned",
            trials: existing,
          },
    );
    button("Driving speed").click();
    await flush();
    expect(root.querySelector("select")?.value).toBe("reverse");
    confirmReady();
    await flush();
    button("Start trial").click();
    await flush();
    expect(post).toHaveBeenCalledWith(
      "px/api/calibration/start",
      expect.objectContaining({ direction: "reverse", power_percent: 20 }),
    );
    button("Hold to drive").dispatchEvent(
      new KeyboardEvent("keydown", { key: " ", bubbles: true }),
    );
    await flush();
    button("Release to stop").dispatchEvent(
      new KeyboardEvent("keyup", { key: " ", bubbles: true }),
    );
    await flush();
    button("Record trial").click();
    await flush();
    expect(root.textContent).not.toContain(
      "Repeat this power level before applying",
    );
    get.mockResolvedValue({
      ...status,
      max_power_percent: 30,
      trials: [...existing, recorded],
    });
    button("Prepare another trial").click();
    await flush();
    expect(root.querySelector("select")?.value).toBe("forward");
    expect(
      root.querySelector<HTMLInputElement>('input[type="number"]')?.value,
    ).toBe("30");
    expect(button("Start trial").disabled).toBe(true);
    expect(root.textContent).toContain("4 successful trials remaining");
    confirmReady();
    await flush();
    button("Start trial").click();
    await flush();
    expect(post).toHaveBeenLastCalledWith(
      "px/api/calibration/owned/heartbeat",
      expect.objectContaining({ drive: false }),
    );
    expect(post).toHaveBeenCalledWith(
      "px/api/calibration/start",
      expect.objectContaining({ direction: "forward", power_percent: 30 }),
    );
  });

  it("allows manual selection and can restore consistent trials", async () => {
    const trials = [
      ...speedTrials("forward", 20, [0.06, 0.059]),
      ...speedTrials("reverse", 20, [0.061, 0.062, 0.09]),
      ...speedTrials("forward", 30, [0.14, 0.145]),
      ...speedTrials("reverse", 30, [0.141, 0.152]),
    ];
    get.mockResolvedValue({ ...status, max_power_percent: 40, trials });
    button("Driving speed").click();
    await flush();
    const outlier = root.querySelector<HTMLInputElement>(
      'input[value="reverse-20-2"]',
    )!;
    outlier.checked = true;
    outlier.dispatchEvent(new Event("change"));
    await flush();
    button("Review selected trials").click();
    await flush();
    expect(post).toHaveBeenCalledWith("px/api/calibration/preview", {
      trial_ids: expect.arrayContaining(["reverse-20-2"]),
    });
    button("Select consistent trials").click();
    await flush();
    expect(outlier.checked).toBe(false);
  });

  it("recovers an ended trial with its recorded reason and preserves accepted selections", async () => {
    const accepted: Trial = {
      id: "accepted",
      kind: "speed",
      accepted: true,
      reason: "Steady speed measured.",
      direction: "forward",
      power_percent: 20,
      duration_s: 4,
      distance_m: 0.12,
      mean_speed_mps: 0.06,
      minimum_speed_mps: 0.055,
      maximum_speed_mps: 0.065,
      distance_per_tick_m: null,
      gyro_bias_radps: null,
      sensor_angle_deg: null,
      steering_degrees: null,
      stopping_distance_m: 0,
    };
    get.mockResolvedValue({ ...status, trials: [accepted] });
    button("Driving speed").click();
    await flush();
    const selection = root.querySelector<HTMLInputElement>(
      'input[value="accepted"]',
    )!;
    selection.checked = true;
    selection.dispatchEvent(new Event("change"));
    const ready = root.querySelector<HTMLInputElement>("label.my-4 input")!;
    ready.checked = true;
    ready.dispatchEvent(new Event("change"));
    await flush();
    button("Start trial").click();
    await flush();
    const reason =
      "Face a broad, flat wall with the wheels straight. Wait for a stable LiDAR distance.";
    get.mockResolvedValue({
      ...status,
      trials: [accepted, { ...accepted, id: "owned", accepted: false, reason }],
    });
    post.mockRejectedValue({
      response: {
        data: {
          detail: "This calibration session has ended. Start a new trial.",
        },
      },
    });
    button("Hold to drive").dispatchEvent(
      new KeyboardEvent("keydown", { key: " ", bubbles: true }),
    );
    await flush();
    expect(root.querySelector('[role="alert"]')?.textContent).toContain(reason);
    expect(root.querySelector('[aria-current="step"]')?.textContent).toContain(
      "Review",
    );
    expect(
      root.querySelector<HTMLInputElement>('input[value="accepted"]')?.checked,
    ).toBe(true);
    button("Prepare another trial").click();
    await flush();
    expect(button("Start trial").disabled).toBe(true);
    expect(
      root.querySelector<HTMLInputElement>('input[value="accepted"]')?.checked,
    ).toBe(true);
  });
  it("shows saved completion on cards and updates the accessible progress count", async () => {
    expect(
      root.querySelector('[role="progressbar"]')?.getAttribute("aria-valuenow"),
    ).toBe("0");
    store.data.calibration_progress = {
      imu_bias: { "pose_estimation.imu_yaw_bias_radps": 0 },
    };
    await flush();
    expect(
      root.querySelector('[data-guide="imu_bias"]')?.textContent,
    ).toContain("Completed");
    expect(
      root.querySelector('[role="progressbar"]')?.getAttribute("aria-valuenow"),
    ).toBe("1");
    button("Stationary rotation sensor").click();
    await flush();
    expect(root.textContent).toContain("Reviewed measurements saved");
    button("All guides").click();
    await flush();
    expect(
      root.querySelector('[data-guide="imu_bias"]')?.textContent,
    ).toContain("Completed");
    store.data.pose_estimation.imu_yaw_bias_radps = 0.1;
    await flush();
    expect(
      root.querySelector('[data-guide="imu_bias"]')?.textContent,
    ).toContain("Needs review");
    expect(
      root.querySelector('[role="progressbar"]')?.getAttribute("aria-valuenow"),
    ).toBe("0");
  });
  it("cancels an active trial when its section is collapsed", async () => {
    button("Encoder distance calibration").click();
    await flush();
    const ready = root.querySelector<HTMLInputElement>(
      'input[type="checkbox"]',
    )!;
    ready.checked = true;
    ready.dispatchEvent(new Event("change"));
    await flush();
    button("Start trial").click();
    await flush();
    suspended.value = true;
    await flush();
    expect(post).toHaveBeenCalledWith("px/api/calibration/owned/cancel");
    expect(root.querySelector('[aria-current="step"]')?.textContent).toContain(
      "Prepare",
    );
  });
  it("offers preparation, measurement and review without asking for a precise wheel radius", async () => {
    expect(root.textContent).toContain("Body measurements");
    button("Encoder distance calibration").click();
    await flush();
    expect(root.textContent).toContain("Distance between floor marks (cm)");
    expect(root.textContent).toContain("1. Prepare");
    expect(button("Start trial").disabled).toBe(true);
    const ready = root.querySelector<HTMLInputElement>(
      'input[type="checkbox"]',
    )!;
    ready.checked = true;
    ready.dispatchEvent(new Event("change"));
    await flush();
    button("Start trial").click();
    await flush();
    expect(root.querySelector('[aria-current="step"]')?.textContent).toContain(
      "Measure",
    );
    expect(button("Record trial")).toBeTruthy();
    expect(post).toHaveBeenCalledWith(
      "px/api/calibration/start",
      expect.objectContaining({
        kind: "wheel_distance",
        clear_path_confirmed: true,
      }),
    );
    expect(post.mock.calls.some(([path]) => path.endsWith("/apply"))).toBe(
      false,
    );
  });
  it("shows actionable blockers and prevents starting until sensors are ready", async () => {
    get.mockResolvedValue({
      ...status,
      blockers: ["Enable Drive encoders and wait for fresh readings."],
    });
    button("Encoder distance calibration").click();
    await flush();
    const ready = root.querySelector<HTMLInputElement>(
      'input[type="checkbox"]',
    )!;
    ready.checked = true;
    ready.dispatchEvent(new Event("change"));
    await flush();
    expect(root.textContent).toContain("Enable Drive encoders");
    expect(button("Start trial").disabled).toBe(true);
  });
  it("cancels a trial when the window loses focus", async () => {
    button("Encoder distance calibration").click();
    await flush();
    const ready = root.querySelector<HTMLInputElement>(
      'input[type="checkbox"]',
    )!;
    ready.checked = true;
    ready.dispatchEvent(new Event("change"));
    await flush();
    button("Start trial").click();
    await flush();
    window.dispatchEvent(new Event("blur"));
    await flush();
    expect(post).toHaveBeenCalledWith("px/api/calibration/owned/cancel");
    expect(root.textContent).toContain("lost focus");
    expect(button("Start trial").disabled).toBe(true);
  });
  it("cancels the owned trial when the settings panel unmounts", async () => {
    button("Encoder distance calibration").click();
    await flush();
    const ready = root.querySelector<HTMLInputElement>(
      'input[type="checkbox"]',
    )!;
    ready.checked = true;
    ready.dispatchEvent(new Event("change"));
    await flush();
    button("Start trial").click();
    await flush();
    app.unmount();
    await flush();
    expect(post).toHaveBeenCalledWith("px/api/calibration/owned/cancel");
  });
});
