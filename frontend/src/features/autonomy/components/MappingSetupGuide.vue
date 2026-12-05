<template>
  <section
    class="rounded-lg border border-blue-300 bg-blue-50 p-4 text-left text-[14px] leading-relaxed text-blue-950 dark:border-blue-800 dark:bg-blue-950 dark:text-blue-100"
    aria-label="Mapping setup"
  >
    <h2 class="font-semibold">
      {{
        enabled
          ? "Mapping is enabled"
          : data.motion_control.enabled
            ? "Set up mapping"
            : "Direct manual drive"
      }}
    </h2>
    <p v-if="saved" class="mt-2" role="status">
      {{
        saved === "mapping"
          ? "Mapping settings applied."
          : "Direct manual drive is ready."
      }}
      The robot is stopped.
    </p>
    <template v-if="!enabled">
      <p class="mt-2">
        Use your measured speeds, wheel dimensions and connected sensors to
        build a map.
      </p>
      <ul v-if="requirements.length" class="mt-3 space-y-2">
        <li v-for="item in requirements" :key="item.title">
          <button
            type="button"
            class="underline underline-offset-2"
            @click="$emit('open-section', item.section)"
          >
            {{ item.title }}
          </button>
        </li>
      </ul>
      <template v-else>
        <p class="mt-2">
          Your measurements are ready. Enable mapping to save the sensor, motion
          control and wheel tracking settings together.
        </p>
        <p v-if="mappingSettings(data).lidar_safety?.enabled" class="mt-2">
          Automatic LiDAR stops will be enabled too.
        </p>
        <button
          type="button"
          class="mt-3 min-h-[44px] rounded bg-blue-700 px-4 py-2 font-semibold text-white disabled:opacity-50"
          :disabled="store.loading"
          @click="enable"
        >
          {{ store.loading ? "Saving…" : "Enable mapping" }}
        </button>
        <p class="mt-2 text-[12px]">
          The robot stays still while settings are applied.
        </p>
      </template>
    </template>
    <p v-else class="mt-2">
      Start a mapping session in the Autonomy workspace.
    </p>
    <p class="mt-3">
      Driving speed calibration sets the available speed range. To drive at
      40% or 50% motor power, include those levels in Robot settings → Driving
      speed, save the measurements, then measure Stopping distance at the new
      maximum speed.
    </p>
    <div
      v-if="hasManagedFeatures"
      class="mt-4 border-t border-blue-300 pt-4 dark:border-blue-800"
    >
      <h3 class="font-semibold">Just drive</h3>
      <p class="mt-2">
        Control motor power directly, including above the calibrated range.
        Switching turns off mapping and automatic LiDAR stops. Your measurements
        are kept.
      </p>
      <button
        type="button"
        class="mt-3 min-h-[44px] rounded border border-blue-600 px-4 py-2 font-semibold disabled:opacity-50"
        :disabled="store.loading"
        @click="enableDirectDrive"
      >
        Use direct manual drive
      </button>
      <p class="mt-2 text-[12px]">
        The current map is saved automatically before switching.
      </p>
    </div>
    <p v-if="error" class="mt-3" role="alert">{{ error }}</p>
    <details class="mt-4">
      <summary class="cursor-pointer font-semibold">
        Individual settings
      </summary>
      <ol class="mt-3 space-y-3">
        <li
          v-for="(step, index) in steps"
          :key="step.section"
          class="flex gap-3"
        >
          <span class="mt-1 font-semibold" aria-hidden="true"
            >{{ index + 1 }}.</span
          >
          <div class="min-w-0 flex-1">
            <button
              type="button"
              class="text-left font-semibold underline underline-offset-2 hover:no-underline focus-visible:outline focus-visible:outline-2"
              @click="$emit('open-section', step.section)"
            >
              {{ step.title }}
            </button>
            <span class="ml-2 text-[12px]">{{
              step.enabled ? "Switched on" : "Switched off"
            }}</span>
            <p class="mt-1 text-[12px] leading-relaxed">
              {{ step.description }}
            </p>
          </div>
        </li>
      </ol>
      <details class="mt-3 text-[12px]">
        <summary class="cursor-pointer font-semibold">
          Using a virtual robot?
        </summary>
        <p class="mt-2 leading-relaxed">
          Configure Motion control and Ackermann odometry with the virtual
          robot's speeds and wheel dimensions. Enable Coherent simulation in the
          same save using the bottom Save button; it supplies wheel readings
          without physical encoders. Enable LiDAR and Local occupancy mapping
          too.
        </p>
        <button
          type="button"
          class="mt-2 underline"
          @click="$emit('open-section', 'coherent_simulation')"
        >
          Open Coherent simulation
        </button>
      </details>
    </details>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { useRobotStore } from "@/features/settings/stores";
