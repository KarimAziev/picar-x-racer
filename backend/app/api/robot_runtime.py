"""Apply robot settings to the running service graph before acknowledging them."""

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Optional, ParamSpec, Protocol, TypeVar

from app.api import robot_deps
from app.exceptions.settings import InvalidSettings
from app.schemas.robot.config import HardwareConfig, PartialHardwareConfig
from app.schemas.autonomy import SensorName
from app.schemas.robot.calibration_progress import CalibrationStep
from app.services.control.calibration_progress import calibration_snapshot
from app.services.control.car_service import CarService
from app.services.control.settings_service import SettingsService
from app.services.autonomy import (
    AckermannOdometryService,
    CoherentSimulationSupervisor,
    KnownWorldScanMatcherSupervisor,
    LidarSafetyService,
    LocalMappingService,
    LocalizationSensorService,
    MotionControlService,
    NavigationExecutionService,
    NavigationMissionService,
    NavigationPlanningService,
    PoseEstimatorSupervisor,
    RelativeMotionService,
    RobotMode,
    SelectableDriveHardware,
    SteeringFeedbackService,
    TopicBus,
)
from app.services.autonomy.calibration import GuidedCalibrationService
from app.services.autonomy.saved_maps import SavedMapStore
from app.services.autonomy.topic_bus import Topic
from app.services.autonomy.topics import (
    LOCAL_MAP,
    ODOMETRY,
    LOCALIZATION_POSE,
    POSE_OBSERVATION,
    LIDAR_SCAN,
    IMU_DATA,
    ENCODER_STATE,
    STEERING_POSITION,
    STEERING_STATE,
    SIMULATION_STATE,
    SAFETY_STATE,
    MOTION_COMMANDED,
)
from robot_hat import SMBusManager


P = ParamSpec("P")
R = TypeVar("R")


async def complete_in_thread(
    function: Callable[P, R], *args: P.args, **kwargs: P.kwargs
) -> R:
    """Finish a hardware or file operation before cancellation triggers rollback."""
    task = asyncio.create_task(asyncio.to_thread(function, *args, **kwargs))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        await task
        raise


class Stoppable(Protocol):
    async def stop(self) -> None: ...


@dataclass
class RuntimeServices:
    motion: Optional[MotionControlService]
    steering: Optional[SteeringFeedbackService]
    odometry: Optional[AckermannOdometryService]
    sensors: LocalizationSensorService
    safety: Optional[LidarSafetyService]
    mapping: Optional[LocalMappingService]
    planning: NavigationPlanningService
    execution: Optional[NavigationExecutionService]
    mission: NavigationMissionService
    relative: Optional[RelativeMotionService]
    simulation: CoherentSimulationSupervisor
    pose: PoseEstimatorSupervisor
    scan_matching: KnownWorldScanMatcherSupervisor

    def stop_order(self) -> tuple[Optional[Stoppable], ...]:
        return (
            self.mission,
            self.execution,
            self.relative,
            self.motion,
            self.safety,
            self.mapping,
            self.scan_matching,
            self.pose,
            self.simulation,
            self.odometry,
            self.steering,
            self.sensors,
        )


