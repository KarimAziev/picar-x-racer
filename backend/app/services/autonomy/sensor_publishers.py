"""Lifecycle-managed publishers from robot-hat devices to native topics."""

import asyncio
import math
import time
from dataclasses import dataclass
from typing import (
    Any,
    Callable,
    Dict,
    Iterator,
    Mapping,
    Optional,
    Protocol,
    Sequence,
    Tuple,
)

from app.core.px_logger import Logger
from app.schemas.autonomy import (
    EncoderReading,
    EncoderRole,
    EncoderState,
    ImuData,
    LaserScan,
    LocalizationSensorStatus,
    MessageHeader,
    SensorName,
    SensorPublisherStatus,
)
from app.services.autonomy.topic_bus import TopicBus
from app.services.autonomy.topic_bus import Topic, TopicSubscription
from app.services.autonomy.topics import ENCODER_STATE, IMU_DATA, LIDAR_SCAN
from robot_hat import EncoderABC, IMUABC, Lidar2DABC, LidarScan


_log = Logger(__name__)
_ENCODER_ROLES: Tuple[EncoderRole, ...] = (
    "left_wheel",
    "right_wheel",
    "rear_axle_average",
)


@dataclass
class _PublisherMetrics:
    published_messages: int = 0
    last_timestamp_monotonic_ns: Optional[int] = None
    error: Optional[str] = None


@dataclass(frozen=True)
class StaticRotation3D:
    """Rotate free vectors from a sensor frame into ``base_link``.

    The roll, pitch, and yaw angles describe the sensor frame's orientation in
    ``base_link``. Rotations are applied in the conventional ``Rz * Ry * Rx``
    order used by the localization sensor configuration.
    """

    roll_rad: float = 0.0
    pitch_rad: float = 0.0
    yaw_rad: float = 0.0

    def __post_init__(self) -> None:
        if not all(
            math.isfinite(value)
            for value in (self.roll_rad, self.pitch_rad, self.yaw_rad)
        ):
            raise ValueError("sensor rotation angles must be finite")

    def rotate(self, vector: Sequence[float]) -> Tuple[float, float, float]:
        if len(vector) != 3:
            raise ValueError("a three-dimensional vector is required")
        x, y, z = vector
        if not all(math.isfinite(value) for value in (x, y, z)):
            raise ValueError("sensor vector components must be finite")

        sin_roll = math.sin(self.roll_rad)
        cos_roll = math.cos(self.roll_rad)
        sin_pitch = math.sin(self.pitch_rad)
        cos_pitch = math.cos(self.pitch_rad)
        sin_yaw = math.sin(self.yaw_rad)
        cos_yaw = math.cos(self.yaw_rad)

        return (
            cos_yaw * cos_pitch * x
            + (cos_yaw * sin_pitch * sin_roll - sin_yaw * cos_roll) * y
            + (cos_yaw * sin_pitch * cos_roll + sin_yaw * sin_roll) * z,
            sin_yaw * cos_pitch * x
            + (sin_yaw * sin_pitch * sin_roll + cos_yaw * cos_roll) * y
            + (sin_yaw * sin_pitch * cos_roll - cos_yaw * sin_roll) * z,
            -sin_pitch * x + cos_pitch * sin_roll * y + cos_pitch * cos_roll * z,
        )


class SensorPublisher(Protocol):
    sensor_name: SensorName

    @property
    def running(self) -> bool: ...

    @property
    def status(self) -> SensorPublisherStatus: ...

    async def start(self) -> None: ...

    async def stop(self) -> None: ...


