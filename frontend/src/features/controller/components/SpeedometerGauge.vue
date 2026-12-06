<template>
  <div
    class="speedometer"
    :class="class"
    :style="{ width: `${size || 300}px` }"
    aria-label="Applied motor power gauge"
  >
    <div class="dial">
      <svg viewBox="0 0 300 300" aria-hidden="true">
        <path :d="arcPath" class="arc-track" />
        <path
          :d="arcPath"
          class="arc-allowed"
          pathLength="100"
          :stroke-dasharray="`${allowedPercent} 100`"
        />
        <path
          v-if="value !== null"
          :d="arcPath"
          class="arc-value"
          pathLength="100"
          :stroke-dasharray="`${valuePercent} 100`"
        />
        <g
          v-for="label in outerLabels"
          :key="label.value"
          :class="{ disabled: label.disabled }"
        >
          <line
            :x1="label.tickStart.x"
            :y1="label.tickStart.y"
            :x2="label.tickEnd.x"
            :y2="label.tickEnd.y"
            class="tick"
          />
          <text :x="label.position.x" :y="label.position.y" class="tick-label">
            {{ label.value }}
          </text>
        </g>
        <circle
          v-if="value !== null"
          :cx="indicator.x"
          :cy="indicator.y"
          r="4"
          class="indicator"
        />
      </svg>
      <div v-if="$slots.center" class="dial-center"><slot name="center" /></div>
      <div v-else class="plain-value">
        {{ displayValue }}<small v-if="value !== null">%</small>
      </div>
      <div class="power-reading">
        <span>Motor power</span
        ><strong v-if="$slots.center"
          >{{ displayValue
          }}<template v-if="value !== null">%</template></strong
        >
      </div>
    </div>
    <div v-if="$slots.extra" class="extra-info"><slot name="extra" /></div>
  </div>
</template>
<script setup lang="ts">
import { computed } from "vue";
import { roundNumber } from "@/util/number";
export interface SpeedometerParams {
  value: number | null;
  minValue: number;
  maxValue: number;
  segments: number;
  disabledThreshold?: number;
  class?: string;
  size?: number;
  maxAngle?: number;
}
const props = defineProps<SpeedometerParams>();
const sweep = computed(() => Math.max(1, Math.min(300, props.maxAngle ?? 240)));
const start = computed(() => 90 + (360 - sweep.value) / 2);
const fraction = (value: number) => {
  const range = props.maxValue - props.minValue;
  return range > 0
    ? Math.max(0, Math.min(1, (value - props.minValue) / range))
    : 0;
};
const point = (ratio: number, radius: number) => {
  const angle = ((start.value + ratio * sweep.value) * Math.PI) / 180;
  return {
    x: 150 + Math.cos(angle) * radius,
    y: 150 + Math.sin(angle) * radius,
  };
};
const arcPath = computed(() => {
  const first = point(0, 127),
    last = point(1, 127);
  return `M ${first.x} ${first.y} A 127 127 0 ${sweep.value > 180 ? 1 : 0} 1 ${last.x} ${last.y}`;
});
const valuePercent = computed(() => fraction(Math.abs(props.value ?? 0)) * 100);
const allowedPercent = computed(
  () => fraction(props.disabledThreshold ?? props.maxValue) * 100,
);
const indicator = computed(() => point(valuePercent.value / 100, 127));
const displayValue = computed(() =>
  props.value === null ? "—" : roundNumber(props.value),
);
const outerLabels = computed(() => {
  const segments = Math.max(1, Math.round(props.segments));
  return Array.from({ length: segments + 1 }, (_, index) => {
    const ratio = index / segments;
    const value = props.minValue + (props.maxValue - props.minValue) * ratio;
    return {
      value: roundNumber(value),
      position: point(ratio, 145),
      tickStart: point(ratio, 117),
      tickEnd: point(ratio, 122),
      disabled:
        props.disabledThreshold !== undefined &&
        value > props.disabledThreshold,
    };
  });
});
</script>
<style scoped>
.speedometer {
  max-width: 100%;
  color: #e2e8f0;
  font:
    12px/1.4 ui-sans-serif,
    system-ui,
    sans-serif;
  font-variant-numeric: tabular-nums;
}
.dial {
  position: relative;
  width: 100%;
  aspect-ratio: 1;
  pointer-events: none;
}
svg {
  display: block;
  width: 100%;
  height: 100%;
  overflow: visible;
}
.arc-track,
.arc-allowed,
.arc-value {
  fill: none;
  stroke-width: 5;
  stroke-linecap: round;
}
.arc-track {
  stroke: #334155;
}
.arc-allowed {
  stroke: #64748b;
}
.arc-value {
  stroke: #22d3ee;
}
.tick {
  stroke: #94a3b8;
  stroke-width: 1;
}
.tick-label {
  fill: #e2e8f0;
  font-size: 13px;
  text-anchor: middle;
  dominant-baseline: central;
}
.disabled {
  opacity: 0.4;
}
.indicator {
  fill: #f8fafc;
  stroke: #22d3ee;
  stroke-width: 2;
}
.dial-center {
  position: absolute;
  inset: 17%;
  border-radius: 50%;
  overflow: hidden;
  background: rgb(2 6 23 / 30%);
}
.plain-value {
  position: absolute;
  inset: 30% 0;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 42px;
  font-weight: 600;
}
.plain-value small {
  font-size: 18px;
  margin-left: 4px;
}
.power-reading {
  position: absolute;
  bottom: 2%;
  left: 0;
  right: 0;
  height: 38px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
}
.power-reading span {
  color: #94a3b8;
}
.power-reading strong {
  font-size: 18px;
  line-height: 22px;
}
.extra-info {
  width: 100%;
}
</style>
