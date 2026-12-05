<template>
  <button
    v-if="tooltip"
    ref="trigger"
    type="button"
    class="inline-flex items-center justify-center w-6 h-6 shrink-0 align-middle rounded-full text-primary cursor-pointer hover:bg-emphasis focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary"
    :aria-label="label"
    :aria-expanded="opened"
    :aria-controls="opened ? helpId : undefined"
    v-tooltip="{ value: tooltip, disabled: opened }"
    @click.stop="popover?.toggle($event)"
  >
    <span aria-hidden="true">?</span>
  </button>
  <Popover
    ref="popover"
    :pt="{ root: { id: helpId, 'aria-label': label } }"
    @show="onShow"
    @hide="onHide"
  >
    <p class="max-w-72 text-sm font-normal whitespace-normal">{{ tooltip }}</p>
  </Popover>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref, useId } from "vue";
import Popover from "primevue/popover";

withDefaults(defineProps<{ tooltip?: string; label?: string }>(), {
  label: "Help",
});
const popover = ref<InstanceType<typeof Popover>>();
const opened = ref(false);
const trigger = ref<HTMLButtonElement>();
const helpId = useId();
const dismissWithEscape = (event: KeyboardEvent) => {
  if (event.key !== "Escape") return;
  event.preventDefault();
  event.stopImmediatePropagation();
  popover.value?.hide();
  trigger.value?.focus();
};
const onShow = () => {
  opened.value = true;
  document.addEventListener("keydown", dismissWithEscape, true);
};
const onHide = () => {
  opened.value = false;
  document.removeEventListener("keydown", dismissWithEscape, true);
};
onBeforeUnmount(onHide);
</script>
