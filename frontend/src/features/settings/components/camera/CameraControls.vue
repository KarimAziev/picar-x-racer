<template>
  <div class="flex flex-col gap-3 min-w-0">
    <p v-if="loading" class="text-sm text-muted-color" role="status">
      Checking camera controls…
    </p>
    <p v-else-if="error" class="text-sm text-error" role="alert">{{ error }}</p>
    <p v-else-if="capabilities?.message" class="text-sm text-muted-color">
      {{ capabilities.message }}
    </p>
    <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
      <div class="flex flex-col gap-1 min-w-0">
        <div class="flex items-center gap-1">
          <label :for="`${id}-exposure`">Exposure</label>
          <TooltipHelp label="Exposure help" :tooltip="cameraHelp.exposure" />
        </div>
        <Select
          :inputId="`${id}-exposure`"
          placeholder="Camera default"
          :modelValue="model.exposure_mode ?? null"
          :options="exposureOptions"
          optionLabel="label"
          optionValue="value"
          class="w-full! max-w-none!"
          fluid
          :disabled="disabled || loading"
          @update:modelValue="setExposure"
        />
        <span
          v-if="capabilities && !capabilities.exposure_modes.length"
          class="text-sm text-muted-color"
          >Exposure controls unavailable.</span
        >
      </div>
      <NumberInputField
        v-if="model.exposure_mode === 'manual'"
        :field="`${id}-exposure-time`"
        label="Exposure time (µs)"
        :tooltipHelp="cameraHelp.exposureTime"
        :modelValue="model.exposure_time_us"
        @update:modelValue="
          model = { ...model, exposure_time_us: $event ?? null }
        "
        :min="exposureLimits?.min"
        :max="exposureLimits?.max"
        :step="exposureLimits?.step ?? 1"
        :useGrouping="false"
        :maxFractionDigits="0"
        :invalid="!!errors.exposure_time_us"
        :message="errors.exposure_time_us"
        inputClassName="w-full! max-w-none!"
        inputClass="w-full! max-w-none!"
        fieldClassName="min-w-0 gap-1"
        fluid
        :disabled="disabled || loading"
      >
        <Slider
          v-if="exposureLimits && exposureLimits.max > exposureLimits.min"
          class="my-3 mx-2"
          aria-label="Exposure time slider"
          :modelValue="model.exposure_time_us ?? exposureLimits.min"
          :min="exposureLimits.min"
          :max="exposureLimits.max"
          :step="exposureLimits.step ?? 1"
          :disabled="disabled || loading"
          @update:modelValue="setNumeric('exposure_time_us', $event)"
        />
        <span class="text-sm text-muted-color"
          >1,000 µs = 1 ms. Maximum {{ exposureLimits?.max }} µs at this frame
          rate.</span
        >
      </NumberInputField>
      <div
        class="flex flex-col gap-1 min-w-0"
        v-if="capabilities?.gain_modes?.length || model.gain_mode"
      >
        <div class="flex items-center gap-1">
          <label :for="`${id}-gain`">Gain</label>
          <TooltipHelp label="Gain help" :tooltip="cameraHelp.gain" />
        </div>
        <Select
          :inputId="`${id}-gain`"
          placeholder="Camera default"
          :modelValue="model.gain_mode ?? null"
          :options="gainOptions"
          optionLabel="label"
          optionValue="value"
          class="w-full! max-w-none!"
          fluid
          :disabled="disabled || loading"
          :invalid="!!errors.gain_mode"
          @update:modelValue="setGain"
        />
        <span v-if="errors.gain_mode" class="text-sm text-error">{{
          errors.gain_mode
        }}</span>
        <span
          v-if="
            capabilities?.gain_modes?.length && !capabilities.independent_gain
          "
          class="text-sm text-muted-color"
          >This camera adjusts exposure and gain modes together.</span
        >
      </div>
      <NumberInputField
        v-if="model.gain_mode === 'manual'"
        :field="`${id}-analogue-gain`"
        label="Analogue gain (×)"
        :tooltipHelp="cameraHelp.analogueGain"
        :modelValue="model.analogue_gain"
        @update:modelValue="model = { ...model, analogue_gain: $event ?? null }"
        :min="capabilities?.analogue_gain?.min"
        :max="capabilities?.analogue_gain?.max"
        :step="capabilities?.analogue_gain?.step ?? 0.1"
        :maxFractionDigits="6"
        :useGrouping="false"
        :invalid="!!errors.analogue_gain"
        :message="errors.analogue_gain"
        inputClassName="w-full! max-w-none!"
        inputClass="w-full! max-w-none!"
        fieldClassName="min-w-0 gap-1"
        fluid
        :disabled="disabled || loading"
      >
        <Slider
          v-if="
            capabilities?.analogue_gain &&
            capabilities.analogue_gain.max > capabilities.analogue_gain.min
          "
          class="my-3 mx-2"
          aria-label="Analogue gain slider"
          :modelValue="model.analogue_gain ?? capabilities.analogue_gain.min"
          :min="gainMinimum"
          :max="capabilities.analogue_gain.max"
          :step="capabilities.analogue_gain.step ?? 0.1"
          :disabled="disabled || loading"
          @update:modelValue="setNumeric('analogue_gain', $event)"
        />
      </NumberInputField>
      <div class="flex flex-col gap-1 min-w-0">
        <div class="flex items-center gap-1">
          <label :for="`${id}-focus`">Focus</label>
          <TooltipHelp label="Focus help" :tooltip="cameraHelp.focus" />
        </div>
        <Select
          :inputId="`${id}-focus`"
          placeholder="Camera default"
          :modelValue="model.focus_mode ?? null"
          :options="focusOptions"
          optionLabel="label"
          optionValue="value"
          class="w-full! max-w-none!"
          fluid
          :disabled="disabled || loading"
          @update:modelValue="setFocus"
        />
        <span
          v-if="capabilities && !capabilities.focus_modes.length"
          class="text-sm text-muted-color"
          >Focus controls unavailable.</span
        >
      </div>
      <NumberInputField
        v-if="model.focus_mode === 'manual'"
        :field="`${id}-focus-position`"
        :label="`Focus position (${capabilities?.focus_position?.unit ?? 'camera units'})`"
        :tooltipHelp="cameraHelp.focusPosition"
        :modelValue="model.focus_position"
        @update:modelValue="
          model = { ...model, focus_position: $event ?? null }
        "
        :min="capabilities?.focus_position?.min"
        :max="capabilities?.focus_position?.max"
        :step="capabilities?.focus_position?.step ?? 0.1"
        :maxFractionDigits="3"
        :useGrouping="false"
        :invalid="!!errors.focus_position"
        :message="errors.focus_position"
        inputClassName="w-full! max-w-none!"
        inputClass="w-full! max-w-none!"
        fieldClassName="min-w-0 gap-1"
        fluid
        :disabled="disabled || loading"
      >
        <Slider
          v-if="
            capabilities?.focus_position &&
            capabilities.focus_position.max > capabilities.focus_position.min
          "
          class="my-3 mx-2"
          aria-label="Focus position slider"
          :modelValue="model.focus_position ?? capabilities.focus_position.min"
          :min="capabilities.focus_position.min"
          :max="capabilities.focus_position.max"
          :step="capabilities.focus_position.step ?? 0.1"
          :disabled="disabled || loading"
          @update:modelValue="setNumeric('focus_position', $event)"
        />
        <span
          v-if="capabilities?.focus_position?.unit === 'dioptres'"
          class="text-sm text-muted-color"
          >0 focuses at infinity; 1 at about 1 metre; 2 at about 0.5
          metres.</span
        >
      </NumberInputField>
    </div>
    <p v-if="!valid && !loading" class="text-sm text-error" role="alert">
      Choose supported modes and values within the camera limits. Exposure must
      fit the frame interval.
    </p>
  </div>
