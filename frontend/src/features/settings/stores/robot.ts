import { defineStore } from "pinia";
import { useMessagerStore } from "@/features/messager";
import type { Nullable } from "@/util/ts-helpers";
import { Battery } from "@/features/settings/interface";
import type { JSONSchema } from "@/ui/JsonSchema/interface";
import { robotApi } from "@/api";
import { robotSettingsError } from "@/features/settings/robotErrors";
import type { CalibrationProgress } from "@/features/calibration/progress";
import {
  directManualSettings,
  mappingRequirements,
  mappingSettings,
} from "@/features/autonomy/mappingSetup";

export interface State {
  data: Data;
  loading: boolean;
  config: JSONSchema | null;
  partialData?: Partial<Data>;
  loaded?: boolean;
}

type ServoCalibrationMode = "sum" | "negative";

export interface ServoConfig {
  servo_pin: Nullable<string | number>;
  min_angle: number;
  max_angle: number;
  real_min_angle: number;
  real_max_angle: number;
  min_pulse: number;
  max_pulse: number;
  calibration_offset: Nullable<number>;
  calibration_mode?: Nullable<ServoCalibrationMode>;
  dec_step: number;
  inc_step: number;
  name: Nullable<string>;
  reverse: boolean;
  enabled: boolean;
}

export interface MotorConfig {
  enabled: boolean;
  dir_pin: Nullable<string | number>;
  pwm_pin: Nullable<string | number>;
  max_speed: Nullable<number>;
  name: Nullable<string>;
  calibration_direction: Nullable<number>;
  calibration_speed_offset: Nullable<number>;
  period: Nullable<number>;
  prescaler: Nullable<number>;
}

export interface ServoData {
  cam_pan_servo: ServoConfig;

  cam_tilt_servo: ServoConfig;
  steering_servo: ServoConfig;
}

export type ServoCalibrationData = {
  [P in keyof ServoData]: Pick<ServoConfig, "calibration_offset">;
};

export interface MotorsData {
  motors: MotorConfig[];
}

export interface MotionControlConfig {
  forward_speed_curve: Array<{power_percent: number; speed_mps: number}>;
  reverse_speed_curve: Array<{power_percent: number; speed_mps: number}>;
  enabled: boolean;
  control_frequency_hz: number;
  command_timeout_ms: number;
  max_forward_speed_mps: number | null;
  max_reverse_speed_mps: number | null;
}

export interface AckermannOdometryConfig {
  enabled: boolean;
  wheelbase_m: number | null;
  wheel_radius_m: number | null;
  encoder_ticks_per_revolution: number | null;
  gear_ratio: number;
  max_steering_age_ms: number;
}

export interface StaticTransformConfig {
  x_m: number;
  y_m: number;
  z_m: number;
  roll_rad: number;
  pitch_rad: number;
  yaw_rad: number;
}

