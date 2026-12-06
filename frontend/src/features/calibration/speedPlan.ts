import type { Trial } from "@/features/calibration/session";
import { isNumber } from "@/util/guards";
import type { MotionControlConfig } from "@/features/settings/stores/robot";

type SpeedTrial = Trial & { mean_speed_mps: number };
export interface SpeedStep {
  direction: Trial["direction"];
  power: number;
  trials: SpeedTrial[];
}

function consistentTrials(trials: SpeedTrial[]): SpeedTrial[] {
  const sorted = [...trials].sort(
    (a, b) => a.mean_speed_mps - b.mean_speed_mps,
  );
  const spread = (items: SpeedTrial[]) =>
    items.length
      ? items[items.length - 1].mean_speed_mps / items[0].mean_speed_mps
      : Infinity;
  return sorted.reduce<SpeedTrial[]>((best, first, index) => {
    const group = sorted
      .slice(index)
      .filter((trial) => trial.mean_speed_mps / first.mean_speed_mps <= 1.1);
    return group.length > best.length ||
      (group.length === best.length && spread(group) < spread(best))
      ? group
      : best;
  }, []);
}

export function speedPlan(trials: Trial[], requestedLevels?: number[]) {
  const accepted = trials.filter(
    (trial): trial is SpeedTrial =>
      trial.kind === "speed" &&
      trial.accepted &&
      isNumber(trial.mean_speed_mps) &&
      Number.isFinite(trial.mean_speed_mps) &&
      trial.mean_speed_mps > 0,
  );
  const recordedLevels = [
    ...new Set(accepted.map((trial) => trial.power_percent)),
  ].sort((a, b) => a - b);
  const first = recordedLevels[0] ?? 20;
  const levels =
    requestedLevels !== undefined
      ? [...new Set(requestedLevels)].sort((a, b) => a - b)
      : recordedLevels.length >= 2
        ? recordedLevels
        : [first, first < 100 ? Math.min(100, first + 10) : 90].sort(
            (a, b) => a - b,
          );
  const directions: Trial["direction"][] = ["forward", "reverse"];
  const steps: SpeedStep[] = levels.flatMap((power) =>
    directions.map((direction) => ({
      power,
      direction,
      trials: consistentTrials(
        accepted.filter(
          (trial) =>
            trial.power_percent === power && trial.direction === direction,
        ),
      ),
    })),
  );
  const next = steps.find((step) => step.trials.length < 2);
  return {
    steps,
    next,
    complete: !next,
    selectedIds: steps.flatMap((step) => step.trials.map((trial) => trial.id)),
    remaining: steps.reduce(
      (count, step) => count + Math.max(0, 2 - step.trials.length),
      0,
    ),
  };
}

export function speedStepLabel(
  step: Pick<SpeedStep, "direction" | "power">,
): string {
  return `${step.direction === "forward" ? "Forward" : "Reverse"} at ${step.power}%`;
}

/** Review all complete groups from this setup, including powers outside the next run. */
export function speedApplyPlan(
  trials: Trial[],
  motion: MotionControlConfig,
  reuseSaved: boolean,
) {
  const completeSteps = speedPlan(trials).steps.filter(
    (step) => step.trials.length >= 2,
  );
  const directions = (["forward", "reverse"] as const).map((direction) => {
    const powers = new Set(
      reuseSaved
        ? motion[`${direction}_speed_curve`].map((point) => point.power_percent)
        : [],
    );
    completeSteps
      .filter((step) => step.direction === direction)
      .forEach((step) => powers.add(step.power));
    return { direction, count: powers.size };
  });
  return {
    ready: completeSteps.length > 0 && directions.every(({ count }) => count >= 2),
    selectedIds: completeSteps.flatMap((step) =>
      step.trials.map((trial) => trial.id),
    ),
    missing: directions
      .filter(({ count }) => count < 2)
      .map(({ direction, count }) => `${direction}: ${count}/2 power levels`),
  };
}