class RobotRuntime:
    def __init__(
        self,
        services: RuntimeServices,
        robot: CarService,
        settings: SettingsService,
        guided: GuidedCalibrationService,
        bus: TopicBus,
        smbus: SMBusManager,
        drive: SelectableDriveHardware,
        maps: SavedMapStore,
    ) -> None:
        self.services = services
        self.robot, self.settings, self.guided = robot, settings, guided
        self.bus, self.smbus, self.drive, self.maps = bus, smbus, drive, maps
        self.applied = settings.saved_settings.model_copy(deep=True)
        self.applying = False
        self.error: Optional[str] = None
        self._lock = asyncio.Lock()
        self._motion_generation = (
            services.motion.mode_generation if services.motion else 0
        )

    def _build(self, config: HardwareConfig) -> RuntimeServices:
        previous, old = self.applied, self.services
        simulation_changed = (
            previous.coherent_simulation != config.coherent_simulation
            or (
                (
                    previous.coherent_simulation.enabled
                    or config.coherent_simulation.enabled
                )
                and (
                    previous.navigation != config.navigation
                    or previous.localization_sensors.lidar
                    != config.localization_sensors.lidar
                )
            )
        )
        steering_changed = (
            previous.localization_sensors.steering
            != config.localization_sensors.steering
            or previous.coherent_simulation.enabled
            != config.coherent_simulation.enabled
        )
        odometry_changed = (
            previous.ackermann_odometry != config.ackermann_odometry
            or previous.localization_sensors.encoder
            != config.localization_sensors.encoder
            or steering_changed
            or simulation_changed
        )
        pose_changed = (
            previous.pose_estimation.model_dump(
                exclude={"simulation_scan_matching", "occupancy_map_scan_matching"}
            )
            != config.pose_estimation.model_dump(
                exclude={"simulation_scan_matching", "occupancy_map_scan_matching"}
            )
            or odometry_changed
            or previous.localization_sensors.imu != config.localization_sensors.imu
        )
        mapping_changed = (
            previous.local_mapping != config.local_mapping
            or odometry_changed
            or pose_changed
            or previous.localization_sensors.lidar != config.localization_sensors.lidar
        )
        steering = (
            robot_deps.build_steering_feedback_service(
                config, self.smbus, topic_bus=self.bus
            )
            if steering_changed
            else old.steering
        )
        motion = robot_deps.build_motion_control_service(
            config, self.drive, self.bus, steering
        )
        planning = robot_deps.build_navigation_planning_service(config, self.bus)
        execution = robot_deps.build_navigation_execution_service(
            config, self.bus, motion, planning
        )
        sensors = old.sensors
        if (
            previous.localization_sensors != config.localization_sensors
            or simulation_changed
        ):
            sensors = robot_deps.build_localization_sensor_service(
                config, self.bus, self.smbus
            )
            if not simulation_changed:
                names: tuple[SensorName, ...] = ("lidar", "imu", "encoder")
                sensors.retain_publishers_from(
                    old.sensors,
                    [
                        name
                        for name in names
                        if getattr(previous.localization_sensors, name)
                        == getattr(config.localization_sensors, name)
                    ],
                )
        return RuntimeServices(
            motion=motion,
            steering=steering,
            odometry=(
                robot_deps.build_odometry_service(config, self.bus)
                if odometry_changed
                else old.odometry
            ),
            sensors=sensors,
            safety=robot_deps.build_lidar_safety_service(config, self.bus, motion),
            mapping=(
                robot_deps.build_local_mapping_service(config, self.bus)
                if mapping_changed
                else old.mapping
            ),
            planning=planning,
            execution=execution,
            mission=NavigationMissionService(self.bus, planning, execution),
            relative=robot_deps.build_relative_motion_service(config, self.bus, motion),
            simulation=(
                robot_deps.build_coherent_simulation_supervisor(config, self.bus)
                if simulation_changed
                or odometry_changed
                or previous.navigation != config.navigation
                or (
                    (
                        previous.coherent_simulation.enabled
                        or config.coherent_simulation.enabled
                    )
                    and previous.localization_sensors.lidar
                    != config.localization_sensors.lidar
                )
                else old.simulation
            ),
            pose=(
                robot_deps.build_pose_estimator_supervisor(config, self.bus)
                if pose_changed
                else old.pose
            ),
            scan_matching=(
                robot_deps.build_known_world_scan_matcher_supervisor(config, self.bus)
                if previous.pose_estimation != config.pose_estimation
                or mapping_changed
                or simulation_changed
                else old.scan_matching
            ),
        )

    @staticmethod
    async def _stop_changed(
        services: RuntimeServices, retained: Optional[RuntimeServices] = None
    ) -> None:
        keep = retained.stop_order() if retained else ()
        errors: list[Exception] = []
        for service in services.stop_order():
            if service is not None and not any(service is item for item in keep):
                try:
                    if service is services.sensors and retained is not None:
                        await services.sensors.stop_replaced_by(retained.sensors)
                    else:
                        await service.stop()
                except Exception as error:
                    errors.append(error)
        if errors:
            raise RuntimeError(
                "Unable to stop robot services: " + "; ".join(map(str, errors))
            ) from errors[0]

    async def _start_changed(
        self,
        services: RuntimeServices,
        previous: RuntimeServices,
        config: HardwareConfig,
    ) -> None:
        if (
            services.steering is not None
            and services.steering is not previous.steering
            and not config.coherent_simulation.enabled
        ):
            await services.steering.start()
        if services.odometry is not None and services.odometry is not previous.odometry:
            services.odometry.start()
        if services.pose is not previous.pose:
            await services.pose.start()
        if services.scan_matching is not previous.scan_matching:
            await services.scan_matching.start()
        if services.safety is not None and services.safety is not previous.safety:
            services.safety.start()
        if services.mapping is not None and services.mapping is not previous.mapping:
            services.mapping.start()
        if services.sensors is not previous.sensors:
            await services.sensors.start()
            failures = [
                status.error or f"{status.sensor} did not start"
                for status in services.sensors.status.sensors
                if status.enabled and (status.error or not status.running)
            ]
            if failures:
                raise RuntimeError("; ".join(failures))
        if services.motion is not None and services.motion is not previous.motion:
            if services.motion.mode not in {RobotMode.ESTOP, RobotMode.FAULT}:
                await services.motion.set_mode(RobotMode.DISARMED)
            services.motion.start()
        if services.simulation is not previous.simulation:
            await services.simulation.start()

    async def merge(
        self,
        changes: PartialHardwareConfig,
        *,
        calibration_step: Optional[CalibrationStep] = None,
        expected: Optional[HardwareConfig] = None,
    ) -> PartialHardwareConfig:
        async with self._lock:
            if expected is not None and self.settings.saved_settings != expected:
                raise InvalidSettings(
                    "Robot settings changed. Review the measurements again."
                )
            candidate = self.settings.build_merged_settings(changes)
            if calibration_step is not None:
                candidate.calibration_progress[calibration_step] = calibration_snapshot(
                    candidate, calibration_step
                )
            await self._apply(candidate)
            keys = set(changes.model_fields_set)
            if calibration_step is not None:
                keys.add("calibration_progress")
            return PartialHardwareConfig.model_validate(
                candidate.model_dump(mode="json", include=keys)
            )

    async def save(self, candidate: HardwareConfig) -> HardwareConfig:
        async with self._lock:
            # Full updates pass through the same validation as partial updates.
            validated = self.settings.build_merged_settings(
                PartialHardwareConfig.model_validate(candidate.model_dump())
            )
            await self._apply(validated)
            return validated

    async def _apply(self, candidate: HardwareConfig) -> None:
        if self.error:
            raise InvalidSettings(self.error)
        if self.robot.px.calibration_active:
            raise InvalidSettings(
                "Finish or cancel the active calibration before applying settings."
            )
        old, previous = self.services, self.applied
        if candidate == previous:
            return
        if old.motion is not None and old.motion.mode in {
            RobotMode.ESTOP,
            RobotMode.FAULT,
        }:
            raise InvalidSettings(
                "Clear the emergency stop or drive fault before applying settings."
            )
        self.applying = self.robot.settings_applying = self.guided.settings_applying = (
            True
        )
        self.robot.settings_interrupted = False
        replacement: Optional[RuntimeServices] = None
        persisted = False
        hardware_staged = False
        retained_messages: list[tuple[Topic[Any], Any]] = []
        try:
            # Construction is side-effect-free; devices are opened by start().
            replacement = self._build(candidate)
            await self.robot.stop_for_settings()
            await self.robot.stop_servo_tuning()
            if old.motion is not None:
                await old.motion.set_mode(RobotMode.DISARMED)
                old.motion.settings_paused = True
            if (
                old.mapping is not None
                and replacement.mapping is not old.mapping
                and old.mapping.status.has_map
            ):
                old.mapping.pause_session()
                grid = self.bus.latest(LOCAL_MAP)
                if grid is None:
                    raise InvalidSettings("The current map is unavailable for saving.")
                name = "Settings change " + datetime.now(timezone.utc).strftime(
                    "%Y-%m-%d %H:%M:%S UTC"
                )
                await complete_in_thread(self.maps.save, name, grid, None)
            await self._stop_changed(old, replacement)
            topics: list[Topic[Any]] = [SAFETY_STATE, MOTION_COMMANDED]
            if replacement.odometry is not old.odometry:
                topics.extend([ODOMETRY, STEERING_STATE, ENCODER_STATE])
            if replacement.pose is not old.pose:
                topics.extend([LOCALIZATION_POSE, POSE_OBSERVATION])
            if replacement.sensors is not old.sensors:
                for name, topic in (
                    ("lidar", LIDAR_SCAN),
                    ("imu", IMU_DATA),
                    ("encoder", ENCODER_STATE),
                ):
                    if (
                        previous.coherent_simulation != candidate.coherent_simulation
                        or getattr(previous.localization_sensors, name)
                        != getattr(candidate.localization_sensors, name)
                    ):
                        topics.append(topic)
            if replacement.steering is not old.steering:
                topics.append(STEERING_POSITION)
            if replacement.mapping is not old.mapping:
                topics.append(LOCAL_MAP)
            if replacement.simulation is not old.simulation:
                topics.append(SIMULATION_STATE)
            for topic in dict.fromkeys(topics):
                retained_messages.append((topic, self.bus.latest(topic)))
                self.bus.clear_latest(topic)
            self._motion_generation = (
                max(
                    self._motion_generation,
                    old.motion.mode_generation if old.motion else 0,
                )
                + 1
            )
            if replacement.motion is not None:
                replacement.motion.invalidate_intents(self._motion_generation)

            hardware_staged = any(
                getattr(candidate, name) != getattr(self.robot.px.config, name)
                for name in SettingsService._PICARX_CONFIG_FIELDS
            )
            await complete_in_thread(self.settings.activate_hardware, candidate)
            await complete_in_thread(
                self.drive.set_simulation_enabled, candidate.coherent_simulation.enabled
            )
            await self._start_changed(replacement, old, candidate)
            if (
                replacement.mapping is not None
                and replacement.mapping is not old.mapping
            ):
                replacement.mapping.reset_session()
            if self.robot.settings_interrupted:
                raise InvalidSettings(
                    "Settings application was interrupted by a stop command."
                )
            persisted = True
            await complete_in_thread(self.settings.persist_applied, candidate)
            self.services, self.applied = replacement, candidate.model_copy(deep=True)
            self.robot.motion_control_service = replacement.motion
            self.guided.motion = replacement.motion
            self.robot.refresh_config(candidate.model_dump(mode="json"))
        except BaseException as error:
            self.services, self.applied = old, previous
            self.robot.motion_control_service = old.motion
            self.guided.motion = old.motion
            try:
                if replacement is not None:
                    await self._stop_changed(replacement, old)
                await complete_in_thread(
                    self.settings.activate_hardware, previous, force=hardware_staged
                )
                await complete_in_thread(
                    self.drive.set_simulation_enabled,
                    previous.coherent_simulation.enabled,
                )
                for topic, message in retained_messages:
                    self.bus.clear_latest(topic)
                    if message is not None:
                        self.bus.publish(topic, message)
                if old.motion is not None:
                    old.motion.settings_paused = False
                if replacement is not None:
                    await self._start_changed(old, replacement, previous)
                if persisted:
                    await complete_in_thread(self.settings.persist_applied, previous)
                self.robot.refresh_config(previous.model_dump(mode="json"))
            except BaseException as restore_error:
                self.error = f"Settings could not be restored. Robot control is stopped: {restore_error}"
                self.robot.settings_error = self.error
                await self._stop_changed(old)
                raise InvalidSettings(self.error) from error
            if isinstance(error, asyncio.CancelledError):
                raise
            raise InvalidSettings(f"Settings were not applied: {error}") from error
        finally:
            self.applying = self.guided.settings_applying = False
            self.robot.settings_applying = self.error is not None
        await self.robot.broadcast()

    async def stop(self) -> None:
        async with self._lock:
            self.robot.settings_applying = True
            await self._stop_changed(self.services)
