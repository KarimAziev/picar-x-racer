import { defineStore } from "pinia";
import type { GuideKind } from "./guides";

interface MotionDraft {
  levels: number[];
  stopCm: number;
  measuring: boolean;
}

/** Session-only preparation survives closing Settings to reposition the robot. */
export const useCalibrationStore = defineStore("calibration-preparation", {
  state: () => ({
    guide: null as GuideKind | null,
    repositioning: false,
    drafts: {} as Partial<Record<"speed" | "stopping", MotionDraft>>,
  }),
});