class TopicSensorMonitor:
    """Expose diagnostics for sensor frames published by another service."""

    def __init__(
        self,
        sensor_name: SensorName,
        bus: TopicBus,
        topic: Topic[Any],
    ) -> None:
        self.sensor_name: SensorName = sensor_name
        self._bus = bus
        self._topic = topic
        self._subscription: Optional[TopicSubscription[Any]] = None
        self._task: Optional[asyncio.Task[None]] = None
        self._metrics = _PublisherMetrics()

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    @property
    def status(self) -> SensorPublisherStatus:
        return SensorPublisherStatus(
            sensor=self.sensor_name,
            enabled=True,
            running=self.running,
            published_messages=self._metrics.published_messages,
            last_timestamp_monotonic_ns=self._metrics.last_timestamp_monotonic_ns,
            error=self._metrics.error,
        )

    async def start(self) -> None:
        if self.running:
            return
        self._metrics.error = None
        self._subscription = self._bus.subscribe(
            self._topic,
            max_queue_size=1,
            replay_latest=True,
        )
        self._task = asyncio.create_task(
            self._monitor(),
            name=f"{self.sensor_name}-topic-monitor",
        )

    async def stop(self) -> None:
        subscription = self._subscription
        self._subscription = None
        if subscription is not None:
            subscription.close()
        task = self._task
        self._task = None
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def _monitor(self) -> None:
        subscription = self._subscription
        if subscription is None:
            return
        try:
            async for message in subscription:
                header = getattr(message, "header", None)
                self._metrics.published_messages += 1
                self._metrics.last_timestamp_monotonic_ns = getattr(
                    header,
                    "timestamp_monotonic_ns",
                    None,
                )
        except asyncio.CancelledError:
            raise
        except Exception as error:
            self._metrics.error = str(error)
            _log.error("Failed to monitor %s topic: %s", self.sensor_name, error)


class LaserScanConverter:
    """Bin irregular polar samples into a ROS-compatible uniform scan."""

    def __init__(
        self,
        *,
        frame_id: str,
        range_min_m: float,
        range_max_m: float,
        angular_resolution_deg: float,
        monotonic_ns: Callable[[], int] = time.monotonic_ns,
    ) -> None:
        if range_min_m < 0 or range_max_m <= range_min_m:
            raise ValueError("invalid lidar range limits")
        if not 0 < angular_resolution_deg <= 45:
            raise ValueError("angular_resolution_deg must be in (0, 45]")
        self.frame_id = frame_id
        self.range_min_m = range_min_m
        self.range_max_m = range_max_m
        self.bin_count = max(1, round(360.0 / angular_resolution_deg))
        self.angle_increment_rad = 2 * math.pi / self.bin_count
        self._monotonic_ns = monotonic_ns

    def convert(self, scan: LidarScan, *, sequence: int) -> LaserScan:
        ranges = [math.inf] * self.bin_count
        intensities = [0.0] * self.bin_count
        for measurement in scan.measurements:
            distance = measurement.distance_m
            if not self.range_min_m <= distance <= self.range_max_m:
                continue
            angle_rad = math.radians(measurement.angle_deg)
            index = int(angle_rad / self.angle_increment_rad + 0.5) % self.bin_count
            if distance < ranges[index]:
                ranges[index] = distance
                intensities[index] = float(measurement.quality)

        return LaserScan(
            header=MessageHeader(
                sequence=sequence,
                frame_id=self.frame_id,
                timestamp_monotonic_ns=self._monotonic_ns(),
                source_timestamp_ns=max(0, int(scan.ended_at * 1_000_000_000)),
            ),
            angle_min_rad=0.0,
            angle_max_rad=(self.bin_count - 1) * self.angle_increment_rad,
            angle_increment_rad=self.angle_increment_rad,
            range_min_m=self.range_min_m,
            range_max_m=self.range_max_m,
            ranges_m=tuple(ranges),
            intensities=tuple(intensities),
        )


def _next_scan(iterator: Iterator[LidarScan]) -> Optional[LidarScan]:
    try:
        return next(iterator)
    except StopIteration:
        return None


