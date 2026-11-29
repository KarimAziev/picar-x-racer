<template>
  <div
    :class="[
      'absolute flex flex-col right-0 bottom-0 gap-x-1.5',
      isMobile
        ? 'items-start top-10 left-2 w-[40%] sm:w-[150px] md:w-[200px] lg:w-[220px]'
        : 'w-[300px] max-w-full max-h-full items-end overflow-y-auto overflow-x-hidden',
    ]"
  >
    <slot></slot>
    <ToggleableView v-if="isMobile" setting="general.text_to_speech_input">
      <TextToSpeechInput />
    </ToggleableView>
    <ToggleableView setting="general.text_info_view">
      <TextInfo />
    </ToggleableView>
    <ToggleableView setting="general.speedometer_view" v-if="!isMobile">
      <Speedometer />
    </ToggleableView>
    <MessageListContainer
      v-if="isMobile"
      class="max-h-[50px] overflow-y-scroll text-xs sm:max-h-[80px]"
    />
  </div>
</template>
<script setup lang="ts">
import { defineAsyncComponent, inject } from "vue";
import ToggleableView from "@/ui/ToggleableView.vue";
import MessageListContainer from "@/features/messager/components/MessageListContainer.vue";
import type { Ref } from "vue";

const isMobile = inject<Ref<boolean, boolean>>("isMobile");

const TextToSpeechInput = defineAsyncComponent({
  loader: () => import("@/ui/tts/TextToSpeechInput.vue"),
});
const TextInfo = defineAsyncComponent({
  loader: () => import("@/features/controller/components/TextInfo.vue"),
});

const Speedometer = defineAsyncComponent({
  loader: () => import("@/features/controller/components/Speedometer.vue"),
});
</script>
