<template>
  <section class="my-4 space-y-4" aria-label="Automatic motion calibration">
    <div v-if="saved" class="space-y-3" aria-live="polite">
      <h4 class="font-semibold">Calibration saved</h4>
      <p v-if="kind === 'speed'">
        Calibrated powers: {{ savedPowers }}. Forward limit
        {{ store.data.motion_control.max_forward_speed_mps?.toFixed(3) }} m/s;
        reverse limit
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
      <fieldset
        v-if="kind === 'speed'"
        :disabled="running || busy"
        class="space-y-2"
      >
        <legend class="font-semibold">Motor powers to measure</legend>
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
          Choose at least two levels. Two agreeing measurements per direction
          and level are required. Lower intermediate levels are measured first
          when needed to increase power gradually.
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
      <p
        v-if="
          status?.front_clearance_m != null && status?.rear_clearance_m != null
        "
        class="text-sm"
      >
        LiDAR clearance from rear axle: front
        {{ status.front_clearance_m.toFixed(2) }} m · rear
        {{ status.rear_clearance_m.toFixed(2) }} m.
      </p>
      <p v-if="skippedLevels.length" role="status" class="text-sm">
        {{ skippedLevels.join(", ") }}%: below measurable driving speed;
        excluded from the curve.
      </p>
      <p class="text-sm">
        At most four attempts per direction and level in one sequence. Accepted
        measurements remain available while the robot application is running.
      </p>
      <ul
        v-if="status?.blockers.length"
        class="list-inside list-disc text-amber-700 dark:text-amber-300"
      >
        <li v-for="blocker in status.blockers" :key="blocker">{{ blocker }}</li>
      </ul>
      <button
        v-if="status?.blockers.length"
        type="button"
        class="guide-secondary"
        @click="$emit('open-section', 'localization_sensors')"
      >
        Open sensor connections
      </button>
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
import { useRobotStore } from "@/features/settings/stores";
import type { Data } from "@/features/settings/stores/robot";
import {
  CalibrationLease,
  calibrationError,
  calibrationPath,
  type CalibrationStatus,
  type Trial,
} from "./session";
import { speedPlan, speedStepLabel } from "./speedPlan";
import { stoppingPlan } from "./stoppingPlan";
import { guideProgress } from "./progress";
import { reviewLines, trialSummary } from "./guides";
const props = defineProps<{
  kind: "speed" | "stopping";
  suspended?: boolean;
}>();
defineEmits<{ "open-section": [section: string] }>();
const store = useRobotStore();
const saved = ref(guideProgress(store.data, props.kind).state === "complete");
const savedPowers = computed(() =>
  [
    ...new Set(
      [
        ...store.data.motion_control.forward_speed_curve,
        ...store.data.motion_control.reverse_speed_curve,
      ].map((p) => p.power_percent),
    ),
  ]
    .sort((a, b) => a - b)
    .map((p) => `${p}%`)
    .join(", "),
);
const skippedLevels = ref<number[]>([]);
const status = ref<CalibrationStatus | null>(null);
const levels = ref([20, 30, 40, 50]);
const stopCm = ref(
  Math.ceil(Math.max(0.6, store.data.lidar_safety.stop_distance_m ?? 0) * 100),
);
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
const canStart = computed(
  () =>
    status.value &&
    !status.value.active &&
    !status.value.blockers.length &&
    stoppingReady.value &&
    (props.kind !== "speed" ||
      (levels.value.filter((v) => v <= limit.value).length >= 2 &&
        plannedLevels.value.length >= 2)) &&
    Number.isFinite(stopCm.value) &&
    stopCm.value >= 20 &&
    stopCm.value <= 500,
);
let lease: CalibrationLease | null = null;
let id: string | null = null;
let mounted = true;
let generation = 0;
let lastDirection: Trial["direction"] = "reverse";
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
    message.value = `${speedStepLabel(step)} — starting automatically. Attempt ${attempts.get(key)} of 4.`;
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
    message.value = `${lastDirection === "forward" ? "Forward" : "Reverse"} — ${result.driving ? "measuring speed" : "waiting for the robot to settle"} (${result.elapsed_s.toFixed(1)} s)`;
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
    if (activeLevels.value.length < 2) {
      running.value = false;
      error.value = `${trial.power_percent}% is below measurable driving speed. Select at least two higher powers to measure.`;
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
      trial_ids: plan.value.selectedIds,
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
      trial_ids: plan.value.selectedIds,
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
