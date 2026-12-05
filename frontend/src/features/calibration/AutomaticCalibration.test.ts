// @vitest-environment jsdom
import { createApp, h, nextTick, toRaw, type App } from "vue";
import { createPinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AutomaticCalibration from "./AutomaticCalibration.vue";
import { useRobotStore } from "@/features/settings/stores";
import type { CalibrationStatus, Trial } from "./session";
const { get, post } = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("@/api", () => ({ robotApi: { get, post } }));
let app: App, root: HTMLElement;
let pinia: ReturnType<typeof createPinia>;
let status: CalibrationStatus;
let store: ReturnType<typeof useRobotStore>;
let starts: Array<{
  direction: Trial["direction"];
  power_percent: number;
  automatic: boolean;
}>;
let held = false;
let rejected = false;
let pending: (() => void) | null;
async function flush() {
  for (let i = 0; i < 150; i++) await Promise.resolve();
  await nextTick();
}
function button(text: string) {
  const el = [...root.querySelectorAll("button")].find((b) =>
    b.textContent?.includes(text),
  );
  if (!el) throw new Error(`Missing ${text}`);
  return el;
}
function trial(): Trial {
  const start = starts.at(-1)!;
  return {
    id: status.session_id!,
    kind: "speed",
    accepted: !rejected,
    reason: rejected ? "Speed was not steady: test readings." : "Measured",
    direction: start.direction,
    power_percent: start.power_percent,
    mean_speed_mps: start.power_percent / 100,
    duration_s: 4.3,
    distance_m: 0.4,
    minimum_speed_mps: start.power_percent / 100,
    maximum_speed_mps: start.power_percent / 100,
    distance_per_tick_m: null,
    gyro_bias_radps: null,
    sensor_angle_deg: null,
    steering_degrees: null,
    stopping_distance_m: 0.02,
    config_fingerprint: "current",
  };
}
beforeEach(async () => {
  vi.useFakeTimers();
  held = false;
  rejected = false;
  pending = null;
  starts = [];
  status = {
    active: false,
    session_id: null,
    kind: "speed",
    driving: false,
    elapsed_s: 0,
    max_power_percent: 20,
    encoder_ticks: 0,
    wall_distance_m: 3,
    gyro_radps: 0,
    sensor_angle_deg: 0,
    blockers: [],
    trials: [],
    config_fingerprint: "current",
  };
  get.mockReset();
  post.mockReset();
  get.mockImplementation(async () => structuredClone(status));
  post.mockImplementation(async (path: string, data: any) => {
    if (path.endsWith("/start")) {
      starts.push(data);
      status = { ...status, active: true, session_id: `run-${starts.length}` };
      if (pending)
        await new Promise<void>((resolve) => {
          pending = resolve;
        });
      return structuredClone(status);
    }
    if (path.endsWith("/heartbeat")) {
      if (held) return structuredClone(status);
      status.trials.push(trial());
      status = {
        ...status,
        active: false,
        session_id: null,
        max_power_percent: Math.min(100, starts.at(-1)!.power_percent + 10),
      };
      return structuredClone(status);
    }
    if (path.endsWith("/preview"))
      return {
        motion_control: {
          max_forward_speed_mps: 0.5,
          max_reverse_speed_mps: 0.5,
        },
      };
    if (path.endsWith("/cancel")) {
      status = { ...status, active: false, session_id: null };
      return structuredClone(status);
    }
    return structuredClone(status);
  });
  pinia = createPinia();
  store = useRobotStore(pinia);
  store.data = structuredClone(toRaw(store.data));
  root = document.createElement("div");
  document.body.append(root);
  app = createApp({ render: () => h(AutomaticCalibration, { kind: "speed" }) });
  app.use(pinia);
  app.mount(root);
  await flush();
});
afterEach(() => {
  app.unmount();
  root.remove();
  vi.useRealTimers();
});
describe("automatic calibration", () => {
  it("opens saved calibration as a result without requesting more runs", async () => {
    app.unmount();
    store.data.motion_control.max_forward_speed_mps = 0.5;
    store.data.calibration_progress = {
      speed: { "motion_control.max_forward_speed_mps": 0.5 },
    };
    app = createApp({
      render: () => h(AutomaticCalibration, { kind: "speed" }),
    });
    app.use(pinia);
    app.mount(root);
    await flush();
    expect(root.textContent).toContain("Calibration saved");
    expect(root.textContent).not.toContain("measurements remaining");
    expect(post).not.toHaveBeenCalled();
    store.data.motion_control.max_forward_speed_mps = 0.4;
    await flush();
    expect(root.textContent).not.toContain("Calibration saved");
    expect(button("Start automatic")).toBeDefined();
  });

  it("chooses reverse when the front boundary has been reached", async () => {
    held = true;
    status.front_clearance_m = 0.59;
    status.rear_clearance_m = 2;
    await vi.advanceTimersByTimeAsync(1000);
    await flush();
    button("Start automatic").click();
    await flush();
    expect(starts[0].direction).toBe("reverse");
  });

  it("preserves the return direction when stopped and restarted without clearance data", async () => {
    held = true;
    button("Start automatic").click();
    await flush();
    expect(starts[0].direction).toBe("forward");
    button("Stop calibration").click();
    await flush();
    button("Start automatic").click();
    await flush();
    expect(starts[1].direction).toBe("reverse");
  });

  it("requires two selected levels within the motor limit", async () => {
    store.data.motors.forEach((m) => {
      m.enabled = true;
      m.max_speed = 20;
    });
    await flush();
    expect(button("Start automatic").disabled).toBe(true);
  });

  it("skips an immobile low power and completes the higher selected levels", async () => {
    const checkbox = [
      ...root.querySelectorAll<HTMLInputElement>('input[type="checkbox"]'),
    ].find((el) => el.value === "10")!;
    checkbox.click();
    await flush();
    const implementation = post.getMockImplementation()!;
    post.mockImplementation(async (path, data) => {
      const result = await implementation(path, data);
      if (path.endsWith("/heartbeat") && starts.at(-1)?.power_percent === 10) {
        const last = status.trials.at(-1)!;
        last.accepted = false;
        last.reason = "No measurable movement at this power.";
        last.mean_speed_mps = null;
        return structuredClone(status);
      }
      return result;
    });
    button("Start automatic").click();
    await flush();
    expect(starts.filter((s) => s.power_percent === 10)).toHaveLength(1);
    expect(starts.at(-1)?.power_percent).toBe(50);
    expect(root.textContent).toContain("below measurable driving speed");
    expect(root.textContent).toContain("Sequence complete");
  });

  it("one Start completes all chosen levels with alternating directions and reviews before saving", async () => {
    button("Start automatic").click();
    await flush();
    expect(starts).toHaveLength(16);
    expect(starts.every((s) => s.automatic)).toBe(true);
    expect(starts.map((s) => s.direction)).toEqual(
      Array.from({ length: 16 }, (_, i) => (i % 2 ? "reverse" : "forward")),
    );
    expect(starts.map((s) => s.power_percent)).toEqual([
      20, 20, 20, 20, 30, 30, 30, 30, 40, 40, 40, 40, 50, 50, 50, 50,
    ]);
    expect(
      post.mock.calls
        .filter(([path]) => path.endsWith("/heartbeat"))
        .every(([, data]) => data.drive === false),
    ).toBe(true);
    expect(
      post.mock.calls.find(([path]) => path.endsWith("/preview"))?.[1]
        .trial_ids,
    ).toHaveLength(16);
    expect(root.textContent).toContain("Sequence complete");
    expect(button("Accept measurements")).toBeDefined();
    expect(post.mock.calls.some(([path]) => path.endsWith("/apply"))).toBe(
      false,
    );
  });
  it("bounds automatic quality retries and retains the selected levels", async () => {
    rejected = true;
    button("Start automatic").click();
    await flush();
    expect(starts).toHaveLength(8);
    expect(root.textContent).toContain(
      "Stopped after four forward attempts at 20%",
    );
    expect(
      root.querySelectorAll('input[type="checkbox"]:checked'),
    ).toHaveLength(4);
  });
  it("Stop cancels the owned run and prevents subsequent starts", async () => {
    held = true;
    button("Start automatic").click();
    await flush();
    button("Stop calibration").click();
    await flush();
    await vi.advanceTimersByTimeAsync(1000);
    expect(post).toHaveBeenCalledWith("px/api/calibration/run-1/cancel");
    expect(starts).toHaveLength(1);
  });
  it("cancels a late start response after Stop", async () => {
    pending = () => {};
    button("Start automatic").click();
    await flush();
    button("Stop calibration").click();
    await flush();
    pending!();
    await flush();
    expect(post).toHaveBeenCalledWith("px/api/calibration/run-1/cancel");
    expect(starts).toHaveLength(1);
    expect(post.mock.calls.some(([path]) => path.endsWith("/heartbeat"))).toBe(
      false,
    );
  });
  it("stops and retains progress after a sensor failure", async () => {
    post
      .mockImplementationOnce(async (_path, data) => {
        starts.push(data);
        return { ...status, active: true, session_id: "sensor-run" };
      })
      .mockImplementationOnce(async () => ({
        ...status,
        trials: [
          {
            ...trial(),
            id: "sensor-run",
            accepted: false,
            reason: "LiDAR readings stopped.",
          },
        ],
      }));
    button("Start automatic").click();
    await flush();
    expect(starts).toHaveLength(1);
    expect(root.textContent).toContain("LiDAR readings stopped.");
  });
});
