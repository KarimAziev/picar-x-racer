<template>
  <div
    class="flex min-w-0 flex-wrap items-center justify-between gap-x-2 tabular-nums"
    aria-label="Maximum motor power"
  >
    <span class="font-bold">{{ label }}</span>
    <div class="flex w-[144px] shrink-0 items-center justify-between">
      <ButtonIcon
        :title="decreaseHint"
        aria-label="Decrease maximum power"
        type="button"
        :disabled="decDisabled"
        @click="handleDecMaxSpeed"
        class="min-h-[44px] min-w-[44px] disabled:opacity-40"
        ><template #icon>&#8722;</template></ButtonIcon
      >
      <strong class="w-[5ch] text-center">{{
        maxSpeed === null ? "—" : `${maxSpeed}%`
      }}</strong>
      <ButtonIcon
        :title="increaseHint"
        aria-label="Increase maximum power"
        type="button"
        :disabled="incDisabled"
        @click="handleIncMaxSpeed"
        class="min-h-[44px] min-w-[44px] disabled:opacity-40"
        ><template #icon>&#43;</template></ButtonIcon
      >
    </div>
  </div>
</template>
<script setup lang="ts">
import { computed } from "vue";
import { useSettingsStore } from "@/features/settings/stores";
import ButtonIcon from "@/ui/ButtonIcon.vue";
import { useControllerStore } from "@/features/controller/store";

withDefaults(defineProps<{ label?: string }>(), { label: "Power limit:" });
const store = useControllerStore();
const settings = useSettingsStore();
const hint = (
  action: "decreaseMaxSpeed" | "increaseMaxSpeed",
  label: string,
) => {
  const keys = settings.data.keybindings?.[action] ?? [];
  return keys.length ? `${label} (${keys.join(", ")})` : label;
};
const decreaseHint = computed(() =>
  hint("decreaseMaxSpeed", "Decrease maximum power"),
);
const increaseHint = computed(() =>
  hint("increaseMaxSpeed", "Increase maximum power"),
);
const maxSpeed = computed(() =>
  store.model?.connected && store.speedLevels.length ? store.maxSpeed : null,
);
const decDisabled = computed(
  () => !store.model?.connected || !store.canDecreaseMaxSpeed,
);
const incDisabled = computed(
  () => !store.model?.connected || !store.canIncreaseMaxSpeed,
);

const handleDecMaxSpeed = () => {
  store.decreaseMaxSpeed();
};

const handleIncMaxSpeed = () => {
  store.increaseMaxSpeed();
};
</script>