import {
  mappingRequirements,
  mappingSettings,
} from "@/features/autonomy/mappingSetup";
import type { Data } from "@/features/settings/stores/robot";

const props = defineProps<{ data: Data }>();
defineEmits<{ "open-section": [section: string] }>();

const store = useRobotStore();
const error = ref("");
const saved = ref<"mapping" | "direct" | null>(null);
const requirements = computed(() => mappingRequirements(props.data));
const hasManagedFeatures = computed(
  () =>
    (
      [
        "motion_control",
        "ackermann_odometry",
        "local_mapping",
        "lidar_safety",
        "coherent_simulation",
        "pose_estimation",
      ] as const
    ).some((section) => props.data[section].enabled) ||
    props.data.pose_estimation.simulation_scan_matching.enabled ||
    props.data.pose_estimation.occupancy_map_scan_matching.enabled,
);
const enabled = computed(
  () =>
    props.data.motion_control.enabled &&
    props.data.ackermann_odometry.enabled &&
    props.data.local_mapping.enabled &&
    props.data.localization_sensors.lidar.enabled &&
    (props.data.localization_sensors.encoder.enabled ||
      props.data.coherent_simulation.enabled),
);
async function enable() {
  error.value = "";
  saved.value = null;
  const result = await store.enableMapping(props.data);
  if (result.ok) saved.value = "mapping";
  else error.value = result.error;
}
async function enableDirectDrive() {
  error.value = "";
  saved.value = null;
  const result = await store.enableDirectManualDrive(props.data);
  if (result.ok) saved.value = "direct";
  else error.value = result.error;
}

const steps = computed(() => [
  {
    section: "motion_control",
    title: "Motion control",
    enabled: props.data.motion_control.enabled,
    description:
      "Complete the Driving speed guide to calculate forward and reverse speeds, then enable Motion control. This also supplies the steering angle needed to calculate turns.",
  },
  {
    section: "localization_sensors",
    title: "Localization sensors → LiDAR sensor and Drive encoders",
    enabled:
      props.data.localization_sensors.lidar.enabled &&
      (props.data.localization_sensors.encoder.enabled ||
        props.data.coherent_simulation.enabled),
    description:
      "Under LiDAR sensor, choose your sensor and enter its minimum and maximum range in metres, then enable it. Under Drive encoders, add the sensors that measure rear-wheel rotation and enable them. An IMU is optional for basic mapping.",
  },
  {
    section: "ackermann_odometry",
    title: "Ackermann odometry",
    enabled: props.data.ackermann_odometry.enabled,
    description:
      "This means tracking movement from wheel turns and steering. Complete Body measurements and Wheel travel in Guided motion calibration, then enable it. The guides calculate the wheel scale from measured travel.",
  },
  {
    section: "local_mapping",
    title: "Local occupancy mapping",
    enabled: props.data.local_mapping.enabled,
    description:
      "Enable the top-down obstacle map. The defaults cover 10 × 10 metres with 5 cm squares. You can keep these defaults to start.",
  },
]);
</script>
