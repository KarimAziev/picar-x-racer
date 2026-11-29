import { describe, expect, it } from "vitest";
import { stoppingPlan } from "@/features/calibration/stoppingPlan";
import type { Trial } from "@/features/calibration/session";
import type { MotionControlConfig } from "@/features/settings/stores/robot";

const motion: MotionControlConfig = {
  enabled: false,
  control_frequency_hz: 20,
  command_timeout_ms: 250,
  max_forward_speed_mps: 0.14474700328817114,
  max_reverse_speed_mps: 0.14662034026460144,
  forward_speed_curve: [
    { power_percent: 20, speed_mps: 0.059 },
    { power_percent: 30, speed_mps: 0.14474700328817114 },
  ],
  reverse_speed_curve: [
    { power_percent: 20, speed_mps: 0.061 },
    { power_percent: 30, speed_mps: 0.14662034026460144 },
  ],
};
function trial(
  direction: Trial["direction"],
  speed: number,
  power = 30,
): Trial {
  return {
    id: `${direction}-${speed}`,
    kind: "stopping",
    accepted: true,
    reason: "",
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
    stopping_distance_m: 0.025,
  };
}
describe("stopping calibration plan", () => {
  it("excludes slower runs, including runs at the requested power, while keeping faster stops", () => {
    const slow = [
      trial("forward", 0.06, 20),
      trial("reverse", 0.06, 20),
      trial("forward", 0.136618),
      trial("forward", 0.137166),
    ];
    const eligible = [
      trial("forward", 0.144764),
      trial("forward", 0.143187),
      trial("reverse", 0.144743),
      trial("reverse", 0.143738),
      { ...trial("reverse", 0.26, 40), stopping_distance_m: 0.06 },
    ];
    const plan = stoppingPlan([...slow, ...eligible], motion);
    expect(plan.complete).toBe(true);
    expect(plan.remaining).toBe(0);
    expect(plan.selectedIds).toEqual(
      expect.arrayContaining(eligible.map((t) => t.id)),
    );
    expect(plan.selectedIds).toHaveLength(eligible.length);
    expect(plan.steps.map((step) => step.power)).toEqual([30, 30]);
    expect(
      Math.max(
        ...plan.steps.flatMap((step) =>
          step.trials.map((t) => t.stopping_distance_m ?? 0),
        ),
      ),
    ).toBe(0.06);
  });
  it("requests only the missing direction at its calibrated power", () => {
    const custom = {
      ...motion,
      reverse_speed_curve: [
        { power_percent: 35, speed_mps: 0.14662034026460144 },
      ],
    };
    expect(stoppingPlan([], custom).next).toMatchObject({
      direction: "forward",
      power: 30,
    });
    const plan = stoppingPlan(
      [
        trial("forward", 0.145),
        trial("forward", 0.144),
        trial("reverse", 0.145),
      ],
      custom,
    );
    expect(plan.next).toMatchObject({ direction: "reverse", power: 35 });
    expect(plan.remaining).toBe(1);
  });
  it("matches the 95% boundary and rejects missing, nonfinite or rejected measurements", () => {
    const threshold = motion.max_forward_speed_mps! * 0.95;
    const valid = trial("forward", threshold);
    const plan = stoppingPlan(
      [
        valid,
        trial("forward", threshold - 0.000001),
        trial("reverse", NaN),
        trial("reverse", Infinity),
        { ...trial("reverse", 0.145), accepted: false },
        { ...trial("reverse", 0.146), mean_speed_mps: null },
        { ...trial("reverse", 0.147), kind: "speed" },
      ],
      motion,
    );
    expect(plan.selectedIds).toEqual([valid.id]);
    expect(plan.remaining).toBe(3);
    expect(
      stoppingPlan([], { ...motion, max_forward_speed_mps: null }).configured,
    ).toBe(false);
    expect(
      stoppingPlan([], { ...motion, forward_speed_curve: [] }).configured,
    ).toBe(false);
  });
});