export interface LocalizationSensorsConfig {
  lidar: {
    enabled: boolean;
    driver: "rplidar_c1" | "mock";
    port?: string;
    baudrate?: number;
    timeout_s?: number;
    points_per_scan?: number;
    distance_m?: number;
    quality?: number;
    scan_frequency_hz?: number;
    frame_id: string;
    transform: StaticTransformConfig;
    range_min_m: number | null;
    range_max_m: number | null;
    angular_resolution_deg: number;
    min_measurements_per_scan: number;
  };
  imu: {
    enabled: boolean;
    driver: "sh3001" | "lsm6ds33" | "lsm9ds1" | "mock";
    bus?: number;
    address?: number | string;
    frame_id: string;
    transform: StaticTransformConfig;
    sample_frequency_hz: number;
    accelerometer_range_g?: 2 | 4 | 8 | 16;
    gyroscope_range_dps?: 125 | 245 | 250 | 500 | 1000 | 2000;
    output_data_rate_hz?:
      | 13
      | 26
      | 52
      | 104
      | 119
      | 208
      | 238
      | 416
      | 476
      | 833
      | 952
      | 1666;
    acceleration_mps2?: [number, number, number];
    angular_velocity_radps?: [number, number, number];
  };
  encoder: {
    enabled: boolean;
    frame_id: string;
    sample_frequency_hz: number;
    sensors: Array<
      | {
          role: "left_wheel" | "right_wheel" | "rear_axle_average";
          driver: "as5048a";
          bus: number;
          device: number;
          max_speed_hz: number;
          invert_direction: boolean;
          max_sample_gap_ms: number | null;
          max_abs_speed_rps: number | null;
        }
      | {
          role: "left_wheel" | "right_wheel" | "rear_axle_average";
          driver: "as5600l";
          bus: number;
          address: number | string;
          invert_direction: boolean;
          max_sample_gap_ms: number | null;
          max_abs_speed_rps: number | null;
        }
      | {
          role: "left_wheel" | "right_wheel" | "rear_axle_average";
          driver: "gpio_quadrature";
          a_pin: number | string;
          b_pin: number | string;
          decode_mode: "x1" | "x2" | "x4";
          pull_up: boolean;
          active_state: boolean | null;
          invert_direction: boolean;
        }
      | {
          role: "left_wheel" | "right_wheel" | "rear_axle_average";
          driver: "mock";
          initial_ticks: number;
          ticks_per_sample: number;
          invert_direction: boolean;
        }
    >;
  };
  steering:
    | {
        enabled: boolean;
        driver: "as5048a";
        sample_frequency_hz: number;
        center_angle_deg: number;
        invert_direction: boolean;
        wheel_degrees_per_sensor_degree: number;
        calibration_points: Array<{
          sensor_offset_deg: number;
          wheel_angle_rad: number;
        }>;
        bus: number;
        device: number;
        max_speed_hz: number;
      }
    | {
        enabled: boolean;
        driver: "as5600l";
        sample_frequency_hz: number;
        center_angle_deg: number;
        invert_direction: boolean;
        wheel_degrees_per_sensor_degree: number;
        calibration_points: Array<{
          sensor_offset_deg: number;
          wheel_angle_rad: number;
        }>;
        bus: number;
        address: number | string;
      }
    | {
        enabled: boolean;
        driver: "mock";
        sample_frequency_hz: number;
        center_angle_deg: number;
        invert_direction: boolean;
        wheel_degrees_per_sensor_degree: number;
        calibration_points: Array<{
          sensor_offset_deg: number;
          wheel_angle_rad: number;
        }>;
        initial_angle_degrees: number;
        degrees_per_sample: number;
      };
}

interface AuxiliarySensorConfigBase {
  name: string;
  enabled: boolean;
  poll_interval_seconds: number;
}

export type AuxiliarySensorConfig =
  | (AuxiliarySensorConfigBase & {
      driver: "hts221";
      bus: number;
      address: number | string;
      output_data_rate_hz: 1 | 7 | 12.5;
      humidity_average_samples: 4 | 8 | 16 | 32 | 64 | 128 | 256 | 512;
      temperature_average_samples: 2 | 4 | 8 | 16 | 32 | 64 | 128 | 256;
    })
  | (AuxiliarySensorConfigBase & {
      driver: "lps25h";
      bus: number;
      address: number | string;
      output_data_rate_hz: 1 | 7 | 12.5 | 25;
    })
  | (AuxiliarySensorConfigBase & {
      driver: "lis3mdl" | "lsm9ds1_magnetometer";
      bus: number;
      address: number | string;
      magnetic_field_range_gauss: 4 | 8 | 12 | 16;
      output_data_rate_hz: 0.625 | 1.25 | 2.5 | 5 | 10 | 20 | 40 | 80;
      performance_mode: "low" | "medium" | "high" | "ultra_high";
    })
  | (AuxiliarySensorConfigBase & {
      driver: "mock_environmental";
      temperature_c: number | null;
      relative_humidity_percent: number | null;
      pressure_pa: number | null;
    })
  | (AuxiliarySensorConfigBase & {
      driver: "mock_magnetometer";
      magnetic_field_t: [number, number, number];
    });

