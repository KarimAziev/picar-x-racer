// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import type { Trial } from "@/features/calibration/session";
import { speedApplyPlan, speedPlan } from "@/features/calibration/speedPlan";
import { createPinia } from "pinia";
import { useRobotStore } from "@/features/settings/stores";

function trials(
  direction: Trial["direction"],
  power: number,
  speeds: number[],
): Trial[] {
  return speeds.map((speed, index) => ({
    id: `${direction}-${power}-${index}`,
    kind: "speed",
    accepted: true,
    reason: "",
    direction,
    power_percent: power,
    mean_speed_mps: speed,
    duration_s: 4,
    distance_m: null,
    minimum_speed_mps: null,
    maximum_speed_mps: null,
    distance_per_tick_m: null,
    gyro_bias_radps: null,
    sensor_angle_deg: null,
    steering_degrees: null,
    stopping_distance_m: null,
  }));
}

describe("speed calibration plan", () => {
  it("reviews all completed groups and excludes an incomplete power", () => {
    const motion = useRobotStore(createPinia()).data.motion_control;
    const samples = [30, 40, 50].flatMap((power) => trials("forward", power, [power / 100, power / 100]));
    samples.push(...trials("reverse", 30, [0.3, 0.3]), ...trials("reverse", 40, [0.4, 0.4]), ...trials("reverse", 50, [0.5]));
    const plan = speedApplyPlan(samples, motion, false);
    expect(plan.ready).toBe(true);
    expect(plan.selectedIds).toContain("forward-50-0");
    expect(plan.selectedIds).not.toContain("reverse-50-0");
    expect(plan.selectedIds).toHaveLength(10);
  });

  it("reuses saved points only when the backend confirms their setup", () => {
    const motion = useRobotStore(createPinia()).data.motion_control;
    motion.forward_speed_curve = motion.reverse_speed_curve = [
      { power_percent: 20, speed_mps: 0.2 },
      { power_percent: 30, speed_mps: 0.3 },
    ];
    const samples = trials("reverse", 40, [0.4, 0.4]);
    expect(speedApplyPlan(samples, motion, true).ready).toBe(true);
    expect(speedApplyPlan(samples, motion, false)).toMatchObject({
      ready: false,
      missing: ["forward: 0/2 power levels", "reverse: 1/2 power levels"],
    });
    expect(speedApplyPlan([], motion, true).ready).toBe(false);
  });

  it("keeps every selected power through 50% in the measured curve", () => {
    const samples = [20, 30, 40, 50].flatMap((power) => [
      ...trials("forward", power, [power / 100, power / 100]),
      ...trials("reverse", power, [power / 100, power / 100]),
    ]);
    expect(speedPlan(samples).steps.map((step) => step.power)).toEqual([
      20, 20, 30, 30, 40, 40, 50, 50,
    ]);
    const selected = speedPlan(samples, [30, 50]);
    expect(selected.complete).toBe(true);
    expect(selected.steps.map((step) => step.power)).toEqual([30, 30, 50, 50]);
    expect(selected.selectedIds).toHaveLength(8);
    expect(
      speedPlan(
        samples.filter((t) => t.power_percent < 50),
        [20, 30, 40, 50],
      ).remaining,
    ).toBe(4);
  });

  it("advances through two repetitions in both directions at two power levels", () => {
    expect(speedPlan([]).next).toMatchObject({
      direction: "forward",
      power: 20,
    });
    const forward = trials("forward", 20, [0.06, 0.059]);
    expect(speedPlan(forward).next).toMatchObject({
      direction: "reverse",
      power: 20,
    });
    const low = [...forward, ...trials("reverse", 20, [0.06, 0.061])];
    expect(speedPlan(low).next).toMatchObject({
      direction: "forward",
      power: 30,
    });
    const high = [...low, ...trials("forward", 30, [0.14, 0.145])];
    expect(speedPlan(high).next).toMatchObject({
      direction: "reverse",
      power: 30,
    });
    const plan = speedPlan([...high, ...trials("reverse", 30, [0.141, 0.152])]);
    expect(plan.complete).toBe(true);
    expect(plan.next).toBeUndefined();
    expect(plan.remaining).toBe(0);
  });

  it("uses the largest consistent group and breaks ties by the tightest spread", () => {
    const plan = speedPlan([
      ...trials("forward", 20, [0.06, 0.055, 0.058, 0.059]),
      ...trials(
        "reverse",
        20,
        [
          0.062975, 0.066739, 0.060044, 0.056338, 0.060984, 0.060861, 0.061884,
          0.060954, 0.056163,
        ],
      ),
      ...trials("forward", 30, [0.13943, 0.145338, 0.144747]),
      ...trials("reverse", 30, [0.140872, 0.152369]),
    ]);
    expect(plan.complete).toBe(true);
    expect(plan.selectedIds).toHaveLength(15);
    expect(plan.steps[1].trials.map((trial) => trial.mean_speed_mps)).toEqual([
      0.060044, 0.060861, 0.060954, 0.060984, 0.061884, 0.062975,
    ]);
    plan.steps.forEach((step) => {
      const speeds = step.trials.map((trial) => trial.mean_speed_mps);
      expect(speeds.length).toBeGreaterThanOrEqual(2);
      expect(Math.max(...speeds) / Math.min(...speeds)).toBeLessThanOrEqual(
        1.1,
      );
    });
  });

  it("requires a repeat when accepted trials disagree and ignores rejected or invalid readings", () => {
    const group = trials("forward", 20, [0.05, 0.08, 0, Infinity, NaN]);
    const rejected = { ...group[0], id: "rejected", accepted: false };
    const missing = { ...group[0], id: "missing", mean_speed_mps: null };
    const other = { ...group[0], id: "other", kind: "stopping" as const };
    const plan = speedPlan([...group, rejected, missing, other]);
    expect(plan.next).toMatchObject({ direction: "forward", power: 20 });
    expect(plan.selectedIds).toEqual([group[0].id]);
    expect(plan.remaining).toBe(7);
  });

  it("resumes existing power levels without requesting a third level", () => {
    const plan = speedPlan([
      ...trials("forward", 15, [0.04, 0.041]),
      ...trials("reverse", 15, [0.04, 0.041]),
      ...trials("forward", 25, [0.1, 0.102]),
      ...trials("reverse", 25, [0.1, 0.102]),
    ]);
    expect(plan.complete).toBe(true);
    expect(plan.steps.map((step) => step.power)).toEqual([15, 15, 25, 25]);
  });
});
