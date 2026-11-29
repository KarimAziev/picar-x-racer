"""Resolve the service instances currently owned by the running robot."""

from typing import Optional
from fastapi import HTTPException
from starlette.requests import HTTPConnection
from app.api.robot_runtime import RobotRuntime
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
    SteeringFeedbackService,
)


def get_runtime(connection: HTTPConnection) -> RobotRuntime:
    runtime = getattr(connection.app.state, "robot_runtime", None)
    if not isinstance(runtime, RobotRuntime):
        raise HTTPException(503, "Robot services are not ready")
    if runtime.applying:
        raise HTTPException(409, "Robot settings are being applied")
    if runtime.error:
        raise HTTPException(503, runtime.error)
    return runtime


def get_motion_control_service(
    connection: HTTPConnection,
) -> Optional[MotionControlService]:
    return get_runtime(connection).services.motion


def get_steering_feedback_service(
    connection: HTTPConnection,
) -> Optional[SteeringFeedbackService]:
    return get_runtime(connection).services.steering


def get_odometry_service(
    connection: HTTPConnection,
) -> Optional[AckermannOdometryService]:
    return get_runtime(connection).services.odometry


def get_localization_sensor_service(
    connection: HTTPConnection,
) -> LocalizationSensorService:
    return get_runtime(connection).services.sensors


def get_lidar_safety_service(
    connection: HTTPConnection,
) -> Optional[LidarSafetyService]:
    return get_runtime(connection).services.safety


def get_local_mapping_service(
    connection: HTTPConnection,
) -> Optional[LocalMappingService]:
    return get_runtime(connection).services.mapping


def get_navigation_planning_service(
    connection: HTTPConnection,
) -> NavigationPlanningService:
    return get_runtime(connection).services.planning


def get_navigation_execution_service(
    connection: HTTPConnection,
) -> Optional[NavigationExecutionService]:
    return get_runtime(connection).services.execution


def get_navigation_mission_service(
    connection: HTTPConnection,
) -> NavigationMissionService:
    return get_runtime(connection).services.mission


def get_relative_motion_service(
    connection: HTTPConnection,
) -> Optional[RelativeMotionService]:
    return get_runtime(connection).services.relative


def get_coherent_simulation_supervisor(
    connection: HTTPConnection,
) -> CoherentSimulationSupervisor:
    return get_runtime(connection).services.simulation


def get_pose_estimator_supervisor(
    connection: HTTPConnection,
) -> PoseEstimatorSupervisor:
    return get_runtime(connection).services.pose


def get_known_world_scan_matcher_supervisor(
    connection: HTTPConnection,
) -> KnownWorldScanMatcherSupervisor:
    return get_runtime(connection).services.scan_matching