export interface AuxiliarySensorsConfig {
  sensors: AuxiliarySensorConfig[];
}

export interface LidarSafetyConfig {
  enabled: boolean;
  front_half_angle_deg: number;
  stop_distance_m: number | null;
  slow_distance_m: number | null;
  scan_timeout_ms: number;
  min_obstacle_points: number;
}

export interface LocalMappingConfig {
  enabled: boolean;
  width_m: number;
  height_m: number;
  resolution_m: number;
  max_odometry_age_ms: number;
}

export interface CoherentSimulationConfig {
  enabled: boolean;
  update_frequency_hz: number;
  command_timeout_ms: number;
  initial_x_m: number;
  initial_y_m: number;
  initial_yaw_rad: number;
  world_scenario: "empty_room" | "single_obstacle" | "corridor" | "apartment";
  world_width_m: number;
  world_height_m: number;
  vehicle_radius_m: number;
  lidar_scan_frequency_hz: number;
  lidar_quality: number;
  sensor_imperfections: {
    enabled: boolean;
    random_seed: number;
    encoder_scale_error_percent: number;
    encoder_noise_stddev_ticks: number;
    steering_bias_deg: number;
    steering_noise_stddev_deg: number;
    imu_yaw_rate_bias_radps: number;
    imu_yaw_rate_noise_stddev_radps: number;
    lidar_range_noise_stddev_m: number;
    lidar_dropout_probability: number;
  };
}

export interface PoseEstimationConfig {
  imu_yaw_bias_radps: number;
  occupancy_map_scan_matching: PoseEstimationConfig["simulation_scan_matching"] & {
    occupied_threshold: number;
    min_occupied_cells: number;
    min_overlap_fraction: number;
    ambiguity_distance_m: number;
    ambiguity_heading_deg: number;
    ambiguity_margin_m: number;
  };
  enabled: boolean;
  imu_yaw_rate_weight: number;
  max_imu_age_ms: number;
  max_pose_observation_age_ms: number;
  initial_position_stddev_m: number;
  initial_heading_stddev_rad: number;
  position_process_noise_m_per_meter: number;
  heading_process_noise_rad_per_second: number;
  odometry_heading_noise_fraction: number;
  imu_yaw_rate_stddev_radps: number;
  simulation_scan_matching: {
    enabled: boolean;
    max_pose_age_ms: number;
    search_translation_m: number;
    search_heading_deg: number;
    coarse_translation_step_m: number;
    coarse_heading_step_deg: number;
    refinement_translation_step_m: number;
    refinement_heading_step_deg: number;
    max_scan_points: number;
    min_valid_points: number;
    max_mean_error_m: number;
    max_residual_m: number;
    position_stddev_m: number;
    heading_stddev_deg: number;
  };
}

export type CalibrationData = Partial<ServoCalibrationData> &
  MotorsCalibrationData;

export type MotorsCalibrationData = {
  motors: Pick<MotorConfig, "calibration_direction">[];
};

export interface LEDConfig {
  interval: number | null;
  pin: number | string | null;
  name: string | null;
}
export interface Data extends ServoData, MotorsData {
  calibration_progress?: CalibrationProgress;
  navigation: {
    prefer_forward: boolean;
    forward_search_nodes: number;
    use_body_clearance: boolean;
    body_length_m: number | null;
    body_width_m: number | null;
    rear_overhang_m: number | null;
  };
  schema_version: number;
  motion_control: MotionControlConfig;
  ackermann_odometry: AckermannOdometryConfig;
  localization_sensors: LocalizationSensorsConfig;
  auxiliary_sensors: AuxiliarySensorsConfig;
  lidar_safety: LidarSafetyConfig;
  local_mapping: LocalMappingConfig;
  coherent_simulation: CoherentSimulationConfig;
  pose_estimation: PoseEstimationConfig;
  led: LEDConfig;
  batteries: Battery[];
}

