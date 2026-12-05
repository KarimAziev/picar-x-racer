<template>
  <section
    class="min-w-0 text-[13px] tabular-nums"
    aria-label="Driving speed and power"
  >
    <div
      class="grid grid-cols-3 items-center gap-x-3 gap-y-1 sm:grid-cols-[minmax(240px,1.4fr)_1fr_1fr_1fr]"
    >
      <MaxSpeed class="col-span-3 sm:col-span-1" />
      <div class="speed-reading" title="Motor power reported by the robot">
        <span class="text-surface-500 dark:text-surface-400"
          >Applied power</span
        >
        <strong
          >{{ connected ? `${controller.speed.toFixed(0)}%` : "—" }}
          <span class="font-normal">{{ direction }}</span></strong
        >
      </div>
      <div
        class="speed-reading"
        title="Speed estimated from applied motor power and the saved calibration"
      >
        <span class="text-surface-500 dark:text-surface-400">Estimated</span>
        <strong>{{ estimated }}</strong>
      </div>
      <div
        class="speed-reading"
        title="Speed measured by the drive encoders; negative means reverse"
      >
        <span class="text-surface-500 dark:text-surface-400">Measured</span>
        <strong>{{ measured }}</strong>
      </div>
    </div>
    <div class="flex h-[44px] min-w-0 items-center justify-between gap-2">
      <p class="truncate" :title="powerHint">{{ powerHint }}</p>
      <button
        v-if="controller.motionControlEnabled"
        type="button"
        class="h-[44px] shrink-0 underline underline-offset-2"
        @click="openCalibration"
      >
        Speed calibration
      </button>
    </div>
    <div
      class="h-[60px] overflow-hidden leading-[20px]"
      :class="
        safety?.reason
          ? 'text-amber-700 dark:text-amber-300'
          : 'text-surface-600 dark:text-surface-300'
      "
      :title="`${safetySummary} ${safetyReason}`"
    >
      <div
        v-if="safety"
        class="grid grid-cols-2 gap-x-3"
        aria-label="LiDAR speed limits"
      >
        <div class="whitespace-nowrap">
          <p>Forward ≤ {{ safety.max_forward_speed_mps.toFixed(3) }} m/s</p>
          <p>
            {{
              safety.nearest_obstacle_m === null
                ? "No front obstacle"
                : `Obstacle ${safety.nearest_obstacle_m.toFixed(2)} m`
            }}
          </p>
        </div>
        <div class="whitespace-nowrap">
          <p>Reverse ≤ {{ safety.max_reverse_speed_mps.toFixed(3) }} m/s</p>
          <p>
            {{
              safety.nearest_rear_obstacle_m === null
                ? "No rear obstacle"
                : `Obstacle ${safety.nearest_rear_obstacle_m.toFixed(2)} m`
            }}
          </p>
        </div>
      </div>
      <p v-else class="truncate">{{ safetySummary }}</p>
      <p class="truncate">{{ safetyReason }}</p>
    </div>
  </section>
</template>
<script setup lang="ts">
import { computed } from "vue";
import MaxSpeed from "./MaxSpeed.vue";
import { useControllerStore } from "@/features/controller/store";
import { useEncoderTelemetry } from "@/features/controller/composables/useEncoderTelemetry";
import {
  usePopupStore,
  useRobotStore,
  useSettingsStore,
} from "@/features/settings/stores";
import { SettingsTab } from "@/features/settings/enums";
const controller = useControllerStore();
const robot = useRobotStore();
const settings = useSettingsStore();
const popup = usePopupStore();
const { encoderSpeedKmh, encoderCalibrationRequired, safety } =
  useEncoderTelemetry();
const connected = computed(() => Boolean(controller.model?.connected));
const direction = computed(() =>
  !connected.value
    ? ""
    : controller.direction > 0
      ? "forward"
      : controller.direction < 0
        ? "reverse"
        : "stopped",
);
const estimated = computed(() =>
  connected.value && controller.estimatedSpeedMps !== null
    ? `${controller.estimatedSpeedMps.toFixed(3)} m/s`
    : "Unavailable",
);
const measured = computed(() =>
  encoderCalibrationRequired.value
    ? "Not calibrated"
    : encoderSpeedKmh.value === null
      ? "No reading"
      : `${(encoderSpeedKmh.value / 3.6).toFixed(3)} m/s`,
);
const powerHint = computed(() => {
  if (!connected.value) return "Connect to the robot to adjust power.";
  const levels = controller.speedLevels;
  if (!levels.length) return "Waiting for available power levels…";
  const keys = [
    settings.data.keybindings?.decreaseMaxSpeed?.join(" / "),
    settings.data.keybindings?.increaseMaxSpeed?.join(" / "),
  ]
    .filter(Boolean)
    .join(" · ");
  return `Available power: ${levels[0]}–${levels.at(-1)}%${keys ? ` · Shortcuts: ${keys}` : ""}`;
});
const safetySummary = computed(() => {
  if (!robot.data.lidar_safety.enabled)
    return "Automatic LiDAR stops are disabled.";
  if (!safety.value) return "Waiting for fresh LiDAR speed limits…";
  return `LiDAR limits: forward ≤ ${safety.value.max_forward_speed_mps.toFixed(3)} m/s · reverse ≤ ${safety.value.max_reverse_speed_mps.toFixed(3)} m/s`;
});
const safetyReason = computed(() => {
  if (!robot.data.lidar_safety.enabled || !safety.value) return "";
  if (safety.value.reason) return safety.value.reason;
  return "Driving path clear.";
});
function openCalibration() {
  controller.stop();
  popup.robotSection = "guided-calibration";
  popup.tab = SettingsTab.ROBOT;
  popup.isOpen = true;
}
</script>
<style scoped>
.speed-reading {
  display: flex;
  height: 44px;
  min-width: 0;
  flex-direction: column;
  justify-content: center;
  white-space: nowrap;
}
.speed-reading strong {
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
