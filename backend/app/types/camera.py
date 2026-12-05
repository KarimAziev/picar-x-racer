from dataclasses import dataclass

import numpy as np
from app.schemas.camera_controls import CameraMetadata


@dataclass(frozen=True)
class CapturedPhoto:
    frame: np.ndarray
    metadata: CameraMetadata | None = None
