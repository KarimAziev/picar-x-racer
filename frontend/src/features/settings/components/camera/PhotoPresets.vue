<template>
  <div class="flex flex-col gap-3 min-w-0">
    <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
      <div class="flex flex-col gap-1 min-w-0">
        <div class="flex items-center gap-1">
          <label for="photo-preset" class="font-bold">Capture mode</label>
          <TooltipHelp
            label="Capture mode help"
            :tooltip="cameraHelp.capture"
          />
        </div>
        <Select
          class="w-full! max-w-none!"
          fluid
          inputId="photo-preset"
          placeholder="Current stream snapshot"
          :modelValue="photo.selected_preset_id"
          :options="presetOptions"
          optionLabel="label"
          optionValue="value"
          :disabled="busy"
          @update:modelValue="selectPreset"
        />
      </div>
    </div>
    <div class="flex flex-wrap gap-2">
      <Button
        label="New preset"
        icon="pi pi-plus"
        :disabled="busy"
        @click="newPreset"
      />
      <Button
        v-if="selectedPreset"
        label="Edit"
        text
        :disabled="busy"
        @click="editPreset"
      />
      <Button
        v-if="selectedPreset"
        label="Delete"
        text
        severity="danger"
        :disabled="busy"
        @click="deletePreset()"
      />
    </div>

    <div v-if="draft" class="flex flex-col gap-3 min-w-0">
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div class="flex flex-col gap-1 min-w-0">
          <label for="photo-name">Preset name</label>
          <InputText
            class="w-full! max-w-none!"
            fluid
            id="photo-name"
            v-model="draft.name"
            :maxlength="100"
            :disabled="busy"
          />
        </div>
        <div class="flex flex-col gap-1 min-w-0">
          <label for="photo-camera">Camera</label>
          <Select
            class="w-full! max-w-none!"
            fluid
            inputId="photo-camera"
            :modelValue="draft.camera.device"
            :options="cameraOptions"
            optionLabel="label"
            optionValue="value"
            :disabled="busy"
            @update:modelValue="selectCamera"
          />
        </div>
        <PhotoCameraMode
          :key="editorRevision"
          v-model="draft.camera"
          :devices="cameraStore.devices"
          :disabled="busy"
        />
        <NumberInputField
          field="photo-settle"
          label="Settling time (seconds)"
          :tooltipHelp="cameraHelp.settling"
          inputClassName="w-full! max-w-none!"
          inputClass="w-full! max-w-none!"
          fieldClassName="min-w-0 gap-1"
          v-model="draft.settle_seconds"
          :min="0"
          :max="5"
          :step="0.1"
          :maxFractionDigits="1"
          :invalid="!!outputErrors.settle_seconds"
          :message="outputErrors.settle_seconds"
          fluid
          :disabled="busy"
        />
      </div>
      <Button
        class="self-start"
        label="Refresh cameras"
        text
        :loading="cameraStore.loading"
        :disabled="busy"
        @click="cameraStore.fetchDevices()"
      />
      <p
        v-if="cameraStore.devicesError"
        role="alert"
        class="text-sm text-red-500"
      >
        {{ cameraStore.devicesError }}
      </p>
      <CameraControls
        id="photo-controls"
        v-model="draft.camera.controls"
        :device="draft.camera.device"
        :fps="draft.camera.fps"
        :disabled="busy"
      />
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div class="flex flex-col gap-1 min-w-0">
          <div class="flex items-center gap-1">
            <label for="photo-format">File format</label>
            <TooltipHelp
              label="File format help"
              tooltip="JPEG makes smaller files for sharing. PNG preserves the captured pixels without JPEG compression and usually creates larger files."
            />
          </div>
          <Select
            class="w-full! max-w-none!"
            fluid
            inputId="photo-format"
            v-model="draft.format"
            :options="formats"
            optionLabel="label"
            optionValue="value"
            :disabled="busy"
          />
        </div>
        <NumberInputField
          v-if="draft.format === '.jpg' || outputErrors.quality"
          field="photo-quality"
          label="JPEG quality"
          tooltipHelp="Higher quality preserves more detail and makes larger files. Start around 90–95. Quality controls compression, not brightness or focus."
          inputClassName="w-full! max-w-none!"
          inputClass="w-full! max-w-none!"
          fieldClassName="min-w-0 gap-1"
          v-model="draft.quality"
          :min="0"
          :max="100"
          :maxFractionDigits="0"
          :invalid="!!outputErrors.quality"
          :message="outputErrors.quality"
          fluid
          :disabled="busy"
        />
        <div class="flex flex-col gap-1 min-w-0">
          <label for="photo-rotation">Rotation</label>
          <Select
            class="w-full! max-w-none!"
            fluid
            inputId="photo-rotation"
            v-model="draft.rotation"
            :options="[0, 90, 180, 270]"
            :disabled="busy"
          />
        </div>
        <div class="flex flex-col gap-1 min-w-0">
          <label for="photo-effect">Effect</label>
          <Select
            class="w-full! max-w-none!"
            fluid
            inputId="photo-effect"
            v-model="draft.enhance_mode"
            :options="streamStore.enhancers"
            showClear
            placeholder="None"
            :disabled="busy"
          />
        </div>
      </div>
      <label v-if="gstreamerAvailable" class="flex items-center gap-2">
        <Checkbox
          v-model="draft.camera.use_gstreamer"
          binary
          :disabled="busy"
        />
        Use GStreamer (V4L2 cameras)
      </label>
      <div class="flex flex-wrap gap-2">
        <Button
          label="Save preset"
          :disabled="busy || !validDraft"
          :loading="settingsStore.savingPhotoSettings"
          @click="savePreset"
        />
        <Button label="Cancel" text :disabled="busy" @click="draft = null" />
        <Button
          v-if="photo.presets.some((preset) => preset.id === draft?.id)"
          label="Delete preset"
          text
          severity="danger"
          :disabled="busy"
          @click="deletePreset(draft.id)"
        />
      </div>
    </div>
    <div
      v-if="cameraStore.lastPhotoCapture?.camera_metadata"
      class="flex flex-col gap-1 min-w-0"
    >
      <CameraReadings
        label="Last captured photo"
        :metadata="cameraStore.lastPhotoCapture.camera_metadata"
      />
      <p class="text-sm text-muted-color break-all">
        {{ cameraStore.lastPhotoCapture.file }}
      </p>
    </div>
    <p
      v-if="settingsStore.photoSettingsError"
      role="alert"
      class="text-sm text-red-500"
    >
      {{ settingsStore.photoSettingsError }}
    </p>
  </div>
