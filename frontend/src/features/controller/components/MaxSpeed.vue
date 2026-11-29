<template>
  <InfoItem label="Max Speed:" :value="maxSpeed">
    <template #value="slotProps">
      <span class="relative flex items-center">
        <ButtonIcon
          v-tooltip="'Decrease max speed'"
          :disabled="decDisabled"
          @click="handleDecMaxSpeed"
          class="px-2"
          ><template #icon>&#8722;</template></ButtonIcon
        >
        <ButtonIcon
          v-tooltip="'Increase max speed'"
          class="px-2"
          :disabled="incDisabled"
          @click="handleIncMaxSpeed"
          ><template #icon>&#43;</template></ButtonIcon
        >
        <span class="relative inline-block w-[4ch] text-right tabular-nums"
          >{{ slotProps.value }}
        </span></span
      >
    </template>
  </InfoItem>
</template>

<script setup lang="ts">
import { computed } from "vue";
import InfoItem from "@/ui/InfoItem.vue";
import ButtonIcon from "@/ui/ButtonIcon.vue";
import { useControllerStore } from "@/features/controller/store";

const store = useControllerStore();
const maxSpeed = computed(() => store.maxSpeed);
const decDisabled = computed(() => !store.canDecreaseMaxSpeed);
const incDisabled = computed(() => !store.canIncreaseMaxSpeed);

const handleDecMaxSpeed = () => {
  store.decreaseMaxSpeed();
};

const handleIncMaxSpeed = () => {
  store.increaseMaxSpeed();
};
</script>