class LidarPublisherService:
    sensor_name: SensorName = "lidar"

    def __init__(
        self,
        bus: TopicBus,
        lidar_factory: Callable[[], Lidar2DABC],
        converter: LaserScanConverter,
        *,
        min_measurements_per_scan: int,
    ) -> None:
        self._bus = bus
        self._lidar_factory = lidar_factory
        self._converter = converter
        self._min_measurements_per_scan = min_measurements_per_scan
        self._lidar: Optional[Lidar2DABC] = None
        self._task: Optional[asyncio.Task[None]] = None
        self._stop_requested = False
        self._metrics = _PublisherMetrics()

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    @property
    def status(self) -> SensorPublisherStatus:
        return SensorPublisherStatus(
            sensor=self.sensor_name,
            enabled=True,
            running=self.running,
            published_messages=self._metrics.published_messages,
            last_timestamp_monotonic_ns=(self._metrics.last_timestamp_monotonic_ns),
            error=self._metrics.error,
        )

    async def start(self) -> None:
        if self.running:
            return
        self._metrics.error = None
        self._stop_requested = False
        try:
            lidar = await asyncio.to_thread(self._lidar_factory)
            self._lidar = lidar
            await asyncio.to_thread(lidar.connect)
            health = await asyncio.to_thread(lidar.get_health)
            if not health.is_usable:
                raise RuntimeError(
                    f"lidar health is {health.status.value}: {health.error_code}"
                )
            await asyncio.to_thread(lidar.start_scan)
            iterator = lidar.iter_scans(
                min_measurements=self._min_measurements_per_scan
            )
            self._task = asyncio.create_task(
                self._publish_loop(iterator),
                name="lidar-scan-publisher",
            )
        except Exception as error:
            self._metrics.error = str(error)
            await self._close_lidar()
            raise

    async def stop(self) -> None:
        self._stop_requested = True
        task = self._task
        if task is not None:
            try:
                await asyncio.wait_for(task, timeout=2.0)
            except asyncio.TimeoutError:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            self._task = None
        await self._close_lidar()

    async def _publish_loop(self, iterator: Iterator[LidarScan]) -> None:
        try:
            while not self._stop_requested:
                scan = await asyncio.to_thread(_next_scan, iterator)
                if scan is None:
                    return
                sequence = self._metrics.published_messages + 1
                message = self._converter.convert(scan, sequence=sequence)
                self._bus.publish(LIDAR_SCAN, message)
                self._metrics.published_messages = sequence
                self._metrics.last_timestamp_monotonic_ns = (
                    message.header.timestamp_monotonic_ns
                )
                self._metrics.error = None
        except asyncio.CancelledError:
            raise
        except Exception as error:
            self._metrics.error = str(error)
            _log.error("LiDAR publisher stopped after an error: %s", error)

    async def _close_lidar(self) -> None:
        lidar = self._lidar
        self._lidar = None
        if lidar is None:
            return
        try:
            if lidar.is_connected and lidar.is_scanning:
                await asyncio.to_thread(lidar.stop_scan)
        finally:
            if lidar.is_connected:
                await asyncio.to_thread(lidar.disconnect)


class IMUPublisherService:
    """Publish IMU observations normalized into the robot's ``base_link``."""

    sensor_name: SensorName = "imu"

    def __init__(
        self,
        bus: TopicBus,
        imu_factory: Callable[[], IMUABC],
        *,
        frame_id: str,
        sample_frequency_hz: float,
        sensor_to_base_rotation: StaticRotation3D = StaticRotation3D(),
        monotonic_ns: Callable[[], int] = time.monotonic_ns,
    ) -> None:
        self._bus = bus
        self._imu_factory = imu_factory
        self._frame_id = frame_id
        self._sensor_to_base_rotation = sensor_to_base_rotation
        self._period_s = 1.0 / sample_frequency_hz
        self._monotonic_ns = monotonic_ns
        self._imu: Optional[IMUABC] = None
        self._task: Optional[asyncio.Task[None]] = None
        self._stop_requested = False
        self._metrics = _PublisherMetrics()

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    @property
    def status(self) -> SensorPublisherStatus:
        return SensorPublisherStatus(
            sensor=self.sensor_name,
            enabled=True,
            running=self.running,
            published_messages=self._metrics.published_messages,
            last_timestamp_monotonic_ns=(self._metrics.last_timestamp_monotonic_ns),
            error=self._metrics.error,
        )

    async def start(self) -> None:
        if self.running:
            return
        self._metrics.error = None
        self._stop_requested = False
        try:
            imu = await asyncio.to_thread(self._imu_factory)
            self._imu = imu
            await asyncio.to_thread(imu.initialize)
            self._task = asyncio.create_task(
                self._publish_loop(),
                name="imu-data-publisher",
            )
        except Exception as error:
            self._metrics.error = str(error)
            await self._close_imu()
            raise

    async def stop(self) -> None:
        self._stop_requested = True
        task = self._task
        if task is not None:
            try:
                await asyncio.wait_for(task, timeout=max(1.0, self._period_s * 2))
            except asyncio.TimeoutError:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            self._task = None
        await self._close_imu()

    async def _publish_loop(self) -> None:
        imu = self._imu
        if imu is None:
            return
        loop = asyncio.get_running_loop()
        next_read = loop.time()
        try:
            while not self._stop_requested:
                sample = await asyncio.to_thread(imu.read_sample)
                acceleration = self._sensor_to_base_rotation.rotate(
                    sample.acceleration_mps2
                )
                angular_velocity = self._sensor_to_base_rotation.rotate(
                    sample.angular_velocity_radps
                )
                sequence = self._metrics.published_messages + 1
                message = ImuData(
                    header=MessageHeader(
                        sequence=sequence,
                        frame_id="base_link",
                        timestamp_monotonic_ns=self._monotonic_ns(),
                        source_timestamp_ns=sample.timestamp_monotonic_ns,
                    ),
                    angular_velocity_z_radps=angular_velocity[2],
                    acceleration_x_mps2=acceleration[0],
                    acceleration_y_mps2=acceleration[1],
                    acceleration_z_mps2=acceleration[2],
                    source_frame_id=self._frame_id,
                )
                self._bus.publish(IMU_DATA, message)
                self._metrics.published_messages = sequence
                self._metrics.last_timestamp_monotonic_ns = (
                    message.header.timestamp_monotonic_ns
                )
                self._metrics.error = None
                next_read += self._period_s
                await asyncio.sleep(max(0.0, next_read - loop.time()))
        except asyncio.CancelledError:
            raise
        except Exception as error:
            self._metrics.error = str(error)
            _log.error("IMU publisher stopped after an error: %s", error)

    async def _close_imu(self) -> None:
        imu = self._imu
        self._imu = None
        if imu is not None:
            await asyncio.to_thread(imu.close)


