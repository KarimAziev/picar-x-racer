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
beforeEach(() => {
  vi.useFakeTimers();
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
  vi.useRealTimers();
});
describe("guided calibration workflow", () => {
  it.each([true, false])(
    "keeps saved calibration complete when reopening with trial history: %s",
    async (hasHistory) => {
      store.data.motion_control.max_forward_speed_mps = 0.15;
      store.data.calibration_progress = {
        speed: { "motion_control.max_forward_speed_mps": 0.15 },
      };
      get.mockResolvedValue({
        ...status,
        trials: hasHistory ? speedTrials("forward", 20, [0.06, 0.061]) : [],
      });
      button("Driving speed").click();
      await flush();
      button("Individual measurements").click();
      await flush();
      expect(root.textContent).toContain("Calibration saved");
      expect(root.textContent).not.toContain(
        "successful measurements remaining",
      );
      expect(root.textContent).not.toContain("Try again");
      expect(post).not.toHaveBeenCalled();
      button("Measure again").click();
      await flush();
      expect(root.textContent).toContain("8 successful measurements remaining");
      expect(post).not.toHaveBeenCalled();
    },
  );
  it("automatically reviews stopping results and keeps slower runs in collapsed history", async () => {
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
    button("Individual measurements").click();
    await flush();
    await flush();
    expect(root.textContent).toContain("Do these measurements look right?");
    expect(root.textContent).toContain("Forward at 30%: 2/2");
    expect(root.querySelectorAll('input[type="checkbox"]')).toHaveLength(0);
    expect(root.textContent).toContain("Below required starting speed");
    expect(
      [...root.querySelectorAll("details")].find((el) =>
        el.textContent?.includes("Recorded measurements"),
      )?.open,
    ).toBe(false);
    expect(post).toHaveBeenCalledWith("px/api/calibration/preview", {
      trial_ids: [
        "forward-30-0",
        "forward-30-1",
        "reverse-30-0",
        "reverse-30-1",
        "reverse-40-0",
      ],
    });
    expect(button("Accept measurements").disabled).toBe(false);
    expect(
      post.mock.calls.some(
        ([path]) => path.endsWith("/start") || path.endsWith("/apply"),
      ),
    ).toBe(false);
  });

  it("prepares stopping at the saved power and missing direction without driving", async () => {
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
    button("Individual measurements").click();
    await flush();
    expect(root.textContent).toContain(
      "Reverse, away from the wall · 35% power",
    );
    button("Ready — prepare drive").click();
    await flush();
    expect(post).toHaveBeenCalledWith(
      "px/api/calibration/start",
      expect.objectContaining({
        kind: "stopping",
        direction: "reverse",
        power_percent: 35,
        clear_path_confirmed: true,
      }),
    );
    expect(post).toHaveBeenLastCalledWith(
      "px/api/calibration/owned/heartbeat",
      expect.objectContaining({ drive: false }),
    );
  });

  it("reviews speed automatically and waits for acceptance before saving", async () => {
    const trials = [
      ...speedTrials("forward", 20, [0.06, 0.059]),
      ...speedTrials("reverse", 20, [0.061, 0.062, 0.09]),
      ...speedTrials("forward", 30, [0.14, 0.145]),
      ...speedTrials("reverse", 30, [0.141, 0.152]),
    ];
    get.mockResolvedValue({ ...status, max_power_percent: 40, trials });
    button("Driving speed").click();
    await flush();
    button("Individual measurements").click();
    await flush();
    await flush();
    expect(post).toHaveBeenCalledWith("px/api/calibration/preview", {
      trial_ids: expect.arrayContaining(
        trials.filter((t) => t.id !== "reverse-20-2").map((t) => t.id),
      ),
    });
    const request = post.mock.calls.find(([path]) =>
      path.endsWith("/preview"),
    )?.[1];
    expect(request.trial_ids).not.toContain("reverse-20-2");
    expect(post.mock.calls.some(([path]) => path.endsWith("/apply"))).toBe(
      false,
    );
    get.mockResolvedValue(structuredClone(toRaw(store.data)));
    button("Accept measurements").click();
    await flush();
    expect(post).toHaveBeenCalledWith("px/api/calibration/apply", request);
    expect(root.textContent).toContain("Calibration saved");
  });

  it("records automatically after the stop and prepares the next power", async () => {
    const existing = [
      ...speedTrials("forward", 20, [0.06, 0.059]),
      ...speedTrials("reverse", 20, [0.061]),
    ];
    const recorded = { ...existing[2], id: "owned", mean_speed_mps: 0.062 };
    const done = {
      ...status,
      max_power_percent: 30,
      trials: [...existing, recorded],
    };
    get.mockResolvedValue({
      ...status,
      max_power_percent: 30,
      trials: existing,
    });
    post.mockImplementation(async (path: string) =>
      path.endsWith("/finish")
        ? done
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
    button("Individual measurements").click();
    await flush();
    button("Ready — prepare drive").click();
    await flush();
    button("Hold to drive").dispatchEvent(
      new KeyboardEvent("keydown", { key: " ", bubbles: true }),
    );
    await flush();
    await vi.advanceTimersByTimeAsync(2600);
    expect(root.textContent).toContain("Release Drive to stop and record");
    button("Release to stop").dispatchEvent(
      new KeyboardEvent("keyup", { key: " ", bubbles: true }),
    );
    await flush();
    expect(root.textContent).toContain("Recording the stop");
    await vi.advanceTimersByTimeAsync(1100);
    expect(post.mock.calls.some(([path]) => path.endsWith("/finish"))).toBe(
      false,
    );
    get.mockResolvedValue(done);
    await vi.advanceTimersByTimeAsync(100);
    await flush();
    expect(post).toHaveBeenCalledWith(
      "px/api/calibration/owned/finish",
      expect.any(Object),
    );
    expect(
      post.mock.calls.filter(([path]) => path.endsWith("/finish")),
    ).toHaveLength(1);
    expect(root.textContent).toContain("Forward, toward the wall · 30% power");
    expect(root.textContent).toContain("4 successful measurements remaining");
    expect(
      post.mock.calls.filter(([path]) => path.endsWith("/start")),
    ).toHaveLength(1);
  });

  it.each(["cancel", "blur", "unmount"])(
    "cancels pending recording on %s",
    async (action) => {
      button("Driving speed").click();
      await flush();
      button("Individual measurements").click();
      await flush();
      button("Ready — prepare drive").click();
      await flush();
      button("Hold to drive").dispatchEvent(
        new KeyboardEvent("keydown", { key: " ", bubbles: true }),
      );
      await flush();
      button("Release to stop").dispatchEvent(
        new KeyboardEvent("keyup", { key: " ", bubbles: true }),
      );
      await flush();
      if (action === "cancel") button("Cancel and stop").click();
      else if (action === "blur") window.dispatchEvent(new Event("blur"));
      else app.unmount();
      await vi.advanceTimersByTimeAsync(2000);
      await flush();
      expect(post).toHaveBeenCalledWith("px/api/calibration/owned/cancel");
      expect(post.mock.calls.some(([path]) => path.endsWith("/finish"))).toBe(
        false,
      );
    },
  );

  it("waits for the release acknowledgement before scheduling recording", async () => {
    button("Driving speed").click();
    await flush();
    button("Individual measurements").click();
    await flush();
    button("Ready — prepare drive").click();
    await flush();
    button("Hold to drive").dispatchEvent(
      new KeyboardEvent("keydown", { key: " ", bubbles: true }),
    );
    await flush();
    let acknowledge: (
      value: Omit<typeof status, "session_id"> & { session_id: string },
    ) => void = () => {};
    post.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          acknowledge = resolve;
        }),
    );
    button("Release to stop").dispatchEvent(
      new KeyboardEvent("keyup", { key: " ", bubbles: true }),
    );
    await flush();
    await vi.advanceTimersByTimeAsync(2000);
    expect(post.mock.calls.some(([path]) => path.endsWith("/finish"))).toBe(
      false,
    );
    acknowledge({ ...status, active: true, session_id: "owned" });
    await flush();
    await vi.advanceTimersByTimeAsync(1200);
    await flush();
    expect(
      post.mock.calls.filter(([path]) => path.endsWith("/finish")),
    ).toHaveLength(1);
  });

  it("offers a retry when automatic result calculation fails", async () => {
    const trials = [
      ...speedTrials("forward", 20, [0.06, 0.059]),
      ...speedTrials("reverse", 20, [0.061, 0.062]),
      ...speedTrials("forward", 30, [0.14, 0.145]),
      ...speedTrials("reverse", 30, [0.141, 0.152]),
    ];
    get.mockResolvedValue({ ...status, max_power_percent: 40, trials });
    post.mockRejectedValueOnce(new Error("Connection lost"));
    button("Driving speed").click();
    await flush();
    button("Individual measurements").click();
    await flush();
    await flush();
    expect(button("Retry result")).toBeTruthy();
    button("Retry result").click();
    await flush();
    await flush();
    expect(button("Accept measurements")).toBeTruthy();
  });

  it("allows repeating a result while preserving the recorded history", async () => {
    const trials = [
      ...speedTrials("forward", 20, [0.06, 0.059]),
      ...speedTrials("reverse", 20, [0.061, 0.062]),
      ...speedTrials("forward", 30, [0.14, 0.145]),
      ...speedTrials("reverse", 30, [0.141, 0.152]),
    ];
    get.mockResolvedValue({ ...status, max_power_percent: 40, trials });
    button("Driving speed").click();
    await flush();
    button("Individual measurements").click();
    await flush();
    await flush();
    button("Repeat measurements").click();
    await flush();
    expect(root.textContent).toContain("8 successful measurements remaining");
    expect(root.textContent).toContain("Recorded measurements (8)");
    expect(root.textContent).toContain("Forward, toward the wall · 20% power");
    expect(
      post.mock.calls.some(
        ([path]) => path.endsWith("/start") || path.endsWith("/apply"),
      ),
    ).toBe(false);
  });

  it("recovers a failed trial with its recorded reason and keeps prior measurements", async () => {
    const accepted = speedTrials("forward", 20, [0.06])[0];
    get.mockResolvedValue({ ...status, trials: [accepted] });
    button("Driving speed").click();
    await flush();
    button("Individual measurements").click();
    await flush();
    button("Ready — prepare drive").click();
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
    button("Try again").click();
    await flush();
    expect(root.textContent).toContain("7 successful measurements remaining");
    expect(root.textContent).toContain("Recorded measurements (2)");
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

vi.mock("@/features/settings/components/robot/LidarScanPreview.vue", () => ({ default: { render: () => null } }));
