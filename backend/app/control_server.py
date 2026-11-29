"""
The application provides robot-controlling functionality, including:

- WebSockets for controlling and calibration of the robot
- Ultrasonic distance measurement
- Battery monitoring

"""

import asyncio
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, AsyncGenerator, Optional, cast

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.control import api_router, tags_metadata
from app.core.px_logger import Logger
from app.services.sensors.battery_service import BatteryService
from app.services.autonomy.calibration import GuidedCalibrationService
from app.services.sensors.auxiliary_sensor_service import AuxiliarySensorService

if TYPE_CHECKING:
    from robot_hat.i2c.smbus_manager import SMBusManager
    from app.services.autonomy.recording import AutonomyRecorder

    from app.managers.file_management.json_data_manager import JsonDataManager
    from app.services.connection_service import ConnectionService
    from app.services.autonomy.motion_control_service import MotionControlService
    from app.services.autonomy.steering_feedback import SteeringFeedbackService
    from app.services.autonomy.odometry import AckermannOdometryService
    from app.services.autonomy.pose_estimation import PoseEstimatorSupervisor
    from app.services.autonomy.scan_matching import KnownWorldScanMatcherSupervisor
    from app.services.autonomy.topic_bus import TopicBus
    from app.services.autonomy.sensor_publishers import LocalizationSensorService
    from app.services.autonomy.lidar_safety import LidarSafetyService
    from app.services.autonomy.local_mapping import LocalMappingService
    from app.services.autonomy.relative_motion import RelativeMotionService
    from app.services.autonomy.navigation_execution import NavigationExecutionService
    from app.services.autonomy.navigation_mission import NavigationMissionService
    from app.services.autonomy.simulation import CoherentSimulationSupervisor
    from app.services.control.car_service import CarService
    from app.services.sensors.distance_service import DistanceService
    from app.services.sensors.led_service import LEDService
    from app.services.sensors.speed_estimator import SpeedEstimator

Logger.setup_from_env()