class EncoderPublisherService:
    """Publish synchronized wheel state or one common-drivetrain state."""

    sensor_name: SensorName = "encoder"

    def __init__(
        self,
        bus: TopicBus,
        encoder_factories: Mapping[EncoderRole, Callable[[], EncoderABC]],
        *,
        frame_id: str,
        sample_frequency_hz: float,
        monotonic_ns: Callable[[], int] = time.monotonic_ns,
    ) -> None:
        if not encoder_factories:
            raise ValueError("at least one encoder factory is required")
        unsupported_roles = [
            role for role in encoder_factories if role not in _ENCODER_ROLES
        ]
        if unsupported_roles:
            raise ValueError(f"unsupported encoder roles: {unsupported_roles}")
        if "rear_axle_average" in encoder_factories and len(encoder_factories) != 1:
            raise ValueError("rear_axle_average must be the only encoder factory")
        self._bus = bus
        self._encoder_factories = dict(encoder_factories)
        self._frame_id = frame_id
        self._period_s = 1.0 / sample_frequency_hz
        self._monotonic_ns = monotonic_ns
        self._encoders: Dict[EncoderRole, EncoderABC] = {}
        self._task: Optional[asyncio.Task[None]] = None
        self._stop_requested = False
        self._previous_ticks: Dict[EncoderRole, int] = {}
        self._previous_source_timestamps_ns: Dict[EncoderRole, int] = {}
        self._metrics = _PublisherMetrics()

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    @property
    def status(self) -> SensorPublisherStatus:
        return SensorPublisherStatus(
            sensor=self.sensor_name,
            enabled=True,
            running=self.running,
            published_messages=self._metrics.published_messages,
            last_timestamp_monotonic_ns=(self._metrics.last_timestamp_monotonic_ns),
            error=self._metrics.error,
        )

    async def start(self) -> None:
        if self.running:
            return
        self._metrics.error = None
        self._stop_requested = False
        self._previous_ticks.clear()
        self._previous_source_timestamps_ns.clear()
        try:
            for role in _ENCODER_ROLES:
                factory = self._encoder_factories.get(role)
                if factory is None:
                    continue
                encoder = await asyncio.to_thread(factory)
                self._encoders[role] = encoder
                await asyncio.to_thread(encoder.initialize)
                health = await asyncio.to_thread(encoder.read_health)
                if not health.available:
                    raise RuntimeError(
                        f"{role} encoder is unavailable after initialization"
                    )
            self._task = asyncio.create_task(
                self._publish_loop(),
                name="rear-encoder-state-publisher",
            )
        except Exception as error:
            self._metrics.error = str(error)
            await self._close_encoder()
            raise

    async def stop(self) -> None:
        self._stop_requested = True
        task = self._task
        if task is not None:
            try:
                await asyncio.wait_for(task, timeout=max(1.0, self._period_s * 2))
            except asyncio.TimeoutError:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            self._task = None
        await self._close_encoder()

    async def _publish_loop(self) -> None:
        if not self._encoders:
            return
        loop = asyncio.get_running_loop()
        next_read = loop.time()
        try:
            while not self._stop_requested:
                readings: Dict[EncoderRole, EncoderReading] = {}
                source_timestamps_ns = []
                for role in _ENCODER_ROLES:
                    encoder = self._encoders.get(role)
                    if encoder is None:
                        continue
                    sample = await asyncio.to_thread(encoder.read_sample)
                    previous_timestamp_ns = self._previous_source_timestamps_ns.get(
                        role
                    )
                    if (
                        previous_timestamp_ns is not None
                        and sample.timestamp_monotonic_ns <= previous_timestamp_ns
                    ):
                        raise ValueError(
                            f"{role} encoder timestamps must increase monotonically"
                        )
                    previous_ticks = self._previous_ticks.get(role)
                    readings[role] = EncoderReading(
                        ticks=sample.ticks,
                        delta_ticks=(
                            0
                            if previous_ticks is None
                            else sample.ticks - previous_ticks
                        ),
                    )
                    self._previous_ticks[role] = sample.ticks
                    self._previous_source_timestamps_ns[role] = (
                        sample.timestamp_monotonic_ns
                    )
                    source_timestamps_ns.append(sample.timestamp_monotonic_ns)
                sequence = self._metrics.published_messages + 1
                message = EncoderState(
                    header=MessageHeader(
                        sequence=sequence,
                        frame_id=self._frame_id,
                        timestamp_monotonic_ns=self._monotonic_ns(),
                        source_timestamp_ns=max(source_timestamps_ns),
                    ),
                    left=readings.get("left_wheel"),
                    right=readings.get("right_wheel"),
                    rear_axle_average=readings.get("rear_axle_average"),
                )
                self._bus.publish(ENCODER_STATE, message)
                self._metrics.published_messages = sequence
                self._metrics.last_timestamp_monotonic_ns = (
                    message.header.timestamp_monotonic_ns
                )
                self._metrics.error = None
                next_read += self._period_s
                await asyncio.sleep(max(0.0, next_read - loop.time()))
        except asyncio.CancelledError:
            raise
        except Exception as error:
            self._metrics.error = str(error)
            _log.error("Encoder publisher stopped after an error: %s", error)

    async def _close_encoder(self) -> None:
        encoders = tuple(self._encoders.values())
        self._encoders.clear()
        results = await asyncio.gather(
            *(asyncio.to_thread(encoder.close) for encoder in encoders),
            return_exceptions=True,
        )
        for result in results:
            if isinstance(result, BaseException):
                raise result


