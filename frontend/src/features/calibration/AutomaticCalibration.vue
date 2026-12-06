<template>
  <section class="my-4 space-y-4" aria-label="Automatic motion calibration">
    <div v-if="saved" class="space-y-3" aria-live="polite">
      <h4 class="font-semibold">Calibration saved</h4>
      <p v-if="kind === 'speed'">
        Forward: {{ savedForwardPowers || "None" }}. Speed limit
        {{ store.data.motion_control.max_forward_speed_mps?.toFixed(3) }} m/s.
        Reverse: {{ savedReversePowers || "None" }}. Speed limit
        {{ store.data.motion_control.max_reverse_speed_mps?.toFixed(3) }} m/s.
      </p>
      <p v-else>
        LiDAR stop boundary:
        {{ ((store.data.lidar_safety.stop_distance_m ?? 0) * 100).toFixed(1) }}
        cm from the rear axle.
      </p>
      <p v-if="kind === 'speed'">
        To add higher powers for Mapping setup, choose Measure again. Open
        Stopping distance to review the coasting measurements recorded during
        these runs.
      </p>
      <button type="button" class="guide-secondary" @click="saved = false">
        Measure again
      </button>
    </div>
    <template v-else>
      <p v-if="kind === 'speed'">
        These measurements set the calibrated driving range used by Mapping
        setup and motion control. Select the motor powers you want to use,
        including 40% or 50% for faster driving. The result shows the actual
        speed in m/s at each power; motor power and measured speed are different
        quantities.
      </p>
      <p v-else>
        Measure coasting at the highest saved speed in each direction. The
        result sets the LiDAR stopping distance, including the robot body and
        response time.
      </p>
      <p>
        Put the robot on a level floor, wheels straight, facing a broad flat
        wall. Clear the path ahead and behind, with both directions visible to
        LiDAR. Start runs the robot forward and backward automatically. Keep
        this window open. Stop is available throughout the sequence.
      </p>
      <div
        v-if="kind === 'speed'"
        class="rounded-lg border border-slate-400/40 p-3 text-sm"
        aria-label="Saved speed calibration"
      >
        <p class="font-semibold">Saved motor powers</p>
        <p>Forward: {{ savedForwardPowers || "None" }}</p>
        <p>Reverse: {{ savedReversePowers || "None" }}</p>
      </div>
      <fieldset
        v-if="kind === 'speed'"
        :disabled="running || busy"
        class="space-y-2"
      >
        <legend class="font-semibold">
          Choose powers for the next calibration run
        </legend>
        <p class="text-sm">
          Checked powers will be measured when you press Start. Save the results
          with Accept measurements to use them for driving.
        </p>
        <div class="flex flex-wrap gap-3">
          <label
            v-for="value in levelsAvailable"
            :key="value"
            class="flex min-h-11 items-center gap-2"
          >
            <input v-model="levels" type="checkbox" :value="value" />
            {{ value }}%
          </label>
        </div>
        <p class="text-sm">
          Choose one or more levels for this run. Accepted measurements are kept.
          Saving a speed curve requires at least two measured powers in each direction,
          with two agreeing measurements per power. Lower intermediate levels are
          measured first when needed to increase power gradually.
        </p>
      </fieldset>
      <label class="block text-sm font-semibold"
        >Stop boundary from rear axle (cm)
        <input
          v-model.number="stopCm"
          type="number"
          min="20"
          max="500"
          step="5"
          class="measure-input"
          :disabled="running || busy"
        />
        <span class="block text-sm font-normal"
          >Leave room for the whole body and coasting. LiDAR stops each run at
          this boundary or after 3 seconds.</span
        >
      </label>
      <p v-if="kind === 'speed'" class="text-sm">
        Sequence:
        {{ (activeLevels ?? plannedLevels).map((v) => `${v}%`).join(", ") }}.
        {{ plan.remaining }} successful measurements remaining.
      </p>
      <p v-else class="text-sm">
        {{ plan.remaining }} successful measurements remaining.
      </p>
      <CalibrationLidar :status="status" :stop-cm="stopCm" />
      <button type="button" class="guide-secondary" :disabled="running || busy || !status || status.active" @click="reposition">
        Reposition robot
      </button>
      <p class="text-sm">Reposition opens the driving controls. Return here with the same powers, stop boundary and accepted measurements.</p>
      <p v-if="skippedLevels.length" role="status" class="text-sm">
        {{ skippedLevels.join(", ") }}%: below measurable driving speed;
        excluded from the curve.
      </p>
      <p class="text-sm">
        At most four attempts per direction and level in one sequence. Accepted
        measurements remain available while the robot application is running.
      </p>
      <ul
        v-if="otherBlockers.length"
        class="list-inside list-disc text-amber-700 dark:text-amber-300"
      >
        <li v-for="blocker in otherBlockers" :key="blocker">{{ blocker }}</li>
      </ul>
      <button
        v-if="needsSensorConnections"
        type="button"
        class="guide-secondary"
        @click="$emit('open-section', 'localization_sensors')"
      >
        Open sensor connections
      </button>
      <p v-if="selectionIssue" role="alert">{{ selectionIssue }}</p>
      <p v-if="kind === 'speed' && savePlan.missing.length" class="text-sm" aria-label="Speed curve readiness">
        Before saving: {{ savePlan.missing.join(' · ') }}. You can measure one power at a time.
      </p>
      <p v-if="kind === 'speed' && !status?.speed_curves_reusable && (savedForwardPowers || savedReversePowers)" class="text-sm">
        Saved points are not confirmed for this setup. Measure at least two powers in each direction to build replacement curves.
      </p>
      <p v-if="clearanceIssue && !plan.complete" role="alert" class="text-amber-700 dark:text-amber-300">{{ clearanceIssue }}</p>
      <p v-if="!stoppingReady" role="alert">Complete Driving speed first.</p>
      <p v-if="error" role="alert" class="text-red-600 dark:text-red-300">
        {{ error }}
      </p>
      <p aria-live="polite">{{ message }}</p>
      <div class="flex flex-wrap gap-3">
        <button
          v-if="!running && !proposal"
          type="button"
          class="guide-primary"
          :disabled="busy || !canStart"
          @click="startSequence"
        >
          {{
            plan.complete
              ? "Review measurements"
              : "Start automatic calibration"
          }}
        </button>
        <button
          v-if="running"
          type="button"
          class="guide-secondary"
          @click="stop"
        >
          Stop calibration
        </button>
      </div>
      <ul
        class="grid gap-2 text-sm sm:grid-cols-2"
        aria-label="Measurement progress"
      >
        <li v-for="step in plan.steps" :key="`${step.power}-${step.direction}`">
          {{ speedStepLabel(step) }}: {{ Math.min(2, step.trials.length) }}/2
        </li>
      </ul>
      <div
        v-if="proposal"
        class="space-y-3 rounded-lg border border-sky-500 p-4"
      >
        <h4 class="font-semibold">Measurements to save</h4>
        <ul>
          <li v-for="line in reviewLines(proposal)" :key="line">{{ line }}</li>
        </ul>
        <p v-if="kind === 'speed'">
          The highest measured speeds become the forward and reverse limits.
          Measure Stopping distance at these speeds before autonomous driving.
        </p>
        <button
          type="button"
          class="guide-primary"
          :disabled="busy"
          @click="apply"
        >
          Accept measurements
        </button>
      </div>
      <details v-if="trials.length">
        <summary>Recorded measurements ({{ trials.length }})</summary>
        <ul class="space-y-2 text-sm">
          <li v-for="trial in trials" :key="trial.id">
            {{ trialSummary(trial) }}
          </li>
        </ul>
      </details>
    </template>
  </section>
