<template>
  <canvas
    ref="canvas"
    class="lidar-scan"
    :class="{ compact }"
    role="img"
    :aria-label="
      calibration
        ? 'Live LiDAR scan: front wall area and calibration stop boundaries'
        : 'Live LiDAR scan, forward up, with front and rear safety zones'
    "
  />
</template>
<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import { projectLaserScan } from "@/features/autonomy/lidarPreview";
import type { LaserScanTelemetry } from "@/features/autonomy/store";
import type {
  Data,
  StaticTransformConfig,
} from "@/features/settings/stores/robot";

export interface LidarCalibrationOverlay {
  stopDistance: number;
  wallDistance: number | null;
  wallAngle: number | null;
}
const props = defineProps<{
  scan: LaserScanTelemetry | null;
  transform: StaticTransformConfig;
  body: Pick<
    Data["navigation"],
    "body_length_m" | "body_width_m" | "rear_overhang_m"
  >;
  safety: Data["lidar_safety"];
  range: number;
  compact?: boolean;
  calibration?: LidarCalibrationOverlay;
}>();
const canvas = ref<HTMLCanvasElement | null>(null);
const scan = computed(() => props.scan);
const transform = computed(() => props.transform);
const safety = computed(() => props.safety);
const displayRange = computed(() =>
  Number.isFinite(props.range) && props.range > 0 ? props.range : 5,
);
const points = computed(() =>
  scan.value ? projectLaserScan(scan.value, transform.value) : [],
);
let resizeObserver: ResizeObserver | null = null;
let animationFrame: number | null = null;
const scheduleDraw = () => {
  if (animationFrame === null) animationFrame = requestAnimationFrame(draw);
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
  if (!element) return;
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
  if (!scan.value) return;
  const center = size / 2;
  const scale = (size * 0.46) / displayRange.value;

  context.strokeStyle = "rgba(148, 163, 184, 0.25)";
  context.lineWidth = 1;
  for (const ratio of props.compact ? [0.5, 1] : [0.25, 0.5, 0.75, 1]) {
    context.beginPath();
    context.arc(
      center,
      center,
      displayRange.value * ratio * scale,
      0,
      Math.PI * 2,
    );
    context.stroke();
    context.font = props.compact ? "10px sans-serif" : "12px sans-serif";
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
      safety.value.enabled &&
      safety.value.stop_distance_m !== null &&
      point.distance_m <= safety.value.stop_distance_m &&
      Math.abs(Math.atan2(point.y_m, Math.abs(point.x_m))) <
        (safety.value.front_half_angle_deg * Math.PI) / 180
    ) {
      context.fillStyle = "rgb(248, 113, 113)";
    }
    context.beginPath();
    context.arc(x, y, 1.7, 0, Math.PI * 2);
    context.fill();
  }

  if (props.calibration) {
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

  context.fillStyle = "rgb(226, 232, 240)";
  const body = props.body;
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
  [
    scan,
    transform,
    safety,
    displayRange,
    () => props.calibration,
    () => props.body,
    () => props.compact,
  ],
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
<style scoped>
.lidar-scan {
  display: block;
  width: 100%;
  aspect-ratio: 1;
}
.compact {
  border-radius: 50%;
}
</style>
