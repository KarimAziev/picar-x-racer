<template>
  <div class="flex flex-col gap-3">
    <CameraControls
      id="stream-controls"
      v-model="draft"
      :device="camera.data.device"
      :fps="camera.data.fps"
      :disabled="busy"
    />
    <div class="flex items-center gap-1">
      <Button
        class="self-start"
        label="Apply camera controls"
        :disabled="busy || !valid || !camera.data.device"
        :loading="camera.loading"
        @click="apply"
      />
      <TooltipHelp
        label="Apply camera controls help"
        tooltip="Apply these exposure, gain, and focus settings to the live preview and current stream snapshots. Photo presets use their own controls: edit and save the preset, then take a new photo to check the result."
      />
    </div>
    <CameraReadings
      v-if="
        camera.streamMetadata?.device === camera.data.device &&
        camera.streamMetadata
      "
      label="Measured stream frame"
      :metadata="camera.streamMetadata"
    />
    <p v-else class="text-sm text-muted-color">
      Start the preview and refresh readings to see measured exposure and gain
      on supported cameras.
    </p>
    <p v-if="camera.metadataError" role="alert" class="text-sm text-error">
      {{ camera.metadataError }}
    </p>
    <Button
      label="Refresh readings"
      text
      class="self-start"
      :loading="camera.metadataLoading"
      :disabled="busy"
      @click="camera.fetchMetadata()"
    />
  </div>
</template>

<script setup lang="ts">
import CameraReadings from "@/features/settings/components/camera/CameraReadings.vue";
import TooltipHelp from "@/ui/TooltipHelp.vue";
import { computed, onMounted, ref, watch } from "vue";
import CameraControls from "@/features/settings/components/camera/CameraControls.vue";
import { useCameraStore } from "@/features/settings/stores";
import {
  validCameraControls,
  type CameraControls as Controls,
} from "@/features/settings/camera-controls";

const camera = useCameraStore();
const draft = ref<Controls>({});
const busy = computed(
  () =>
    camera.loading ||
    camera.capturing ||
    camera.controlsLoading[camera.data.device ?? ""],
);
const valid = computed(() =>
  validCameraControls(
    draft.value,
    camera.controlCapabilities[camera.data.device ?? ""],
    camera.data.fps,
  ),
);
watch(
  () => camera.data,
  (data) => {
    draft.value = { ...data.controls };
  },
  { immediate: true, deep: true },
);
onMounted(() => camera.fetchMetadata());
const apply = async () => {
  if (!busy.value && valid.value && camera.data.device) {
    await camera.updateData({ ...camera.data, controls: { ...draft.value } });
    await camera.fetchMetadata();
  }
};
</script>