</template>
<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { robotApi } from "@/api";
import { useRobotStore, usePopupStore } from "@/features/settings/stores";
import { useControllerStore } from "@/features/controller/store";
import { useCalibrationStore } from "./store";
import CalibrationLidar from "./CalibrationLidar.vue";
import type { Data } from "@/features/settings/stores/robot";
import {
  CalibrationLease,
  calibrationError,
  calibrationPath,
  type CalibrationStatus,
  type Trial,
} from "./session";
import { speedPlan, speedStepLabel, speedApplyPlan } from "./speedPlan";
import { stoppingPlan } from "./stoppingPlan";
import { guideProgress } from "./progress";
import { reviewLines, trialSummary } from "./guides";
const props = defineProps<{
  kind: "speed" | "stopping";
  suspended?: boolean;
}>();
defineEmits<{ "open-section": [section: string] }>();
const store = useRobotStore();
const preparation = useCalibrationStore();
const popup = usePopupStore();
const controller = useControllerStore();
preparation.drafts[props.kind] ??= {
  levels: [20, 30, 40, 50],
  stopCm: Math.ceil(Math.max(0.6, store.data.lidar_safety.stop_distance_m ?? 0) * 100),
  measuring: false,
};
const draft = preparation.drafts[props.kind]!;
const saved = computed({
  get: () => !draft.measuring && guideProgress(store.data, props.kind).state === "complete",
  set: (value: boolean) => { draft.measuring = !value; },
});
function reposition() {
  if (running.value || busy.value || !status.value || status.value.active) return;
  controller.stop();
  draft.measuring = true;
  preparation.guide = props.kind;
  preparation.repositioning = true;
  popup.isOpen = false;
}
const savedForwardPowers = computed(() =>
  store.data.motion_control.forward_speed_curve
    .map((p) => `${p.power_percent}%`)
    .join(", "),
);
const savedReversePowers = computed(() =>
  store.data.motion_control.reverse_speed_curve
    .map((p) => `${p.power_percent}%`)
    .join(", "),
);
const skippedLevels = ref<number[]>([]);
const status = ref<CalibrationStatus | null>(null);
const levels = computed({ get: () => draft.levels, set: (value: number[]) => { draft.levels = value; } });
const stopCm = computed({ get: () => draft.stopCm, set: (value: number) => { draft.stopCm = value; } });
const running = ref(false),
  busy = ref(false),
  error = ref(""),
  message = ref("");
