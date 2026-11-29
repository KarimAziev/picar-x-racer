<template>
  <div
    class="relative size-full min-w-0 overflow-hidden"
    :class="class"
    :aria-busy="loadingModel"
  >
    <div
      ref="rootElement"
      class="absolute inset-0"
      :class="{ invisible: loadingModel }"
      :aria-hidden="loadingModel"
    />
    <div
      v-if="loadingModel"
      class="absolute inset-0 flex items-center justify-center"
    >
      <ProgressSpinner class="size-10!" aria-label="Loading robot model" />
    </div>
    <p
      v-else-if="modelError"
      class="absolute bottom-2 left-2 right-2 rounded bg-surface-0/90 p-2 text-sm text-surface-900 dark:bg-surface-900/90 dark:text-surface-0"
      role="status"
    >
      {{ modelError }}
    </p>
  </div>
</template>

<script setup lang="ts">
import * as THREE from "three";
import ProgressSpinner from "primevue/progressspinner";
import {
  computed,
  onBeforeUnmount,
  ref,
  shallowRef,
  onMounted,
  watch,
} from "vue";
import { CarModelRenderer } from "@/features/controller/components/CarModelViewer/CarModelRenderer";
import { electronicsStackMask } from "@/features/controller/components/CarModelViewer/robotModel";
import { useControllerStore } from "@/features/controller/store";
import { useElementSize } from "@/composables/useElementSize";
import { useDistanceStore, useSettingsStore } from "@/features/settings/stores";
import { isNumber } from "@/util/guards";
import type { RobotModelSettings } from "@/features/settings/interface";

const props = defineProps<{
  class?: string;
  zoom?: number | Record<RobotModelSettings["model"], number>;
  rotationY?: number;
  rotationX?: number;
  cameraPosition?: [x: number, y: number, z: number];
}>();

const store = useControllerStore();
const distanceStore = useDistanceStore();
const settingsStore = useSettingsStore();
const loadingModel = ref(true);
const modelError = ref("");
const modelKey = computed(() => {
  if (!settingsStore.loaded) return "";
  const settings = settingsStore.data.robot_model;
  return settings.model === "primitive"
    ? "primitive"
    : `rc_robot:${electronicsStackMask(settings)}`;
});
const viewZoom = computed(() =>
  isNumber(props.zoom)
    ? props.zoom
    : (props.zoom?.[
        modelError.value ? "primitive" : settingsStore.data.robot_model.model
      ] ?? 5),
);

const rootElement = ref<HTMLElement | null>(null);
const parentSize = useElementSize(rootElement);

const carVisualization = shallowRef<CarModelRenderer | null>(null);

onMounted(() => {
  if (!rootElement.value) {
    return;
  }
  carVisualization.value = new CarModelRenderer(rootElement.value, {
    width: parentSize.width,
    height: parentSize.height,
    bodyLength: 2.5,
  });

  carVisualization.value.updateDirection(store.direction);
  carVisualization.value.updatePan(store.camPan);
  carVisualization.value.updateTilt(store.camTilt);
  carVisualization.value.updateDistance(distanceStore.distance);
  carVisualization.value.updateServoDir(store.servoAngle);
  carVisualization.value.updateSpeed(store.speed);
  carVisualization.value.setZoom(viewZoom.value);
  if (props.cameraPosition) {
    carVisualization.value.camera.position.set(...props.cameraPosition);
  }
  carVisualization.value.camera.updateProjectionMatrix();
  if (isNumber(props.rotationY)) {
    carVisualization.value.cameraObject.rotation.y = THREE.MathUtils.degToRad(
      props.rotationY,
    );
  }
  if (isNumber(props.rotationX)) {
    carVisualization.value.cameraObject.rotation.x = THREE.MathUtils.degToRad(
      props.rotationX,
    );
  }
});

watch(
  () => ({ ...parentSize }),
  (newVal) => {
    carVisualization.value?.setSize(newVal.width, newVal.height);
  },
);

watch(
  () => distanceStore.distance,
  (newVal) => {
    carVisualization.value?.updateDistance(newVal);
  },
);

watch(
  () => store.speed,
  (newVal) => {
    carVisualization.value?.updateSpeed(newVal);
  },
);

watch(
  () => store.direction,
  (newVal) => {
    carVisualization.value?.updateDirection(newVal);
  },
);

watch(
  () => store.camPan,
  (newVal) => {
    carVisualization.value?.updatePan(newVal);
  },
);

watch(
  () => store.camTilt,
  (newVal) => {
    carVisualization.value?.updateTilt(newVal);
  },
);

watch(
  () => store.servoAngle,
  (newVal) => {
    carVisualization.value?.updateServoDir(newVal);
  },
);

watch([carVisualization, modelKey], async ([renderer, key], _, onCleanup) => {
  loadingModel.value = true;
  if (!renderer || !key) return;
  let active = true;
  onCleanup(() => {
    active = false;
  });
  modelError.value = "";
  const loaded = await renderer.setModel({ ...settingsStore.data.robot_model });
  if (!active) return;
  loadingModel.value = false;
  if (!loaded)
    modelError.value = "CAD model unavailable. Showing the PiCar-X model.";
});
watch(viewZoom, (zoom) => carVisualization.value?.setZoom(zoom));

onBeforeUnmount(() => {
  carVisualization.value?.dispose();
  carVisualization.value = null;
});
</script>