</template>

<script setup lang="ts">
import CameraReadings from "@/features/settings/components/camera/CameraReadings.vue";
import NumberInputField from "@/ui/NumberInputField.vue";
import TooltipHelp from "@/ui/TooltipHelp.vue";
import { cameraHelp } from "@/features/settings/components/camera/help";
import { computed, ref } from "vue";
import {
  useCameraStore,
  useSettingsStore,
  useStreamStore,
} from "@/features/settings/stores";
import type { PhotoPreset, PhotoPresetDraft } from "@/features/settings/photo";
import {
  extractDeviceAPI,
  isGstreamerCapableApi,
} from "@/features/settings/components/camera/util";
import {
  photoOutputErrors,
  photoCameraSettings,
  supportsPhotoMode,
} from "@/features/settings/photo";
import PhotoCameraMode from "@/features/settings/components/camera/PhotoCameraMode.vue";
import { cloneDeep, isObjectEquals } from "@/util/obj";
import { isNumber } from "@/util/guards";
import CameraControls from "@/features/settings/components/camera/CameraControls.vue";
import { validCameraControls } from "@/features/settings/camera-controls";

const cameraStore = useCameraStore();
const settingsStore = useSettingsStore();
const streamStore = useStreamStore();
const draft = ref<PhotoPresetDraft | null>(null);
const editorRevision = ref(0);
const photo = computed(
  () => settingsStore.data.photo ?? { presets: [], selected_preset_id: null },
);
const busy = computed(
  () =>
    cameraStore.capturing ||
    cameraStore.loading ||
    settingsStore.savingPhotoSettings,
);
const selectedPreset = computed(() =>
  photo.value.presets.find(
    (item) => item.id === photo.value.selected_preset_id,
  ),
);
const presetOptions = computed(() => [
  { label: "Current stream snapshot", value: null },
  ...photo.value.presets.map((item) => ({ label: item.name, value: item.id })),
]);
const cameraOptions = computed(() =>
  Array.from(
    new Map(
      cameraStore.devices.map((device) => [
        device.device,
        {
          label: device.name
            ? `${device.name} (${device.device})`
            : device.device,
          value: device.device,
        },
      ]),
    ).values(),
  ),
);
const gstreamerAvailable = computed(() =>
  isGstreamerCapableApi(extractDeviceAPI(draft.value?.camera.device) || "v4l2"),
);
const formats = [
  { label: "JPEG", value: ".jpg" },
  { label: "PNG", value: ".png" },
];
const supportedCamera = computed(() => {
  const item = draft.value;
  return (
    !!item &&
    cameraStore.devices.some((mode) => supportsPhotoMode(item.camera, mode)) &&
    validCameraControls(
      item.camera.controls ?? {},
      cameraStore.controlCapabilities[item.camera.device],
      item.camera.fps,
    )
  );
});
const preservedOfflineCamera = computed(() => {
  const item = draft.value;
  return (
    !!item &&
    !cameraStore.devices.some((mode) => mode.device === item.camera.device) &&
    photo.value.presets.some(
      (saved) =>
        saved.id === item.id && isObjectEquals(saved.camera, item.camera),
    )
  );
});
const outputErrors = computed(() =>
  draft.value ? photoOutputErrors(draft.value) : {},
);
const validDraft = computed(() => {
  const item = draft.value;
  return (
    !!item &&
    !!item.name.trim() &&
    !!item.camera.device &&
    (supportedCamera.value || preservedOfflineCamera.value) &&
    isNumber(item.camera.width) &&
    item.camera.width > 0 &&
    isNumber(item.camera.height) &&
    item.camera.height > 0 &&
    Object.keys(outputErrors.value).length === 0
  );
});

