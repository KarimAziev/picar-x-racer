<template>
  <VideoBox />
  <GaugesBlock class="gauges">
    <ToggleableView setting="general.robot_3d_view" v-if="!isMobile">
      <div
        class="relative h-52 w-72 shrink-0 lg:h-64 lg:w-80"
        aria-label="Live robot model"
      >
        <CarModelViewer
          :zoom="{ primitive: 7, rc_robot: 13 }"
          :rotationY="140"
          :rotationX="-15"
        />
      </div>
    </ToggleableView>
  </GaugesBlock>
</template>
<script setup lang="ts">
import { defineAsyncComponent, inject } from "vue";
import GaugesBlock from "@/features/controller/components/GaugesBlock.vue";
import ToggleableView from "@/ui/ToggleableView.vue";
import type { Ref } from "vue";

const isMobile = inject<Ref<boolean, boolean>>("isMobile");

const CarModelViewer = defineAsyncComponent({
  loader: () =>
    import("@/features/controller/components/CarModelViewer/CarModelViewer.vue"),
});

const VideoBox = defineAsyncComponent({
  loader: () => import("@/features/controller/components/VideoBox.vue"),
});
</script>
