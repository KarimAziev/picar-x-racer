<template>
  <div class="flex flex-col gap-2 min-w-0">
    <div class="flex items-center gap-1 font-bold">
      <span>{{ label }}</span>
      <TooltipHelp
        :label="`${label} help`"
        tooltip="These are camera-reported values for a captured frame. They can differ from requested settings because of sensor limits and automatic adjustments. Analogue gain amplifies the sensor signal; digital gain is applied automatically during image processing. Higher gain can increase visible noise."
      />
    </div>
    <p class="text-sm text-muted-color">{{ cameraName }} · {{ capturedAt }}</p>
    <div class="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-1">
      <InfoItem
        label="Exposure"
        :value="format(metadata.exposure_time_us, ' µs')"
      />
      <InfoItem
        label="Analogue gain"
        :value="format(metadata.analogue_gain, '×')"
      />
      <InfoItem
        label="Digital gain"
        :value="format(metadata.digital_gain, '×')"
      />
      <InfoItem label="Frame rate" :value="format(frameRate, ' FPS')" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import type { CameraMetadata } from "@/features/settings/camera-controls";
import { useCameraStore } from "@/features/settings/stores";
import { isNumber } from "@/util/guards";
import InfoItem from "@/ui/InfoItem.vue";
import TooltipHelp from "@/ui/TooltipHelp.vue";

const props = defineProps<{ metadata: CameraMetadata; label: string }>();
const camera = useCameraStore();
const cameraName = computed(
  () =>
    camera.devices.find((device) => device.device === props.metadata.device)
      ?.name || "Camera",
);
const capturedAt = computed(() =>
  new Date(props.metadata.captured_at * 1000).toLocaleTimeString(),
);
const frameRate = computed(() =>
  props.metadata.frame_duration_us
    ? 1_000_000 / props.metadata.frame_duration_us
    : null,
);
const format = (value: number | null | undefined, suffix: string) =>
  isNumber(value)
    ? `${value.toLocaleString(undefined, { maximumFractionDigits: 3 })}${suffix}`
    : "Unavailable";
</script>