const selectPreset = async (id: string | null) => {
  if (
    await settingsStore.savePhotoSettings({
      ...photo.value,
      selected_preset_id: id,
    })
  ) {
    draft.value = null;
  } else {
    const preset = photo.value.presets.find((item) => item.id === id);
    if (preset) {
      editorRevision.value += 1;
      draft.value = cloneDeep(preset);
    }
  }
};
const newPreset = () => {
  editorRevision.value += 1;
  settingsStore.photoSettingsError = null;
  const camera = cameraStore.data;
  const device = camera.device || cameraOptions.value[0]?.value || "";
  const mode =
    cameraStore.devices.find((mode) => supportsPhotoMode(camera, mode)) ??
    cameraStore.devices.find((mode) => mode.device === device);
  const initialCamera =
    mode &&
    supportsPhotoMode(camera, mode) &&
    camera.device &&
    isNumber(camera.width) &&
    isNumber(camera.height)
      ? {
          ...camera,
          device: camera.device,
          width: camera.width,
          height: camera.height,
        }
      : mode
        ? photoCameraSettings(mode)
        : { device, width: 0, height: 0 };
  draft.value = {
    id: `photo-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    name: "Photo preset",
    camera: initialCamera,
    format: ".jpg",
    quality: 95,
    rotation: streamStore.data.rotation || 0,
    enhance_mode: null,
    settle_seconds: 0.5,
  };
};
const editPreset = () => {
  editorRevision.value += 1;
  settingsStore.photoSettingsError = null;
  if (selectedPreset.value) draft.value = cloneDeep(selectedPreset.value);
};
const selectCamera = (device: string) => {
  if (!draft.value) return;
  const mode = cameraStore.devices.find((mode) => mode.device === device);
  if (mode) draft.value.camera = photoCameraSettings(mode);
};
const savePreset = async () => {
  if (!draft.value || !validDraft.value) return;
  const { quality, settle_seconds } = draft.value;
  if (!isNumber(quality) || !isNumber(settle_seconds)) return;
  const preset: PhotoPreset = {
    ...cloneDeep(draft.value),
    quality,
    settle_seconds,
  };
  preset.name = preset.name.trim();
  const presets = photo.value.presets.some((item) => item.id === preset.id)
    ? photo.value.presets.map((item) => (item.id === preset.id ? preset : item))
    : [...photo.value.presets, preset];
  if (
    await settingsStore.savePhotoSettings({
      presets,
      selected_preset_id: cameraStore.devices.some((mode) =>
        supportsPhotoMode(preset.camera, mode),
      )
        ? preset.id
        : photo.value.selected_preset_id,
    })
  )
    draft.value = null;
};
const deletePreset = async (id = photo.value.selected_preset_id) => {
  if (
    await settingsStore.savePhotoSettings({
      presets: photo.value.presets.filter((item) => item.id !== id),
      selected_preset_id:
        photo.value.selected_preset_id === id
          ? null
          : photo.value.selected_preset_id,
    })
  )
    draft.value = null;
};
</script>
