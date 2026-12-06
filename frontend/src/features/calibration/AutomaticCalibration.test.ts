// @vitest-environment jsdom
import { createApp, h, nextTick, toRaw, type App } from "vue";
import { createPinia } from "pinia";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AutomaticCalibration from "./AutomaticCalibration.vue";
import { useRobotStore } from "@/features/settings/stores";
import { useCalibrationStore } from "./store";
import { usePopupStore } from "@/features/settings/stores";
import { useControllerStore } from "@/features/controller/store";
import CalibrationReturn from "./CalibrationReturn.vue";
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
  it("separates saved powers from the checked powers selected for a new run", async () => {
    store.data.motion_control.forward_speed_curve = [
      { power_percent: 20, speed_mps: 0.04 },
      { power_percent: 30, speed_mps: 0.11 },
    ];
    store.data.motion_control.reverse_speed_curve = [
      { power_percent: 20, speed_mps: 0.03 },
      { power_percent: 30, speed_mps: 0.12 },
    ];
    await flush();
    const saved = root.querySelector('[aria-label="Saved speed calibration"]');
    expect(saved?.textContent).toContain("Forward: 20%, 30%");
    expect(saved?.textContent).not.toContain("50%");
    expect(
      root.querySelector<HTMLInputElement>('input[value="50"]')?.checked,
    ).toBe(true);
    expect(root.textContent).toContain(
      "Checked powers will be measured when you press Start",
    );
  });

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

  it("allows one level within the motor limit and explains what remains before saving", async () => {
    store.data.motors.forEach((m) => {
      m.enabled = true;
      m.max_speed = 20;
    });
    await flush();
    expect(button("Start automatic").disabled).toBe(false);
    button("Start automatic").click();
    await flush();
    expect(starts).toHaveLength(4);
    expect(starts.every((start) => start.power_percent === 20)).toBe(true);
    expect(root.textContent).toContain("forward: 1/2 power levels");
    expect(root.textContent).toContain("Choose another power");
    expect(post.mock.calls.some(([path]) => path.endsWith("/preview"))).toBe(false);
  });

  it("resumes only 40% and retains completed groups outside the next run", async () => {
    status.max_power_percent = 50;
    status.front_clearance_m = 0.7;
    status.rear_clearance_m = 1.5;
    for (const direction of ["forward", "reverse"] as const) {
      for (const power of direction === "forward" ? [30, 40, 50] : [30]) {
        starts.push({ direction, power_percent: power, automatic: true });
        for (const n of [1, 2]) {
          status.session_id = `recorded-${direction}-${power}-${n}`;
          status.trials.push(trial());
        }
      }
    }
    starts = [];
    status.session_id = null;
    for (const checkbox of root.querySelectorAll<HTMLInputElement>('input[type="checkbox"]')) {
      if (checkbox.checked !== (checkbox.value === "40")) { checkbox.click(); await flush(); }
    }
    await vi.advanceTimersByTimeAsync(1000);
    await flush();
    expect(button("Start automatic").disabled).toBe(false);
    button("Start automatic").click();
    await flush();
    expect(starts.map((start) => [start.direction, start.power_percent])).toEqual([
      ["reverse", 40], ["forward", 40], ["reverse", 40],
    ]);
    const ids = post.mock.calls.find(([path]) => path.endsWith("/preview"))?.[1].trial_ids;
    expect(ids).toContain("recorded-forward-50-1");
    expect(ids).toContain("recorded-reverse-30-1");
    expect(ids).toContain("run-3");
    expect(button("Accept measurements")).toBeDefined();
  });

  it("explains an empty power selection beside Start", async () => {
    for (const checkbox of root.querySelectorAll<HTMLInputElement>('input[type="checkbox"]:checked')) { checkbox.click(); await flush(); }
    await flush();
    expect(button("Review measurements").disabled).toBe(true);
    expect(root.textContent).toContain("Choose at least one motor power to measure");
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

vi.mock("@/features/settings/components/robot/LidarScanPreview.vue", () => ({ default: { render: () => null } }));

it("preserves preparation across reposition and returns stopped without restarting", async () => {
  const popup = usePopupStore(pinia);
  popup.isOpen = true;
  const controller = useControllerStore(pinia);
  const stop = vi.spyOn(controller, "stop").mockImplementation(() => {});
  const input = root.querySelector<HTMLInputElement>('input[type="number"]')!;
  input.value = "75";
  input.dispatchEvent(new Event("input", { bubbles: true }));
  const ten = root.querySelector<HTMLInputElement>('input[type="checkbox"]')!;
  ten.click();
  await flush();
  button("Reposition robot").click();
  await flush();
  expect(stop).toHaveBeenCalledOnce();
  expect(popup.isOpen).toBe(false);
  expect(useCalibrationStore(pinia).guide).toBe("speed");
  app.unmount();
  app = createApp({ render: () => h(CalibrationReturn) });
  app.use(pinia).mount(root);
  button("Stop & return").click();
  await flush();
  expect(stop).toHaveBeenCalledTimes(2);
  expect(popup.isOpen).toBe(true);
  expect(popup.robotSection).toBe("guided-calibration");
  app.unmount();
  app = createApp({ render: () => h(AutomaticCalibration, { kind: "speed" }) });
  app.use(pinia).mount(root);
  await flush();
  expect(root.querySelector<HTMLInputElement>('input[type="number"]')!.value).toBe("75");
  expect(root.querySelector<HTMLInputElement>('input[type="checkbox"]')!.checked).toBe(true);
  expect(starts).toHaveLength(0);
  expect(button("Start automatic calibration").disabled).toBe(false);
});

it("explains a blocked rear direction independently of the front wall", async () => {
  status.front_clearance_m = 1.35;
  status.rear_clearance_m = 0.45;
  status.lidar = {state: "angled_wall", message: "Turn the robot to face the wall squarely.", forward_points: 31, wall_angle_deg: 12, wall_distance_m: null};
  status.blockers = [status.lidar.message];
  await vi.advanceTimersByTimeAsync(1000);
  await flush();
  expect(root.textContent).toContain("Turn the robot to face the wall squarely.");
  expect(root.textContent).toContain("45 cm from rear axle");
  expect(root.textContent).toContain("no room to drive backward");
  expect(button("Start automatic calibration").disabled).toBe(true);
  expect(button("Reposition robot").disabled).toBe(false);
  status.lidar.state = "ready";
  status.lidar.message = "Front wall detected.";
  status.blockers = [];
  await vi.advanceTimersByTimeAsync(1000);
  await flush();
  expect(button("Start automatic calibration").disabled).toBe(false);
  status.front_clearance_m = 0.5;
  await vi.advanceTimersByTimeAsync(1000);
  await flush();
  expect(button("Start automatic calibration").disabled).toBe(true);
  expect(root.textContent).toContain("Both directions are inside");
});
