<template>
  <section
    class="driving-instrument"
    :style="{ width: `${size}px` }"
    aria-label="Speedometer and LiDAR"
  >
    <SpeedometerGauge
      :size="size"
      :segments="segments"
      :value="speed"
      :min-value="0"
      :max-value="maxValue"
      :disabled-threshold="maxSpeed"
    >
      <template v-if="lidarEnabled" #center>
        <LidarScanCanvas
          :scan="lidar"
          :transform="robotStore.data.localization_sensors.lidar.transform"
          :body="robotStore.data.navigation"
          :safety="robotStore.data.lidar_safety"
          :range="radarRange"
          compact
        />
        <span class="radar-heading">FRONT ↑</span>
        <span v-if="!lidar" class="radar-waiting">Waiting for<br />LiDAR…</span>
      </template>
      <template #extra>
        <div class="instrument-readings">
          <div class="instrument-row" aria-label="Measured speed">
            <span>{{
              encoderSpeedKmh !== null
                ? "Encoder:"
                : distanceStore.speed != null
                  ? "Ultrasonic:"
                  : "Measured speed:"
            }}</span>
            <strong>{{
              measuredSpeed === null
                ? "—"
                : `${roundToTwoDecimalPlaces(measuredSpeed)} km/h`
            }}</strong>
          </div>
          <div v-if="encoderCalibrationRequired" class="calibration-note">
            Encoder: Calibration required
          </div>
          <template v-if="lidarEnabled">
            <div
              class="instrument-row"
              title="Nearest LiDAR return in any direction, measured from the sensor"
            >
              <span>Nearest LiDAR:</span
              ><strong>{{
                nearestLidarDistance === null
                  ? "—"
                  : `${nearestLidarDistance.toFixed(2)} m`
              }}</strong>
            </div>
            <div class="radar-controls">
              <label
                >Radius
                <select
                  v-model.number="radarRange"
                  aria-label="Driving radar radius"
                >
                  <option
                    v-for="radius in [1, 2, 5, 10]"
                    :key="radius"
                    :value="radius"
                  >
                    {{ radius }} m
                  </option>
                </select></label
              >
              <span>{{ safetyLegend }}</span>
            </div>
          </template>
        </div>
      </template>
    </SpeedometerGauge>
  </section>
</template>
<script setup lang="ts">
import { computed, ref } from "vue";
import { useControllerStore, ACCELERATION } from "@/features/controller/store";
import SpeedometerGauge from "./SpeedometerGauge.vue";
import LidarScanCanvas from "@/features/autonomy/components/LidarScanCanvas.vue";
import { useWindowSize } from "@/composables/useWindowSize";
import { constrain } from "@/util/constrain";
import { useRobotStore, useDistanceStore } from "@/features/settings/stores";
import { useEncoderTelemetry } from "@/features/controller/composables/useEncoderTelemetry";
import { roundToTwoDecimalPlaces } from "@/util/number";
const {
  encoderSpeedKmh,
  encoderCalibrationRequired,
  lidar,
  nearestLidarDistance,
} = useEncoderTelemetry();
const store = useControllerStore();
const robotStore = useRobotStore();
const distanceStore = useDistanceStore();
const { width } = useWindowSize();
const size = computed(() => constrain(255, 300, width.value / 7));
const radarRange = ref(2);
const lidarEnabled = computed(
  () => robotStore.data.localization_sensors.lidar.enabled,
);
const speed = computed(() =>
  store.model?.connected ? store.direction * store.speed : null,
);
const measuredSpeed = computed(
  () => encoderSpeedKmh.value ?? distanceStore.speed ?? null,
);
const maxValue = computed(() => robotStore.maxSpeed);
const segments = computed(() =>
  constrain(10, 15, maxValue.value / ACCELERATION),
);
const maxSpeed = computed(() =>
  store.model?.connected && store.allowedSpeedLevels.length
    ? store.maxSpeed
    : undefined,
);
const safetyLegend = computed(() => {
  const config = robotStore.data.lidar_safety;
  if (!config.enabled) return "LiDAR stops disabled";
  if (config.stop_distance_m === null || config.slow_distance_m === null)
    return "Stop zones uncalibrated";
  return "Red: stop · amber: slow";
});
</script>
<style scoped>
.driving-instrument {
  max-width: 100%;
  flex: 0 0 auto;
  padding: 6px;
  border: 1px solid rgb(100 116 139 / 35%);
  border-radius: 16px;
  background: rgb(2 6 23 / 78%);
}
.instrument-readings {
  padding: 0 8px 4px;
}
.instrument-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-width: 0;
  height: 26px;
  white-space: nowrap;
}
.instrument-row strong {
  min-width: 8ch;
  text-align: right;
}
.calibration-note {
  color: #fbbf24;
  font-size: 12px;
  line-height: 20px;
}
.radar-heading {
  position: absolute;
  top: 4%;
  left: 0;
  right: 0;
  text-align: center;
  font-size: 10px;
  color: #cbd5e1;
}
.radar-waiting {
  position: absolute;
  inset: 0;
  display: flex;
  justify-content: center;
  align-items: center;
  text-align: center;
  background: rgb(2 6 23 / 70%);
  color: #cbd5e1;
}
.radar-controls {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
  min-height: 44px;
}
.radar-controls label {
  display: flex;
  align-items: center;
  gap: 4px;
}
.radar-controls select {
  min-height: 44px;
  background: #0f172a;
  border: 1px solid #475569;
  border-radius: 6px;
  padding: 0 4px;
  color: #e2e8f0;
}
.radar-controls > span {
  font-size: 10px;
  max-width: 10ch;
}
</style>
