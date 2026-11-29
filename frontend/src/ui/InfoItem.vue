<template>
  <div
    class="flex min-w-0 justify-between items-center gap-2 select-none"
    :class="class"
  >
    <span class="min-w-0 flex-1 truncate font-bold" :title="label">
      <template v-if="$slots.label">
        <slot name="label" :label="label" />
      </template>
      <template v-else> {{ label }}</template>
    </span>
    <span
      class="max-w-[65%] shrink-0 truncate text-right tabular-nums whitespace-nowrap"
      :title="`${value ?? ''}${valueSuffix ?? ''}`"
    >
      <template v-if="$slots.value">
        <slot name="value" :value="value" />
      </template>
      <template v-else> {{ value }}{{ valueSuffix }} </template>
    </span>
    <slot></slot>
  </div>
</template>
<script setup lang="ts">
defineProps<{
  label?: string;
  value?: string | number | null;
  valueSuffix?: string;
  class?: string;
}>();
</script>