const proposal = ref<Record<string, any> | null>(null);
const limit = computed(() =>
  Math.min(
    100,
    ...store.data.motors
      .filter((m) => m.enabled)
      .map((m) => m.max_speed ?? 100),
  ),
);
const levelsAvailable = computed(() =>
  Array.from({ length: Math.floor(limit.value / 10) }, (_, i) => (i + 1) * 10),
);
const plannedLevels = computed(() => {
  const values = levels.value.filter(
    (v) => v <= limit.value && !skippedLevels.value.includes(v),
  );
  const ceiling = status.value?.max_power_percent ?? 20;
  const maximum = Math.max(0, ...values);
  for (let value = ceiling; value < maximum; value += 10)
    if (!skippedLevels.value.includes(value)) values.push(value);
  return [...new Set(values)].sort((a, b) => a - b);
});
// Freeze the plan while the server unlocks higher power levels.
const activeLevels = ref<number[] | null>(null);
const trials = computed(() =>
  (status.value?.trials ?? []).filter(
    (t) =>
      t.kind === props.kind &&
      (!status.value?.config_fingerprint ||
        t.config_fingerprint === status.value.config_fingerprint),
  ),
);
const plan = computed(() =>
  props.kind === "speed"
    ? speedPlan(trials.value, activeLevels.value ?? plannedLevels.value)
    : stoppingPlan(trials.value, store.data.motion_control),
);
const stoppingReady = computed(
  () =>
    props.kind !== "stopping" ||
    stoppingPlan([], store.data.motion_control).configured,
);
const otherBlockers = computed(() => (status.value?.blockers ?? []).filter(
  (blocker) => blocker !== status.value?.lidar?.message,
));
const needsSensorConnections = computed(() => otherBlockers.value.length > 0 ||
  ["disabled", "no_scan", "stale"].includes(status.value?.lidar?.state ?? ""));
