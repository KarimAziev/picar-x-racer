import type { Trial } from "@/features/calibration/session";
import type { MotionControlConfig } from "@/features/settings/stores/robot";
import { isNumber } from "@/util/guards";

export function stoppingPlan(trials: Trial[], motion: MotionControlConfig) {
  const directions: Trial["direction"][] = ["forward", "reverse"];
  const steps = directions.map((direction) => {
    const limit = motion[`max_${direction}_speed_mps`];
    const curve = motion[`${direction}_speed_curve`];
    const power = Math.max(0, ...curve.map((point) => point.power_percent));
    const minimumSpeed = isNumber(limit) && limit > 0 ? limit * 0.95 : Infinity;
    return {
      direction,
      power,
      minimumSpeed,
      trials: trials.filter(
        (trial) =>
          trial.kind === "stopping" &&
          trial.accepted &&
          trial.direction === direction &&
          isNumber(trial.mean_speed_mps) &&
          Number.isFinite(trial.mean_speed_mps) &&
          trial.mean_speed_mps >= minimumSpeed,
      ),
    };
  });
  const configured = steps.every(
    (step) => step.power > 0 && Number.isFinite(step.minimumSpeed),
  );
  const next = steps.find((step) => step.trials.length < 2);
  return {
    steps,
    configured,
    next,
    complete: configured && !next,
    selectedIds: steps.flatMap((step) => step.trials.map((trial) => trial.id)),
    remaining: steps.reduce(
      (count, step) => count + Math.max(0, 2 - step.trials.length),
      0,
    ),
  };
}
