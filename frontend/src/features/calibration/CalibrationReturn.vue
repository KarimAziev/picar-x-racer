<template>
  <aside
    v-if="calibration.repositioning && !popup.isOpen"
    class="fixed top-4 left-1/2 z-50 w-[min(92vw,440px)] -translate-x-1/2 rounded-xl border border-sky-500 bg-slate-900 p-3 font-sans text-[14px] text-white shadow-lg"
    aria-label="Return to calibration"
  >
    <p>
      Use the driving controls to reposition. Your calibration choices are kept.
    </p>
    <button
      type="button"
      class="mt-2 min-h-11 rounded-lg bg-sky-700 px-4 py-2 font-semibold"
      @click="resume"
    >
      Stop & return to
      {{
        calibration.guide === "stopping" ? "Stopping distance" : "Driving speed"
      }}
    </button>
  </aside>
</template>
<script setup lang="ts">
import { useCalibrationStore } from "./store";
import { usePopupStore } from "@/features/settings/stores";
import { SettingsTab } from "@/features/settings/enums";
import { useControllerStore } from "@/features/controller/store";
const calibration = useCalibrationStore();
const popup = usePopupStore();
const controller = useControllerStore();
function resume() {
  controller.stop();
  popup.tab = SettingsTab.ROBOT;
  popup.robotSection = "guided-calibration";
  popup.isOpen = true;
  calibration.repositioning = false;
}
</script>