const defaultServo = {
  servo_pin: null,
  min_angle: -30,
  max_angle: 30,
  real_min_angle: -90,
  real_max_angle: 90,
  min_pulse: 500,
  max_pulse: 2500,
  dec_step: -5,
  inc_step: 5,
  calibration_offset: null,
  calibration_mode: null,
  reverse: false,
  name: null,
  enabled: true,
};

const motorDefaults = {
  enabled: true,
  dir_pin: null,
  pwm_pin: null,
  max_speed: null,
  name: null,
  calibration_direction: null,
  calibration_speed_offset: null,
  period: null,
  prescaler: null,
};
const ledDefaults = {
  name: null,
  pin: null,
  interval: null,
};

const startupScopedConfigKeys = [
  "motion_control",
  "navigation",
] as const satisfies readonly (keyof Data)[];

const runtimeOptionalConfigKeys = [
  "ackermann_odometry",
  "lidar_safety",
  "local_mapping",
] as const;

const changesStartupScopedConfig = (data: Partial<Data>, current: Data) => {
  const startupSectionChanged = startupScopedConfigKeys.some(
    (key) =>
      key in data && JSON.stringify(data[key]) !== JSON.stringify(current[key]),
  );
  const steeringChanged =
    data.localization_sensors !== undefined &&
    data.localization_sensors.steering.enabled !==
      current.localization_sensors.steering.enabled;
  const optionalServiceTopologyChanged = runtimeOptionalConfigKeys.some(
    (key) =>
      data[key] !== undefined && data[key].enabled !== current[key].enabled,
  );
  return (
    startupSectionChanged || steeringChanged || optionalServiceTopologyChanged
  );
};

const showSavedMessages = (
  messager: ReturnType<typeof useMessagerStore>,
  restartRequired: boolean,
) => {
  messager.success("Robot configuration saved");
  if (restartRequired) {
    messager.warning(
      "Restart the backend to apply autonomy runtime configuration changes.",
    );
  }
};