class UnavailableEncoderPublisher:
    """Diagnostic placeholder until a concrete robot-hat encoder is configured."""

    sensor_name: SensorName = "encoder"

    def __init__(self, reason: str) -> None:
        self._reason = reason

    @property
    def running(self) -> bool:
        return False

    @property
    def status(self) -> SensorPublisherStatus:
        return SensorPublisherStatus(
            sensor=self.sensor_name,
            enabled=True,
            running=False,
            error=self._reason,
        )

    async def start(self) -> None:
        raise RuntimeError(self._reason)

    async def stop(self) -> None:
        return None


class LocalizationSensorService:
    """Start, stop, and report configured sensor publishers independently."""

    _SENSOR_ORDER: Sequence[SensorName] = ("lidar", "imu", "encoder")

    def __init__(
        self,
        publishers: Mapping[SensorName, SensorPublisher],
        *,
        enabled_sensors: Sequence[SensorName],
    ) -> None:
        self._publishers: Dict[SensorName, SensorPublisher] = dict(publishers)
        self._enabled_sensors = set(enabled_sensors)
        self._started = False
        self._reconfigure_lock = asyncio.Lock()

    @property
    def status(self) -> LocalizationSensorStatus:
        statuses = []
        for sensor_name in self._SENSOR_ORDER:
            publisher = self._publishers.get(sensor_name)
            if publisher is not None:
                statuses.append(publisher.status)
            else:
                statuses.append(
                    SensorPublisherStatus(
                        sensor=sensor_name,
                        enabled=sensor_name in self._enabled_sensors,
                        running=False,
                    )
                )
        return LocalizationSensorStatus(sensors=tuple(statuses))

    async def start(self) -> None:
        async with self._reconfigure_lock:
            self._started = True
            await self._start_publishers(self._publishers)

    async def stop(self) -> None:
        async with self._reconfigure_lock:
            self._started = False
            await self._stop_publishers(self._publishers)

    def retain_publishers_from(
        self, previous: "LocalizationSensorService", names: Sequence[SensorName]
    ) -> None:
        """Share unchanged acquisition tasks across a configuration transaction."""
        for name in names:
            publisher = previous._publishers.get(name)
            if publisher is not None:
                self._publishers[name] = publisher

    async def stop_replaced_by(self, replacement: "LocalizationSensorService") -> None:
        """Release only devices not owned by the replacement supervisor."""
        async with self._reconfigure_lock:
            self._started = False
            errors: list[Exception] = []
            for name, publisher in self._publishers.items():
                if replacement._publishers.get(name) is publisher:
                    continue
                try:
                    await publisher.stop()
                except Exception as error:
                    errors.append(error)
            if errors:
                raise RuntimeError(
                    "Unable to release sensor devices: " + "; ".join(map(str, errors))
                ) from errors[0]

    async def restart_failed(self, sensor_name: SensorName) -> SensorPublisherStatus:
        """Reconnect a stopped publisher without disturbing other sensor streams."""
        async with self._reconfigure_lock:
            publisher = self._publishers.get(sensor_name)
            if not self._started:
                raise ValueError("Sensor acquisition is stopped")
            if sensor_name not in self._enabled_sensors or publisher is None:
                raise ValueError("Enable the sensor in robot settings first")
            if publisher.running:
                raise ValueError("The sensor is already running")
            await publisher.stop()
            await publisher.start()
            return publisher.status

    async def reconfigure(
        self,
        publishers: Mapping[SensorName, SensorPublisher],
        *,
        enabled_sensors: Sequence[SensorName],
    ) -> None:
        """Replace configured publishers while keeping this supervisor stable.

        TopicBus and API consumers retain this service instance, so a settings
        update can replace mock or physical devices without disconnecting
        telemetry clients. Each publisher still starts independently: an
        unavailable device is exposed through diagnostics rather than blocking
        the healthy publishers.
        """

        replacements = dict(publishers)
        async with self._reconfigure_lock:
            was_started = self._started
            await self._stop_publishers(self._publishers)
            self._publishers = replacements
            self._enabled_sensors = set(enabled_sensors)
            if was_started:
                await self._start_publishers(self._publishers)

    async def reconfigure_from(self, replacement: "LocalizationSensorService") -> None:
        """Adopt publishers prepared by the application configuration factory."""

        await self.reconfigure(
            replacement._publishers,
            enabled_sensors=tuple(replacement._enabled_sensors),
        )

    async def _start_publishers(
        self, publishers: Mapping[SensorName, SensorPublisher]
    ) -> None:
        for sensor_name in self._SENSOR_ORDER:
            publisher = publishers.get(sensor_name)
            if publisher is None:
                continue
            try:
                await publisher.start()
            except Exception as error:
                _log.error("Failed to start %s publisher: %s", sensor_name, error)

    async def _stop_publishers(
        self, publishers: Mapping[SensorName, SensorPublisher]
    ) -> None:
        for sensor_name in reversed(self._SENSOR_ORDER):
            publisher = publishers.get(sensor_name)
            if publisher is None:
                continue
            try:
                await publisher.stop()
            except Exception as error:
                _log.error("Failed to stop %s publisher: %s", sensor_name, error)


__all__ = [
    "EncoderPublisherService",
    "IMUPublisherService",
    "LaserScanConverter",
    "LidarPublisherService",
    "LocalizationSensorService",
    "StaticRotation3D",
    "TopicSensorMonitor",
    "UnavailableEncoderPublisher",
]