const clearanceIssue = computed(() => {
  const current = status.value;
  if (!current?.lidar) return "";
  if (current.front_clearance_m == null || current.rear_clearance_m == null)
    return "LiDAR needs at least five returns in each driving sector. Check the front and rear areas in the scan before starting.";
  if (Math.max(current.front_clearance_m, current.rear_clearance_m) <= stopCm.value / 100)
    return "Both directions are inside the stop boundary. Reposition the robot in a longer clear space.";
  return "";
});
const savePlan = computed(() => speedApplyPlan(trials.value, store.data.motion_control, status.value?.speed_curves_reusable === true));
const selectedForSave = computed(() => props.kind === "speed" ? savePlan.value.selectedIds : plan.value.selectedIds);
const selectionIssue = computed(() => props.kind === "speed" && !levels.value.some((v) => v <= limit.value)
  ? "Choose at least one motor power to measure." : "");
const canStart = computed(() => {
  if (!status.value || status.value.active || selectionIssue.value) return false;
  if (plan.value.complete) return props.kind !== "speed" || savePlan.value.ready;
  return !status.value.blockers.length && !clearanceIssue.value && stoppingReady.value &&
    Number.isFinite(stopCm.value) && stopCm.value >= 20 && stopCm.value <= 500;
});
let lease: CalibrationLease | null = null;
let id: string | null = null;
let mounted = true;
let generation = 0;
let lastDirection: Trial["direction"] = "reverse";
let positioning = false;
let attempts = new Map<string, number>();
let timer: ReturnType<typeof setInterval>;
let pollTicks = 0;
async function poll() {
  if (id || busy.value || running.value) return;
  try {
    const result = await robotApi.get<CalibrationStatus>(
      `${calibrationPath}/status`,
      { params: { kind: props.kind, stop_distance_m: stopCm.value / 100 } },
    );
    if (mounted && !id && !running.value) status.value = result;
  } catch (e) {
    status.value = null;
    error.value = calibrationError(e);
  }
}
async function startSequence() {
  error.value = "";
  proposal.value = null;
  activeLevels.value = [...plannedLevels.value];
  attempts = new Map();
  if (
    status.value?.front_clearance_m != null &&
    status.value?.rear_clearance_m != null
  ) {
    lastDirection =
      status.value.rear_clearance_m > status.value.front_clearance_m
        ? "forward"
        : "reverse";
  }
  running.value = true;
  await nextRun();
}
async function nextRun() {
  if (!running.value || !mounted || props.suspended || document.hidden) {
    await stop();
    return;
  }
  if (plan.value.complete) {
    running.value = false;
    if (props.kind === "speed" && !savePlan.value.ready) {
      message.value = "Selected powers measured. Choose another power to complete the speed curves; accepted measurements are kept.";
      return;
    }
    await preview();
    return;
  }
  const missing = plan.value.steps.filter((s) => s.trials.length < 2);
  const power = missing[0].power;
  const group = plan.value.steps.filter(
    (s) => props.kind === "stopping" || s.power === power,
  );
  const direction = lastDirection === "forward" ? "reverse" : "forward";
  const step = group.find((s) => s.direction === direction) ?? group[0];
  positioning = step.trials.length >= 2;
  const key = `${step.direction}-${step.power}`;
  if ((attempts.get(key) ?? 0) >= 4) {
    running.value = false;
    error.value = `Stopped after four ${step.direction} attempts at ${step.power}%. ${plan.value.remaining} measurements still needed. Accepted results are retained. Review the recorded results before restarting.`;
    return;
  }
  attempts.set(key, (attempts.get(key) ?? 0) + 1);
  busy.value = true;
  const token = generation;
  try {
    const result = await robotApi.post<CalibrationStatus>(
      `${calibrationPath}/start`,
      {
        kind: props.kind,
        direction: step.direction,
        power_percent: step.power,
        stop_distance_m: stopCm.value / 100,
        max_duration_s: 3,
        clear_path_confirmed: true,
        automatic: true,
      },
    );
    if (!result.session_id) throw new Error("Missing calibration session");
    if (
      !mounted ||
      !running.value ||
      token !== generation ||
      document.hidden ||
      props.suspended
    ) {
      await robotApi.post(`${calibrationPath}/${result.session_id}/cancel`);
      return;
    }
    id = result.session_id;
    status.value = result;
    lastDirection = step.direction;
    message.value = positioning
      ? `${speedStepLabel(step)} — return run to make room for the next measurement.`
      : `${speedStepLabel(step)} — starting automatically. Attempt ${attempts.get(key)} of 4.`;
    lease = new CalibrationLease(id, receive, (reason) => {
      error.value = reason;
      void stop();
    });
    await lease.heartbeat();
  } catch (e) {
    error.value = calibrationError(e);
    running.value = false;
  } finally {
    busy.value = false;
  }
}
function receive(result: CalibrationStatus) {
  if (!mounted || !running.value) return;
  status.value = result;
  if (result.active) {
    message.value = `${lastDirection === "forward" ? "Forward" : "Reverse"} — ${result.driving ? (positioning ? "return run to make room" : "measuring speed") : "waiting for the robot to settle"} (${result.elapsed_s.toFixed(1)} s)`;
    return;
  }
  const trial = result.trials.find((t) => t.id === id);
  lease?.close();
  lease = null;
  id = null;
  if (
    props.kind === "speed" &&
    trial &&
    !trial.accepted &&
    trial.reason.startsWith("No measurable")
  ) {
    skippedLevels.value.push(trial.power_percent);
    activeLevels.value =
      activeLevels.value?.filter((v) => v !== trial.power_percent) ?? [];
    if (activeLevels.value.length < 1) {
      running.value = false;
      error.value = `${trial.power_percent}% is below measurable driving speed. Select a higher power to measure.`;
      return;
    }
    void nextRun();
    return;
  }
  if (
    trial &&
    !trial.accepted &&
    /^(Speed was not steady|Not enough steady movement)/.test(trial.reason)
  ) {
    message.value = `${trial.reason} Retrying automatically after the opposite direction.`;
    void nextRun();
    return;
  }
  if (!trial?.accepted) {
    running.value = false;
    error.value =
      trial?.reason ??
      "Measurement ended without a result. Accepted measurements are retained.";
    return;
  }
  void nextRun();
}
async function preview() {
  busy.value = true;
  try {
    proposal.value = await robotApi.post(`${calibrationPath}/preview`, {
      trial_ids: selectedForSave.value,
    });
    message.value = "Sequence complete. Review and save the measured results.";
  } catch (e) {
    error.value = calibrationError(e);
  } finally {
    busy.value = false;
  }
}
async function apply() {
  busy.value = true;
  error.value = "";
  try {
    await robotApi.post(`${calibrationPath}/apply`, {
      trial_ids: selectedForSave.value,
    });
    store.data = await robotApi.get<Data>("px/api/settings/config");
    proposal.value = null;
    saved.value = true;
    message.value = "Measurements saved and applied.";
    activeLevels.value = null;
  } catch (e) {
    error.value = calibrationError(e);
  } finally {
    busy.value = false;
  }
}
async function stop() {
  generation++;
  running.value = false;
  const owned = id;
  id = null;
  lease?.close();
  lease = null;
  if (owned) {
    try {
      status.value = await robotApi.post(`${calibrationPath}/${owned}/cancel`);
    } catch (e) {
      error.value = calibrationError(e);
    }
  }
  message.value = "Calibration stopped. Accepted measurements are retained.";
}
function hidden() {
  if (document.hidden) void stop();
}
watch(
  () => guideProgress(store.data, props.kind).state,
  (state) => {
    if (state !== "complete") saved.value = false;
  },
);
watch(
  () => props.suspended,
  (value) => {
    if (value) void stop();
  },
);
watch(
  levels,
  () => {
    activeLevels.value = null;
    proposal.value = null;
    skippedLevels.value = [];
  },
  { deep: true },
);
onMounted(() => {
  void poll();
  timer = setInterval(() => {
    if (lease) void lease.heartbeat();
    else if (++pollTicks % 10 === 0) void poll();
  }, 100);
  document.addEventListener("visibilitychange", hidden);
});
onUnmounted(() => {
  mounted = false;
  clearInterval(timer);
  document.removeEventListener("visibilitychange", hidden);
  void stop();
});
</script>
