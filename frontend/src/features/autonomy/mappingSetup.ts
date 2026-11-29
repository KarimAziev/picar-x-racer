import type { Data } from "@/features/settings/stores/robot";
import { isNumber } from "@/util/guards";
import { guideProgress } from "@/features/calibration/progress";

export function mappingRequirements(data: Data) {
  const positive = (value: number | null) =>
    isNumber(value) && Number.isFinite(value) && value > 0;
  return [
    {
      title: "Measure driving speed",
      section: "guided-calibration",
      ready:
        positive(data.motion_control.max_forward_speed_mps) &&
        positive(data.motion_control.max_reverse_speed_mps),
    },
    {
      title: "Measure axle spacing and encoder distance",
      section: "guided-calibration",
      ready:
        positive(data.ackermann_odometry.wheelbase_m) &&
        positive(data.ackermann_odometry.wheel_radius_m) &&
        positive(data.ackermann_odometry.encoder_ticks_per_revolution),
    },
    {
      title: "Configure LiDAR range",
      section: "localization_sensors",
      ready:
        positive(data.localization_sensors.lidar.range_max_m) &&
        isNumber(data.localization_sensors.lidar.range_min_m),
    },
    {
      title: "Connect drive encoders",
      section: "localization_sensors",
      ready:
        data.coherent_simulation.enabled ||
        data.localization_sensors.encoder.sensors.length > 0,
    },
  ].filter((item) => !item.ready);
}

export function mappingSettings(data: Data): Partial<Data> {
  return {
    ...(data.coherent_simulation.enabled
      ? { coherent_simulation: { ...data.coherent_simulation } }
      : {}),
    motion_control: { ...data.motion_control, enabled: true },
    ackermann_odometry: { ...data.ackermann_odometry, enabled: true },
    local_mapping: { ...data.local_mapping, enabled: true },
    lidar_safety: {
      ...data.lidar_safety,
      enabled:
        data.lidar_safety.enabled ||
        guideProgress(data, "stopping").state === "complete",
    },
    localization_sensors: {
      ...data.localization_sensors,
      lidar: { ...data.localization_sensors.lidar, enabled: true },
      encoder: {
        ...data.localization_sensors.encoder,
        enabled:
          !data.coherent_simulation.enabled ||
          data.localization_sensors.encoder.enabled,
      },
    },
  };
}

export function directManualSettings(data: Data): Partial<Data> {
  return {
    motion_control: { ...data.motion_control, enabled: false },
    ackermann_odometry: { ...data.ackermann_odometry, enabled: false },
    local_mapping: { ...data.local_mapping, enabled: false },
    lidar_safety: { ...data.lidar_safety, enabled: false },
    coherent_simulation: { ...data.coherent_simulation, enabled: false },
    pose_estimation: {
      ...data.pose_estimation,
      enabled: false,
      simulation_scan_matching: {
        ...data.pose_estimation.simulation_scan_matching,
        enabled: false,
      },
      occupancy_map_scan_matching: {
        ...data.pose_estimation.occupancy_map_scan_matching,
        enabled: false,
      },
    },
  };
}