const defaultState: State = {
  loading: false,
  loaded: false,
  config: null,
  data: {
    schema_version: 8,
    navigation: {
      prefer_forward: true,
      forward_search_nodes: 3000,
      use_body_clearance: false,
      body_length_m: null,
      body_width_m: null,
      rear_overhang_m: null,
    },
    motion_control: {
      forward_speed_curve: [],
      reverse_speed_curve: [],
      enabled: false,
      control_frequency_hz: 20,
      command_timeout_ms: 250,
      max_forward_speed_mps: null,
      max_reverse_speed_mps: null,
    },
    ackermann_odometry: {
      enabled: false,
      wheelbase_m: null,
      wheel_radius_m: null,
      encoder_ticks_per_revolution: null,
      gear_ratio: 1.0,
      max_steering_age_ms: 250,
    },
    localization_sensors: {
      lidar: {
        enabled: false,
        driver: "rplidar_c1",
        port: "/dev/ttyUSB0",
        baudrate: 460800,
        timeout_s: 1,
        frame_id: "laser",
        transform: {
          x_m: 0,
          y_m: 0,
          z_m: 0,
          roll_rad: 0,
          pitch_rad: 0,
          yaw_rad: 0,
        },
        range_min_m: null,
        range_max_m: null,
        angular_resolution_deg: 1,
        min_measurements_per_scan: 50,
      },
      imu: {
        enabled: false,
        driver: "sh3001",
        bus: 1,
        address: "0x36",
        frame_id: "imu",
        transform: {
          x_m: 0,
          y_m: 0,
          z_m: 0,
          roll_rad: 0,
          pitch_rad: 0,
          yaw_rad: 0,
        },
        sample_frequency_hz: 100,
        accelerometer_range_g: 2,
        gyroscope_range_dps: 2000,
      },
      encoder: {
        enabled: false,
        frame_id: "rear_axle",
        sample_frequency_hz: 100,
        sensors: [],
      },
      steering: {
        enabled: false,
        driver: "as5048a",
        sample_frequency_hz: 100,
        center_angle_deg: 0,
        invert_direction: false,
        wheel_degrees_per_sensor_degree: 1,
        calibration_points: [],
        bus: 0,
        device: 0,
        max_speed_hz: 1000000,
      },
    },
    auxiliary_sensors: {
      sensors: [],
    },
    lidar_safety: {
      enabled: false,
      front_half_angle_deg: 35,
      stop_distance_m: null,
      slow_distance_m: null,
      scan_timeout_ms: 500,
      min_obstacle_points: 2,
    },
    local_mapping: {
      enabled: false,
      width_m: 10,
      height_m: 10,
      resolution_m: 0.05,
      max_odometry_age_ms: 250,
    },
    coherent_simulation: {
      enabled: false,
      update_frequency_hz: 100,
      command_timeout_ms: 250,
      initial_x_m: 0,
      initial_y_m: 0,
      initial_yaw_rad: 0,
      world_scenario: "single_obstacle",
      world_width_m: 6,
      world_height_m: 6,
      vehicle_radius_m: 0.12,
      lidar_scan_frequency_hz: 10,
      lidar_quality: 100,
      sensor_imperfections: {
        enabled: false,
        random_seed: 7,
        encoder_scale_error_percent: 1,
        encoder_noise_stddev_ticks: 0.35,
        steering_bias_deg: 0.75,
        steering_noise_stddev_deg: 0.15,
        imu_yaw_rate_bias_radps: 0.01,
        imu_yaw_rate_noise_stddev_radps: 0.003,
        lidar_range_noise_stddev_m: 0.015,
        lidar_dropout_probability: 0.01,
      },
    },
    pose_estimation: {
      imu_yaw_bias_radps: 0,
      occupancy_map_scan_matching: {
        enabled: false,
        max_pose_age_ms: 200,
        search_translation_m: 0.15,
        search_heading_deg: 8,
        coarse_translation_step_m: 0.05,
        coarse_heading_step_deg: 2,
        refinement_translation_step_m: 0.01,
        refinement_heading_step_deg: 0.5,
        max_scan_points: 48,
        min_valid_points: 16,
        max_mean_error_m: 0.08,
        max_residual_m: 0.5,
        position_stddev_m: 0.03,
        heading_stddev_deg: 1.5,
        occupied_threshold: 65,
        min_occupied_cells: 16,
        min_overlap_fraction: 0.6,
        ambiguity_distance_m: 0.1,
        ambiguity_heading_deg: 3,
        ambiguity_margin_m: 0.003,
      },
      enabled: false,
      imu_yaw_rate_weight: 0.35,
      max_imu_age_ms: 100,
      max_pose_observation_age_ms: 250,
      initial_position_stddev_m: 0.02,
      initial_heading_stddev_rad: 0.035,
      position_process_noise_m_per_meter: 0.02,
      heading_process_noise_rad_per_second: 0.01,
      odometry_heading_noise_fraction: 0.05,
      imu_yaw_rate_stddev_radps: 0.03,
      simulation_scan_matching: {
        enabled: false,
        max_pose_age_ms: 200,
        search_translation_m: 0.15,
        search_heading_deg: 8,
        coarse_translation_step_m: 0.05,
        coarse_heading_step_deg: 2,
        refinement_translation_step_m: 0.01,
        refinement_heading_step_deg: 0.5,
        max_scan_points: 48,
        min_valid_points: 16,
        max_mean_error_m: 0.08,
        max_residual_m: 0.5,
        position_stddev_m: 0.03,
        heading_stddev_deg: 1.5,
      },
    },
    cam_pan_servo: defaultServo,
    cam_tilt_servo: defaultServo,
    steering_servo: defaultServo,
    motors: [{ ...motorDefaults }, { ...motorDefaults }],
    led: ledDefaults,
    batteries: [],
  },
};

