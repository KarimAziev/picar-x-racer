from abc import ABCMeta, abstractmethod
from typing import Tuple

import numpy as np
from app.core.logger import Logger
from app.core.video_device_abc import VideoDeviceABC
from app.schemas.camera import CameraSettings
from app.schemas.camera_controls import CameraMetadata

logger = Logger(name=__name__)


class VideoCaptureABC(metaclass=ABCMeta):
    """
    Abstract class responsible for managing video capturing.
    """

    def __init__(self, service: VideoDeviceABC) -> None:
        self.service = service

    @property
    @abstractmethod
    def settings(self) -> CameraSettings:
        """Camera settings property that must be implemented in subclasses."""
        pass

    @property
    def metadata(self) -> CameraMetadata | None:
        """Measured controls for the most recently read frame, when supported."""
        return None

    @abstractmethod
    def read(self) -> Tuple[bool, np.ndarray]:
        pass

    @abstractmethod
    def release(self) -> None:
        pass
