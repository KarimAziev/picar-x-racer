<template>
  <div class="flex flex-col gap-4">
    <SelectField
      field="robot-model"
      inputClassName="w-full! max-w-none!"
      label="Robot model"
      aria-label="Robot model"
      v-model="store.data.robot_model.model"
      :options="modelOptions"
      :filter="false"
    />
    <p class="text-sm text-muted-color">
      Choose the model displayed in the controller. Use Save to keep your
      selection.
    </p>
    <template v-if="store.data.robot_model.model === 'rc_robot'">
      <p class="text-sm text-muted-color">
        CAD assembly with live steering, wheel rotation, camera motion, and
        distance visualization. Choose the boards fitted to your robot.
      </p>
      <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <ToggleSwitchField
          v-for="hat in hats"
          :key="hat.field"
          :field="hat.field"
          :label="hat.label"
          :aria-label="hat.label"
          layout="row-reverse"
          fieldClassName="gap-2.5 items-center justify-end"
          v-model="store.data.robot_model[hat.field]"
        />
      </div>
    </template>
    <p v-else class="text-sm text-muted-color">
      PiCar-X model with live steering, wheel rotation, and camera motion.
    </p>
    <div class="h-64 w-full sm:h-80" aria-label="Selected robot model preview">
      <CarModelViewer
        :zoom="{ primitive: 9, rc_robot: 15 }"
        :rotationY="140"
        :rotationX="-15"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { useSettingsStore } from "@/features/settings/stores";
import type { RobotModelSettings } from "@/features/settings/interface";
import SelectField from "@/ui/SelectField.vue";
import ToggleSwitchField from "@/ui/ToggleSwitchField.vue";
import CarModelViewer from "@/features/controller/components/CarModelViewer/CarModelViewer.vue";

const store = useSettingsStore();
const modelOptions = [
  { label: "PiCar-X (primitive)", value: "primitive" },
  { label: "RC robot (CAD assembly)", value: "rc_robot" },
];
const hats: {
  field: Exclude<keyof RobotModelSettings, "model">;
  label: string;
}[] = [
  { field: "ai_hat", label: "AI HAT" },
  { field: "servo_driver_hat", label: "Servo driver HAT" },
  { field: "motor_driver_hat", label: "Motor driver HAT" },
  { field: "gpio_expansion_board", label: "GPIO expansion board" },
];
</script>
