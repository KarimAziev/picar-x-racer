<template>
  <div class="relative size-full min-w-0 overflow-hidden" :class="class">
    <div ref="rootElement" class="absolute inset-0" />
    <p
      v-if="loadingModel || modelError"
      class="absolute bottom-2 left-2 right-2 rounded bg-surface-0/90 p-2 text-sm text-surface-900 dark:bg-surface-900/90 dark:text-surface-0"
      role="status"
    >
      {{ loadingModel ? "Loading CAD model…" : modelError }}
    </p>
  </div>
</template>

<script setup lang="ts">
import * as THREE from "three";
import {
  computed,
  onBeforeUnmount,
  ref,
  shallowRef,
  onMounted,
  watch,
} from "vue";
import { CarModelRenderer } from "@/features/controller/components/CarModelViewer/CarModelRenderer";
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
const loadingModel = ref(false);
const modelError = ref("");
const viewZoom = computed(() =>
  isNumber(props.zoom)
    ? props.zoom
    : (props.zoom?.[
        modelError.value ? "primitive" : settingsStore.data.robot_model.model
      ] ?? 5),
);
let modelRequest = 0;

async function updateModel() {
  const renderer = carVisualization.value;
  if (!renderer) return;
  const request = ++modelRequest;
  loadingModel.value = settingsStore.data.robot_model.model === "rc_robot";
  modelError.value = "";
  const loaded = await renderer.setModel(settingsStore.data.robot_model);
  if (request !== modelRequest) return;
  loadingModel.value = false;
  if (!loaded)
    modelError.value = "CAD model unavailable. Showing the PiCar-X model.";
}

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

  void updateModel();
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

watch(() => settingsStore.data.robot_model, updateModel, { deep: true });
watch(viewZoom, (zoom) => carVisualization.value?.setZoom(zoom));

onBeforeUnmount(() => {
  modelRequest++;
  carVisualization.value?.dispose();
  carVisualization.value = null;
});
</script>
