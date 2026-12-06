<template>
  <div class="flex flex-col gap-2">
    <div class="flex items-center justify-between gap-2 text-xs">
      <span class="font-semibold">{{
        calibration ? "LiDAR around the robot" : "LiDAR from rear axle"
      }}</span>
      <span class="text-surface-500 dark:text-surface-400">
        {{ validPointCount }} points · {{ displayRange.toFixed(1) }} m radius
      </span>
    </div>
    <label v-if="calibration" class="flex items-center gap-2 text-[14px]">
      View radius
      <select
        v-model.number="viewRadius"
        class="min-h-11 rounded border border-slate-500 bg-transparent px-2"
      >
        <option v-for="radius in [1, 2, 5, 10]" :key="radius" :value="radius">
          {{ radius }} m
        </option>
      </select>
    </label>
    <p v-if="!scan" role="status" class="text-sm">
      Waiting for live LiDAR readings…
    </p>
    <LidarScanCanvas
      v-show="scan"
      :scan="scan"
      :transform="transform"
      :body="robotStore.data.navigation"
      :safety="safety"
      :range="displayRange"
      :calibration="calibration"
      class="max-w-[420px] self-center rounded-lg border border-surface-200 bg-surface-950 dark:border-surface-700"
    />
    <div
      class="flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-slate-600 dark:text-slate-300"
    >
      <span
        ><i
          class="mr-1 inline-block h-2 w-2 rounded-full bg-cyan-400"
        />return</span
      >
      <span
        ><i class="mr-1 inline-block h-2 w-2 rounded-full bg-red-500" />stop
        zone</span
      >
      <span v-if="!calibration"
        ><i class="mr-1 inline-block h-2 w-2 rounded-full bg-amber-400" />slow
        zone</span
      >
      <span v-if="calibration" class="text-blue-500"
        >blue: front wall area (±18°)</span
      >
      <span v-if="calibration" class="text-emerald-500"
        >green line: detected wall</span
      >
      <span>forward ↑ · reverse ↓ · centre: rear axle</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import LidarScanCanvas, {
  type LidarCalibrationOverlay,
} from "@/features/autonomy/components/LidarScanCanvas.vue";
import { useEncoderTelemetry } from "@/features/controller/composables/useEncoderTelemetry";
import { projectLaserScan } from "@/features/autonomy/lidarPreview";
import { useRobotStore } from "@/features/settings/stores";

const props = defineProps<{
  calibration?: LidarCalibrationOverlay;
}>();
const viewRadius = ref(5);
const { lidar: scan } = useEncoderTelemetry();
const robotStore = useRobotStore();

const transform = computed(
  () => robotStore.data.localization_sensors.lidar.transform,
);
const safety = computed(() =>
  props.calibration
    ? {
        ...robotStore.data.lidar_safety,
        enabled: true,
        front_half_angle_deg: 40,
        stop_distance_m: Number.isFinite(props.calibration.stopDistance)
          ? Math.max(0, props.calibration.stopDistance)
          : 0,
        slow_distance_m: Number.isFinite(props.calibration.stopDistance)
          ? Math.max(0, props.calibration.stopDistance)
          : 0,
      }
    : robotStore.data.lidar_safety,
);
const points = computed(() =>
  scan.value ? projectLaserScan(scan.value, transform.value) : [],
);
const validPointCount = computed(() => points.value.length);
const displayRange = computed(() => {
  if (props.calibration) return viewRadius.value;
  const scanRange = scan.value?.range_max_m ?? 5;
  const safetyRange = safety.value.slow_distance_m ?? 0;
  return Math.max(0.5, Math.min(scanRange, Math.max(5, safetyRange * 1.25)));
});
</script>
