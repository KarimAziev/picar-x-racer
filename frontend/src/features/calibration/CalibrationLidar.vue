<template>
  <section
    class="space-y-3 rounded-lg border border-slate-500/60 p-3"
    aria-label="Calibration LiDAR view"
  >
    <LidarScanPreview
      :calibration="{
        stopDistance: stopCm / 100,
        wallDistance: status?.lidar?.wall_distance_m ?? null,
        wallAngle: status?.lidar?.wall_angle_deg ?? null,
      }"
    />
    <p class="font-semibold">Front wall used for speed measurement</p>
    <p role="status">
      {{ status?.lidar?.message ?? "Waiting for wall detection…" }}
    </p>
    <p v-if="status?.lidar" class="text-sm">
      {{ status.lidar.forward_points }} returns in the blue area.
      <template v-if="status.lidar.wall_distance_m !== null"
        >Wall: {{ status.lidar.wall_distance_m.toFixed(2) }} m from rear
        axle.</template
      >
    </p>
    <p v-if="status?.lidar?.wall_angle_deg != null" class="text-sm">
      Angle to wall: {{ Math.abs(status.lidar.wall_angle_deg).toFixed(1) }}°.
      Keep below 8° throughout the run. Small changes in heading are included
      in the distance measurement. If the robot keeps turning, reposition it
      and check the steering centre before retrying.
    </p>
    <div class="grid gap-2 sm:grid-cols-2">
      <p
        v-for="side in sides"
        :key="side.label"
        :class="
          side.distance !== null && side.distance <= stopCm / 100
            ? 'text-amber-700 dark:text-amber-300'
            : ''
        "
      >
        <strong>{{ side.label }}:</strong>
        {{
          side.distance === null
            ? "not enough live returns"
            : `${(side.distance * 100).toFixed(0)} cm from rear axle`
        }}.
        <template v-if="side.distance !== null">
          {{
            side.distance <= stopCm / 100
              ? `Inside the ${stopCm} cm stop boundary; no room to drive ${side.direction}.`
              : `${Math.round(side.distance * 100 - stopCm)} cm before the stop boundary.`
          }}
        </template>
      </p>
    </div>
    <p class="text-sm">
      Red sectors mark the stop boundary in each driving direction. The robot
      starts toward the clearer side. Move to a longer clear space if runs stop
      before enough speed readings are collected.
    </p>
  </section>
</template>
<script setup lang="ts">
import { computed } from "vue";
import LidarScanPreview from "@/features/settings/components/robot/LidarScanPreview.vue";
import type { CalibrationStatus } from "./session";
const props = defineProps<{
  status: CalibrationStatus | null;
  stopCm: number;
}>();
const sides = computed(() => [
  {
    label: "Front",
    direction: "forward",
    distance: props.status?.front_clearance_m ?? null,
  },
  {
    label: "Rear",
    direction: "backward",
    distance: props.status?.rear_clearance_m ?? null,
  },
]);
</script>