logger = Logger(name=__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    guided_calibration_service: Optional[GuidedCalibrationService] = None
    autonomy_recorder: Optional["AutonomyRecorder"] = None
    connection_service: Optional["ConnectionService"] = None
    robot_service: Optional["CarService"] = None
    distance_service: Optional["DistanceService"] = None
    settings_service: Optional["JsonDataManager"] = None
    led_service: Optional["LEDService"] = None
    speed_estimator: Optional["SpeedEstimator"] = None
    config_manager: Optional["JsonDataManager"] = None
    smbus_manager: Optional["SMBusManager"] = None
    battery_service: Optional["BatteryService"] = None
    auxiliary_sensor_service: Optional["AuxiliarySensorService"] = None
    motion_control_service: Optional["MotionControlService"] = None
    steering_feedback_service: Optional["SteeringFeedbackService"] = None
    topic_bus: Optional["TopicBus"] = None
    odometry_service: Optional["AckermannOdometryService"] = None
    localization_sensor_service: Optional["LocalizationSensorService"] = None
    lidar_safety_service: Optional["LidarSafetyService"] = None
    local_mapping_service: Optional["LocalMappingService"] = None
    relative_motion_service: Optional["RelativeMotionService"] = None
    navigation_execution_service: Optional["NavigationExecutionService"] = None
    navigation_mission_service: Optional["NavigationMissionService"] = None
    coherent_simulation_supervisor: Optional["CoherentSimulationSupervisor"] = None
    pose_estimator_supervisor: Optional["PoseEstimatorSupervisor"] = None
    known_world_scan_matcher_supervisor: Optional["KnownWorldScanMatcherSupervisor"] = (
        None
    )
    try:

        from app.api import robot_deps
        from app.util.solve_lifespan import solve_lifespan

        lifespan_deps = solve_lifespan(robot_deps.get_lifespan_dependencies)
        async with lifespan_deps(app) as deps:
            guided_calibration_service = deps.get("guided_calibration_service")
            app.state.guided_calibration_service = guided_calibration_service
            autonomy_recorder = deps.get("autonomy_recorder")
            connection_service = deps.get("connection_service")
            robot_service = deps.get("robot_service")
            settings_service = deps.get("settings_service")
            distance_service = deps.get("distance_service")
            led_service = deps.get("led_service")
            speed_estimator = deps.get("speed_estimator")
            config_manager = deps.get("config_manager")
            smbus_manager = deps.get("smbus_manager")
            motion_control_service = deps.get("motion_control_service")
            steering_feedback_service = deps.get("steering_feedback_service")
            topic_bus = deps.get("topic_bus")
            odometry_service = deps.get("odometry_service")
            localization_sensor_service = deps.get("localization_sensor_service")
            lidar_safety_service = deps.get("lidar_safety_service")
            local_mapping_service = deps.get("local_mapping_service")
            relative_motion_service = deps.get("relative_motion_service")
            navigation_execution_service = deps.get("navigation_execution_service")
            navigation_mission_service = deps.get("navigation_mission_service")
            coherent_simulation_supervisor = deps.get("coherent_simulation_supervisor")
            pose_estimator_supervisor = deps.get("pose_estimator_supervisor")
            known_world_scan_matcher_supervisor = deps.get(
                "known_world_scan_matcher_supervisor"
            )

        app_loop = asyncio.get_running_loop()

        battery_service = BatteryService(
            connection_manager=connection_service,
            config_manager=config_manager,
            smbus_manager=smbus_manager,
            app_loop=app_loop,
        )

        auxiliary_sensor_service = AuxiliarySensorService(
            connection_manager=connection_service,
            config_manager=config_manager,
            smbus_manager=smbus_manager,
            app_loop=app_loop,
        )

        app.state.battery_service = battery_service
        app.state.auxiliary_sensor_service = auxiliary_sensor_service

        if steering_feedback_service and not (
            coherent_simulation_supervisor and coherent_simulation_supervisor.enabled
        ):
            try:
                await steering_feedback_service.start()
            except Exception as error:
                logger.error("Failed to start steering position sensor: %s", error)
        if robot_service:
            robot_service.start_state_broadcast()
        if robot_service and motion_control_service:
            await robot_service.start_motion_control()
        if pose_estimator_supervisor:
            await pose_estimator_supervisor.start()
        if odometry_service:
            odometry_service.start()
        if known_world_scan_matcher_supervisor:
            await known_world_scan_matcher_supervisor.start()
        if lidar_safety_service:
            lidar_safety_service.start()
        if local_mapping_service:
            local_mapping_service.start()
        if localization_sensor_service:
            await localization_sensor_service.start()
        # Start the producer last so every bounded consumer sees the first
        # coherent encoder, IMU, LiDAR, and truth samples.
        if coherent_simulation_supervisor:
            await coherent_simulation_supervisor.start()
        app.state.robot_topic_bus = topic_bus
        app.state.robot_smbus_manager = smbus_manager

        from app.api.robot_runtime import RobotRuntime, RuntimeServices
        from app.api.control.maps import get_saved_map_store

        runtime = RobotRuntime(
            RuntimeServices(
                motion=deps["motion_control_service"],
                steering=deps["steering_feedback_service"],
                odometry=deps["odometry_service"],
                sensors=deps["localization_sensor_service"],
                safety=deps["lidar_safety_service"],
                mapping=deps["local_mapping_service"],
                planning=robot_deps.get_navigation_planning_service(
                    deps["config_manager"], deps["topic_bus"]
                ),
                execution=deps["navigation_execution_service"],
                mission=deps["navigation_mission_service"],
                relative=deps["relative_motion_service"],
                simulation=deps["coherent_simulation_supervisor"],
                pose=deps["pose_estimator_supervisor"],
                scan_matching=deps["known_world_scan_matcher_supervisor"],
            ),
            deps["robot_service"],
            deps["guided_calibration_service"].settings,
            deps["guided_calibration_service"],
            deps["topic_bus"],
            deps["smbus_manager"],
            robot_deps.get_selectable_drive_hardware(
                deps["robot_service"].px, deps["config_manager"]
            ),
            get_saved_map_store(),
        )
        app.state.robot_runtime = runtime
        deps["guided_calibration_service"].apply_settings = runtime.merge
        deps["robot_service"].calibration.apply_settings = runtime.save

        async def broadcast_distance(distance: float) -> None:
            rel_speed = (
                cast(int, robot_service.current_state["speed"]) if robot_service else 0
            )
            speed = (
                speed_estimator.process_distance(
                    distance,
                    distance_service.interval,
                    relative_speed=rel_speed,
                )
                if speed_estimator
                else None
            )
            await connection_service.broadcast_json(
                {"type": "distance", "payload": {"distance": distance, "speed": speed}}
            )

        battery_service.setup_connection_manager()
        auxiliary_sensor_service.setup_connection_manager()
        distance_service.subscribe(broadcast_distance)

        settings = settings_service.load_data()
        robot_settings = settings.get("robot", {})

        distance_interval = robot_settings.get("auto_measure_distance_delay_ms", 1000)
        distance_secs = distance_interval / 1000

        distance_service.interval = distance_secs

        auto_measure_distance_mode = robot_settings.get(
            "auto_measure_distance_mode", False
        )

        if auto_measure_distance_mode:
            await distance_service.start_all()

        port = app.state.port if hasattr(app.state, "port") else 8001
        logger.info(f"Starting {app.title} app on the port {port}")

        yield
    finally:
        runtime = getattr(app.state, "robot_runtime", None)
        if runtime is not None:
            services = runtime.services
            motion_control_service = services.motion
            steering_feedback_service = services.steering
            odometry_service = services.odometry
            localization_sensor_service = services.sensors
            lidar_safety_service = services.safety
            local_mapping_service = services.mapping
            relative_motion_service = services.relative
            navigation_execution_service = services.execution
            navigation_mission_service = services.mission
            coherent_simulation_supervisor = services.simulation
            pose_estimator_supervisor = services.pose
            known_world_scan_matcher_supervisor = services.scan_matching
        cancelled = False
        if guided_calibration_service:
            try:
                await guided_calibration_service.stop()
            except asyncio.CancelledError:
                logger.warning("Cancelled while stopping guided calibration.")
                cancelled = True
            except Exception:
                logger.exception("Failed to stop guided calibration")
        if robot_service:
            try:
                await robot_service.cleanup()
            except asyncio.CancelledError:
                logger.warning("Cancelled while cleaning up robot_service.")
                cancelled = True
            except Exception as e:
                logger.error("Failed to cleanup robot service: %s", e)

        if battery_service:
            try:
                await battery_service.cleanup_connection_manager()
            except asyncio.CancelledError:
                logger.warning("Cancelled while cleaning up battery_service.")
                cancelled = True
            except Exception as e:
                logger.error("Failed to cleanup battery service: %s", e)

        if auxiliary_sensor_service:
            try:
                await auxiliary_sensor_service.cleanup_connection_manager()
            except asyncio.CancelledError:
                logger.warning("Cancelled while cleaning up auxiliary sensor service.")
                cancelled = True
            except Exception as e:
                logger.error("Failed to cleanup auxiliary sensor service: %s", e)

        if relative_motion_service:
            try:
                await relative_motion_service.stop()
            except asyncio.CancelledError:
                logger.warning("Cancelled while cleaning up relative motion.")
                cancelled = True
            except Exception as e:
                logger.error("Failed to cleanup relative motion service: %s", e)

        if navigation_mission_service:
            try:
                await navigation_mission_service.stop()
            except asyncio.CancelledError:
                logger.warning("Cancelled while cleaning up navigation mission.")
                cancelled = True
            except Exception as e:
                logger.error("Failed to cleanup navigation mission service: %s", e)

        if navigation_execution_service:
            try:
                await navigation_execution_service.stop()
            except asyncio.CancelledError:
                logger.warning("Cancelled while cleaning up navigation execution.")
                cancelled = True
            except Exception as e:
                logger.error("Failed to cleanup navigation execution service: %s", e)

        if coherent_simulation_supervisor:
            try:
                await coherent_simulation_supervisor.stop()
            except asyncio.CancelledError:
                logger.warning("Cancelled while cleaning up coherent simulation.")
                cancelled = True
            except Exception as e:
                logger.error("Failed to cleanup coherent simulation: %s", e)

        if known_world_scan_matcher_supervisor:
            try:
                await known_world_scan_matcher_supervisor.stop()
            except asyncio.CancelledError:
                logger.warning("Cancelled while cleaning up known-world scan matcher.")
                cancelled = True
            except Exception as e:
                logger.error("Failed to cleanup known-world scan matcher: %s", e)

        if pose_estimator_supervisor:
            try:
                await pose_estimator_supervisor.stop()
            except asyncio.CancelledError:
                logger.warning("Cancelled while cleaning up pose estimator.")
                cancelled = True
            except Exception as e:
                logger.error("Failed to cleanup pose estimator: %s", e)

        if distance_service:
            try:
                await distance_service.cleanup()
            except asyncio.CancelledError:
                logger.warning("Cancelled while cleaning up distance service.")
                cancelled = True
            except Exception as e:
                logger.error("Failed to cleanup distance service: %s", e)

        if led_service:
            try:
                await led_service.cleanup()
            except asyncio.CancelledError:
                logger.warning("Cancelled while cleaning up LED service.")
                cancelled = True
            except Exception as e:
                logger.error("Failed to cleanup LED service: %s", e)

        if odometry_service:
            try:
                await odometry_service.stop()
            except asyncio.CancelledError:
                logger.warning("Cancelled while cleaning up odometry service.")
                cancelled = True
            except Exception as e:
                logger.error("Failed to cleanup odometry service: %s", e)

        if steering_feedback_service:
            try:
                await steering_feedback_service.stop()
            except asyncio.CancelledError:
                logger.warning("Cancelled while cleaning up steering feedback.")
                cancelled = True
            except Exception as e:
                logger.error("Failed to cleanup steering feedback service: %s", e)

        if localization_sensor_service:
            try:
                await localization_sensor_service.stop()
            except asyncio.CancelledError:
                logger.warning("Cancelled while cleaning up localization sensors.")
                cancelled = True
            except Exception as e:
                logger.error("Failed to cleanup localization sensors: %s", e)

        if local_mapping_service:
            try:
                await local_mapping_service.stop()
            except asyncio.CancelledError:
                logger.warning("Cancelled while cleaning up local mapping.")
                cancelled = True
            except Exception as e:
                logger.error("Failed to cleanup local mapping service: %s", e)

        if lidar_safety_service:
            try:
                await lidar_safety_service.stop()
            except asyncio.CancelledError:
                logger.warning("Cancelled while cleaning up LiDAR safety.")
                cancelled = True
            except Exception as e:
                logger.error("Failed to cleanup LiDAR safety service: %s", e)

        if autonomy_recorder:
            try:
                await autonomy_recorder.stop()
            except asyncio.CancelledError:
                cancelled = True
            except Exception as e:
                logger.error("Failed to cleanup autonomy recorder: %s", e)

        if topic_bus:
            topic_bus.close()

        logger.info(f"Stopped {app.title}")

        if cancelled:
            raise asyncio.CancelledError


app = FastAPI(
    title="Robot Control Application",
    version="1.0.0",
    summary="API for the robot's hardware interactions.",
    description=__doc__ or "",
    lifespan=lifespan,
    openapi_tags=tags_metadata,
    contact={
        "name": "Karim Aziiev",
        "email": "karim.aziiev@gmail.com",
    },
    license_info={
        "name": "GNU General Public License v3.0 or later",
        "identifier": "GPL-3.0-or-later",
    },
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)