export const useStore = defineStore("robot", {
  state: () => ({ ...defaultState }),

  getters: {
    maxSpeed({ data }) {
      const speeds = data.motors
        .filter((motor) => motor.enabled)
        .map((motor) => motor.max_speed || 100);
      return speeds.length ? Math.min(...speeds) : 100;
    },
    calibration({ data }) {
      const { steering_servo, cam_pan_servo, cam_tilt_servo, motors } = data;
      return {
        steering_servo_offset: steering_servo?.calibration_offset,
        cam_pan_servo_offset: cam_pan_servo?.calibration_offset,
        cam_tilt_servo_offset: cam_tilt_servo?.calibration_offset,
        motor_directions: motors.map((motor) => motor.calibration_direction),
      };
    },
  },
  actions: {
    async fetchFieldsConfig() {
      const messager = useMessagerStore();

      try {
        this.loading = true;
        const response = await robotApi.get<JSONSchema>(
          "px/api/settings/json-schema",
        );

        this.config = response;
      } catch (error) {
        messager.handleError(error);
      } finally {
        this.loading = false;
      }
    },
    async fetchData() {
      if (this.loading) {
        return;
      }
      const messager = useMessagerStore();

      try {
        this.loading = true;
        const response = await robotApi.get<Data>("px/api/settings/config");

        this.data = response;
      } catch (error) {
        messager.handleError(error, `Error fetching robot config`);
      } finally {
        this.loading = false;
        this.loaded = true;
      }
    },
    async saveData(data: Data) {
      const messager = useMessagerStore();
      const restartRequired = changesStartupScopedConfig(data, this.data);

      try {
        this.loading = true;
        const response = await robotApi.put<Data>(
          "/px/api/settings/config",
          data,
        );

        this.data = response;
        showSavedMessages(messager, restartRequired);
      } catch (error) {
        messager.error(robotSettingsError(error, this.config), "Robot settings were not saved");
      } finally {
        this.loading = false;
      }
    },
    async enableMapping(data: Data) {
      const missing = mappingRequirements(data);
      if (missing.length) {
        return {
          ok: false,
          error: missing.map((item) => item.title).join(". "),
        } as const;
      }
      return this.saveDriveSettings(mappingSettings(data));
    },
    async enableDirectManualDrive(data: Data) {
      return this.saveDriveSettings(directManualSettings(data));
    },
    async saveDriveSettings(patch: Partial<Data>) {
      try {
        this.loading = true;
        const response = await robotApi.patch<Partial<Data>>(
          "px/api/settings/config",
          patch,
        );
        this.partialData = { ...patch, ...response };
        this.data = { ...this.data, ...this.partialData };
        showSavedMessages(useMessagerStore(), true);
        return { ok: true } as const;
      } catch (error) {
        return { ok: false, error: robotSettingsError(error, this.config) } as const;
      } finally {
        this.loading = false;
      }
    },
    async updatePartialData(data: Partial<Data>) {
      const messager = useMessagerStore();
      const restartRequired = changesStartupScopedConfig(data, this.data);

      try {
        this.loading = true;
        await robotApi.patch<Partial<Data>>("px/api/settings/config", data);
        showSavedMessages(messager, restartRequired);
      } catch (error) {
        messager.error(robotSettingsError(error, this.config), "Robot settings were not saved");
      } finally {
        this.loading = false;
      }
    },
    mergeCalibrationData(payload: Partial<CalibrationData>) {
      const { motors, ...servos } = payload;
      Object.entries(servos).forEach(([key, cal]) => {
        if (!cal) return;
        this.data[key as keyof ServoCalibrationData].calibration_offset =
          cal.calibration_offset;
      });

      let activeIndex = 0;
      this.data.motors.forEach((motor) => {
        if (!motor.enabled) return;
        const calibration = motors?.[activeIndex++];
        if (calibration) {
          motor.calibration_direction = calibration.calibration_direction;
        }
      });
    },
  },
});