</template>

<script setup lang="ts">
import NumberInputField from "@/ui/NumberInputField.vue";
import { isNumber } from "@/util/guards";
import TooltipHelp from "@/ui/TooltipHelp.vue";
import { cameraHelp } from "@/features/settings/components/camera/help";
import { computed, watch } from "vue";
import { useCameraStore } from "@/features/settings/stores";
import type {
  CameraControls,
  CameraControlMode,
} from "@/features/settings/camera-controls";
import {
  cameraControlErrors,
  exposureRange,
  validCameraControls,
} from "@/features/settings/camera-controls";

const props = defineProps<{
  id: string;
  device?: string | null;
  fps?: number | null;
  disabled?: boolean;
}>();
const model = defineModel<CameraControls>({ default: () => ({}) });
const store = useCameraStore();
const capabilities = computed(
  () => store.controlCapabilities[props.device ?? ""],
);
const loading = computed(() => store.controlsLoading[props.device ?? ""]);
const error = computed(() => store.controlErrors[props.device ?? ""]);
const valid = computed(() =>
  validCameraControls(model.value, capabilities.value, props.fps),
);
const options = (modes: CameraControlMode[]) => [
  { label: "Camera default", value: null },
  ...modes.map((value) => ({
    label: value === "auto" ? "Automatic" : "Manual",
    value,
  })),
];
const exposureOptions = computed(() =>
  options(capabilities.value?.exposure_modes ?? []),
);
const focusOptions = computed(() =>
  options(capabilities.value?.focus_modes ?? []),
);
const errors = computed(() =>
  cameraControlErrors(model.value, capabilities.value, props.fps),
);
const exposureLimits = computed(() =>
  exposureRange(capabilities.value, props.fps),
);
const gainOptions = computed(() =>
  options(capabilities.value?.gain_modes ?? []),
);
const gainMinimum = computed(() => {
  const range = capabilities.value?.analogue_gain;
  return range
    ? Math.min(
        range.max,
        range.step ? range.min : Math.ceil(range.min * 10) / 10,
      )
    : 1;
});
const setNumeric = (
  field: "exposure_time_us" | "analogue_gain" | "focus_position",
  value: number | number[] | null | undefined,
) => {
  model.value = { ...model.value, [field]: isNumber(value) ? value : null };
};
const setGain = (mode: CameraControlMode | null) => {
  const coupled = mode && !capabilities.value?.independent_gain;
  model.value = {
    ...model.value,
    gain_mode: mode,
    analogue_gain: mode === "manual" ? gainMinimum.value : null,
    ...(coupled
      ? {
          exposure_mode: mode,
          exposure_time_us:
            mode === "manual"
              ? (model.value.exposure_time_us ??
                Math.ceil(exposureLimits.value?.min ?? 1000))
              : null,
        }
      : {}),
  };
};
const setExposure = (mode: CameraControlMode | null) => {
  model.value = {
    ...model.value,
    exposure_mode: mode,
    ...(mode && capabilities.value?.gain_modes?.length
      ? {
          gain_mode: capabilities.value.independent_gain
            ? (model.value.gain_mode ?? "auto")
            : mode,
          analogue_gain: capabilities.value.independent_gain
            ? model.value.analogue_gain
            : mode === "manual"
              ? (model.value.analogue_gain ?? gainMinimum.value)
              : null,
        }
      : {}),
    exposure_time_us:
      mode === "manual"
        ? Math.ceil(capabilities.value?.exposure_time_us?.min ?? 1000)
        : null,
  };
};
const setFocus = (mode: CameraControlMode | null) => {
  model.value = {
    ...model.value,
    focus_mode: mode,
    focus_position:
      mode === "manual" ? (capabilities.value?.focus_position?.min ?? 0) : null,
  };
};
watch(
  () => props.device,
  (device) => {
    if (device) void store.fetchControlCapabilities(device);
  },
  { immediate: true },
);
</script>
