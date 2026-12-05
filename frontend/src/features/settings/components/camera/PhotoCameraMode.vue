<template>
  <div class="flex flex-col gap-1 min-w-0">
    <div class="flex items-center gap-1">
      <label for="photo-mode">Camera mode</label>
      <TooltipHelp label="Camera mode help" :tooltip="cameraHelp.photoMode" />
    </div>
    <Select
      class="w-full! max-w-none!"
      inputId="photo-mode"
      :modelValue="selectedIndex"
      :options="options"
      optionLabel="label"
      optionValue="value"
      placeholder="Choose a supported mode"
      :disabled="disabled || !modes.length"
      fluid
      @update:modelValue="selectMode"
    />
    <p v-if="!modes.length" role="alert" class="text-sm text-red-500">
      Camera modes are unavailable. Connect the camera and refresh the camera
      list.
    </p>
    <template v-else-if="selectedMode && isStepwiseDevice(selectedMode)">
      <label for="photo-resolution">Resolution preset</label>
      <Select
        class="w-full! max-w-none!"
        inputId="photo-resolution"
        :modelValue="resolution"
        :options="resolutions"
        optionLabel="label"
        optionValue="value"
        placeholder="Custom resolution"
        :disabled="disabled"
        fluid
        @update:modelValue="selectResolution"
      />
      <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <NumberInputField
          v-for="field in fields"
          :key="field.key"
          :field="`photo-${field.key}`"
          :label="field.label"
          :tooltipHelp="field.key === 'fps' ? cameraHelp.fps : undefined"
          inputClassName="w-full! max-w-none!"
          inputClass="w-full! max-w-none!"
          :modelValue="model[field.key]"
          :min="selectedMode[`min_${field.key}`]"
          :max="selectedMode[`max_${field.key}`]"
          :step="selectedMode[`${field.key}_step`] || 1"
          :maxFractionDigits="field.key === 'fps' ? 3 : 0"
          :useGrouping="false"
          :disabled="disabled"
          :invalid="!!errors[field.key]"
          :message="errors[field.key]"
          :aria-label="field.label"
          :placeholder="field.key === 'fps' ? 'Automatic' : undefined"
          fluid
          @update:modelValue="updateField(field.key, $event)"
        >
          <Slider
            v-if="
              selectedMode[`max_${field.key}`] >
              selectedMode[`min_${field.key}`]
            "
            class="my-3 mx-2 cursor-pointer"
            :aria-label="`${field.label} slider`"
            :modelValue="model[field.key] ?? selectedMode[`min_${field.key}`]"
            :min="selectedMode[`min_${field.key}`]"
            :max="selectedMode[`max_${field.key}`]"
            :step="selectedMode[`${field.key}_step`] || 1"
            :disabled="disabled"
            @update:modelValue="updateField(field.key, $event)"
          />
        </NumberInputField>
      </div>
      <p class="text-sm text-muted-color">
        Leave FPS empty to let the camera choose automatically.
      </p>
    </template>
    <p v-else-if="!valid" role="alert" class="text-sm text-red-500">
      The saved resolution, FPS, or pixel format is unavailable. Choose a
      supported mode.
    </p>
  </div>
</template>

<script setup lang="ts">
import TooltipHelp from "@/ui/TooltipHelp.vue";
import { cameraHelp } from "@/features/settings/components/camera/help";
import { computed, ref, watch } from "vue";
import type { CameraSettings, Device } from "@/features/settings/interface";
import {
  generateLabel,
  isStepwiseDevice,
} from "@/features/settings/components/camera/util";
import {
  presetOptions,
  type PresetOptionValue,
} from "@/features/settings/components/camera/config";
import {
  photoCameraSettings,
  photoModeErrors,
  supportsPhotoMode,
} from "@/features/settings/photo";
import { isNumber } from "@/util/guards";
import NumberInputField from "@/ui/NumberInputField.vue";

const props = defineProps<{ devices: Device[]; disabled?: boolean }>();
const model = defineModel<CameraSettings>({ required: true });
const modes = computed(() =>
  props.devices.filter((mode) => mode.device === model.value.device),
);
const selectedIndex = ref<number | null>(null);
const selectedMode = computed(() =>
  isNumber(selectedIndex.value) ? modes.value[selectedIndex.value] : undefined,
);
const options = computed(() =>
  modes.value.map((mode, value) => ({ label: generateLabel(mode), value })),
);
const fields = [
  { key: "width", label: "Width" },
  { key: "height", label: "Height" },
  { key: "fps", label: "FPS" },
] as const;
const errors = computed<ReturnType<typeof photoModeErrors>>(() =>
  selectedMode.value ? photoModeErrors(model.value, selectedMode.value) : {},
);
const valid = computed(() =>
  modes.value.some((mode) => supportsPhotoMode(model.value, mode)),
);
const resolutions = computed(() =>
  selectedMode.value
    ? presetOptions.filter(({ value }) =>
        supportsPhotoMode(
          { ...model.value, ...value, fps: null },
          selectedMode.value!,
        ),
      )
    : [],
);
const resolution = computed(
  () =>
    resolutions.value.find(
      ({ value }) =>
        value.width === model.value.width &&
        value.height === model.value.height,
    )?.value,
);

watch(
  [() => model.value.device, () => props.devices],
  () => {
    const available = modes.value;
    const exact = available.findIndex((mode) =>
      supportsPhotoMode(model.value, mode),
    );
    const ranged = available.findIndex(
      (mode) =>
        isStepwiseDevice(mode) &&
        (!model.value.pixel_format ||
          mode.pixel_format === model.value.pixel_format) &&
        (!model.value.media_type || mode.media_type === model.value.media_type),
    );
    const index = exact >= 0 ? exact : ranged;
    selectedIndex.value = index >= 0 ? index : null;
  },
  { immediate: true },
);

function selectMode(index: number) {
  const mode = modes.value[index];
  if (!mode) return;
  selectedIndex.value = index;
  model.value = {
    ...model.value,
    ...photoCameraSettings(mode),
    use_gstreamer: model.value.use_gstreamer,
  };
}
function selectResolution(value: PresetOptionValue) {
  model.value = { ...model.value, ...value };
}
function updateField(
  key: "width" | "height" | "fps",
  value: number | number[] | null | undefined,
) {
  model.value = { ...model.value, [key]: isNumber(value) ? value : null };
}
</script>
