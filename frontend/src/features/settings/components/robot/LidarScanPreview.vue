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
    <canvas
      ref="canvas"
      v-show="scan"
      class="aspect-square w-full max-w-[420px] self-center rounded-lg border border-surface-200 bg-surface-950 dark:border-surface-700"
      :aria-label="
        calibration
          ? 'Live LiDAR scan: front wall area and calibration stop boundaries'
          : 'Polar LiDAR scan preview with front and rear safety zones'
      "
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
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import { useEncoderTelemetry } from "@/features/controller/composables/useEncoderTelemetry";
import { projectLaserScan } from "@/features/autonomy/lidarPreview";
import { useRobotStore } from "@/features/settings/stores";

const props = defineProps<{
  calibration?: {
    stopDistance: number;
    wallDistance: number | null;
    wallAngle: number | null;
  };
}>();
const viewRadius = ref(5);
const canvas = ref<HTMLCanvasElement | null>(null);
const { lidar: scan } = useEncoderTelemetry();
const robotStore = useRobotStore();
let resizeObserver: ResizeObserver | null = null;
let animationFrame: number | null = null;

const transform = computed(
  () => robotStore.data.localization_sensors.lidar.transform,
);
const safety = computed(() =>
  props.calibration
    ? {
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

const scheduleDraw = () => {
  if (animationFrame !== null) cancelAnimationFrame(animationFrame);
  animationFrame = requestAnimationFrame(draw);
};

const drawSafetySector = (
  context: CanvasRenderingContext2D,
  center: number,
  scale: number,
) => {
  if (!safety.value.enabled) return;
  const halfAngle = (safety.value.front_half_angle_deg * Math.PI) / 180;
  const stopDistance = safety.value.stop_distance_m;
  const slowDistance = safety.value.slow_distance_m;
  if (stopDistance === null || slowDistance === null) return;

  const drawSector = (
    distance: number,
    color: string,
    canvasCenterAngle: number,
  ) => {
    const startAngle = canvasCenterAngle - halfAngle;
    context.beginPath();
    context.moveTo(center, center);
    context.lineTo(
      center + Math.cos(startAngle) * distance * scale,
      center + Math.sin(startAngle) * distance * scale,
    );
    context.arc(
      center,
      center,
      distance * scale,
      startAngle,
      canvasCenterAngle + halfAngle,
    );
    context.closePath();
    context.fillStyle = color;
    context.fill();
  };

  for (const centerAngle of [-Math.PI / 2, Math.PI / 2]) {
    drawSector(slowDistance, "rgba(251, 191, 36, 0.16)", centerAngle);
    drawSector(stopDistance, "rgba(239, 68, 68, 0.28)", centerAngle);
  }
};

const draw = () => {
  animationFrame = null;
  const element = canvas.value;
  if (!element || !scan.value) return;
  const bounds = element.getBoundingClientRect();
  const size = Math.max(
    1,
    Math.floor(Math.min(bounds.width, bounds.height || bounds.width)),
  );
  const pixelRatio = window.devicePixelRatio || 1;
  const targetSize = Math.floor(size * pixelRatio);
  if (element.width !== targetSize || element.height !== targetSize) {
    element.width = targetSize;
    element.height = targetSize;
  }
  const context = element.getContext("2d");
  if (!context) return;
  context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
  context.clearRect(0, 0, size, size);
  const center = size / 2;
  const scale = (size * 0.46) / displayRange.value;

  context.strokeStyle = "rgba(148, 163, 184, 0.25)";
  context.lineWidth = 1;
  for (const ratio of [0.25, 0.5, 0.75, 1]) {
    context.beginPath();
    context.arc(
      center,
      center,
      displayRange.value * ratio * scale,
      0,
      Math.PI * 2,
    );
    context.stroke();
    context.font = "12px sans-serif";
    context.fillStyle = "rgb(148, 163, 184)";
    context.fillText(
      `${(displayRange.value * ratio).toFixed(1)} m`,
      center + 5,
      center + displayRange.value * ratio * scale - 4,
    );
  }
  context.beginPath();
  context.moveTo(center, size * 0.04);
  context.lineTo(center, size * 0.96);
  context.moveTo(size * 0.04, center);
  context.lineTo(size * 0.96, center);
  context.stroke();

  drawSafetySector(context, center, scale);

  if (props.calibration) {
    const sensorX = center - transform.value.y_m * scale;
    const sensorY = center - transform.value.x_m * scale;
    context.beginPath();
    context.moveTo(sensorX, sensorY);
    context.arc(
      sensorX,
      sensorY,
      displayRange.value * scale,
      -Math.PI / 2 - Math.PI / 10,
      -Math.PI / 2 + Math.PI / 10,
    );
    context.closePath();
    context.fillStyle = "rgba(59, 130, 246, 0.18)";
    context.fill();
    const { wallDistance, wallAngle } = props.calibration;
    if (wallDistance !== null && wallAngle !== null) {
      const halfWidth = Math.min(
        displayRange.value,
        wallDistance * Math.tan(Math.PI / 10),
      );
      const slope = Math.tan((wallAngle * Math.PI) / 180);
      context.strokeStyle = "rgb(52, 211, 153)";
      context.lineWidth = 3;
      context.beginPath();
      context.moveTo(
        center - halfWidth * scale,
        center - (wallDistance + slope * halfWidth) * scale,
      );
      context.lineTo(
        center + halfWidth * scale,
        center - (wallDistance - slope * halfWidth) * scale,
      );
      context.stroke();
    }
  }

  context.fillStyle = "rgb(34, 211, 238)";
  for (const point of points.value) {
    if (point.distance_m > displayRange.value) continue;
    const x = center - point.y_m * scale;
    const y = center - point.x_m * scale;
    const wallAngle = Math.atan2(
      point.y_m - transform.value.y_m,
      point.x_m - transform.value.x_m,
    );
    context.fillStyle =
      props.calibration && Math.abs(wallAngle) <= Math.PI / 10
        ? "rgb(147, 197, 253)"
        : "rgb(34, 211, 238)";
    if (
      props.calibration &&
      point.distance_m <= props.calibration.stopDistance &&
      Math.abs(Math.atan2(point.y_m, Math.abs(point.x_m))) <
        (40 * Math.PI) / 180
    ) {
      context.fillStyle = "rgb(248, 113, 113)";
    }
    context.beginPath();
    context.arc(x, y, 1.7, 0, Math.PI * 2);
    context.fill();
  }

  context.fillStyle = "rgb(226, 232, 240)";
  const body = robotStore.data.navigation;
  if (
    body.body_width_m &&
    body.body_length_m &&
    body.rear_overhang_m !== null
  ) {
    context.fillRect(
      center - (body.body_width_m * scale) / 2,
      center - (body.body_length_m - body.rear_overhang_m) * scale,
      body.body_width_m * scale,
      body.body_length_m * scale,
    );
  } else context.fillRect(center - 4, center - 7, 8, 14);
  context.beginPath();
  context.moveTo(center, center - 12);
  context.lineTo(center - 5, center - 5);
  context.lineTo(center + 5, center - 5);
  context.closePath();
  context.fill();
  context.beginPath();
  context.arc(center, center, 3, 0, Math.PI * 2);
  context.fillStyle = "rgb(15, 23, 42)";
  context.fill();
};

watch(
  [scan, transform, safety, displayRange, () => props.calibration],
  () => void nextTick(scheduleDraw),
  { deep: true },
);

onMounted(() => {
  if (canvas.value) {
    resizeObserver = new ResizeObserver(scheduleDraw);
    resizeObserver.observe(canvas.value);
  }
  scheduleDraw();
});

onUnmounted(() => {
  resizeObserver?.disconnect();
  if (animationFrame !== null) cancelAnimationFrame(animationFrame);
});
</script>
