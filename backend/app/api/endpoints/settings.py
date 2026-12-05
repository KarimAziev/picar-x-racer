"""
Endpoints to retrieve and update various application settings.
"""

import asyncio
from typing import TYPE_CHECKING, Annotated

from app.api import deps
from app.adapters.video_device_adapter import VideoDeviceAdapter
from app.exceptions.camera import CameraDeviceError, CameraNotFoundError
from app.core.logger import Logger
from app.schemas.photo import PhotoSettings
from app.schemas.settings import RobotModelSettings, Settings, SettingsUpdateRequest
from app.util.doc_util import build_response_description
from fastapi import APIRouter, Depends, HTTPException, Request

if TYPE_CHECKING:
    from app.services.connection_service import ConnectionService
    from app.services.domain.settings_service import SettingsService
    from app.services.integration.robot_communication_service import (
        RobotCommunicationService,
    )

logger = Logger(__name__)

router = APIRouter()


@router.get(
    "/settings",
    response_model=Settings,
    summary="Retrieve application-wide configuration",
    response_description=build_response_description(
        Settings, "Successful response with current settings."
    ),
)
def get_settings(
    file_service: Annotated["SettingsService", Depends(deps.get_settings_service)]
):
    """
    Retrieve the current application settings.
    """
    return file_service.load_settings()


@router.post(
    "/settings",
    response_model=Settings,
    summary="Update current application settings. Also refresh the settings in the robot app.",
    response_description=build_response_description(
        Settings, "Successful response with an all application-wide settings."
    ),
)
async def update_settings(
    request: Request,
    new_settings: SettingsUpdateRequest,
    file_service: Annotated["SettingsService", Depends(deps.get_settings_service)],
    robot_communication_service: Annotated[
        "RobotCommunicationService", Depends(deps.get_robot_communication_service)
    ],
    video_device_adapter: Annotated[
        VideoDeviceAdapter, Depends(deps.get_video_device_adapter)
    ],
):
    """
    Update the application settings. Also refresh the settings in the robot app.
    """
    connection_manager: "ConnectionService" = request.app.state.app_manager

    data = new_settings.model_dump(exclude_unset=True)

    if "photo" in data:
        if new_settings.photo is None:
            raise HTTPException(422, "Photo settings must be an object.")
        current = await asyncio.to_thread(file_service.load_settings)
        previous = PhotoSettings.model_validate(current.get("photo") or {})
        saved_presets = {preset.id: preset for preset in previous.presets}
        for preset in new_settings.photo.presets:
            saved = saved_presets.get(preset.id)
            activating = (
                new_settings.photo.selected_preset_id == preset.id
                and previous.selected_preset_id != preset.id
            )
            if saved is None or saved.camera != preset.camera or activating:
                try:
                    await asyncio.to_thread(
                        video_device_adapter.validate_photo_settings, preset.camera
                    )
                except (CameraDeviceError, CameraNotFoundError) as error:
                    raise HTTPException(422, f"{preset.name}: {error}") from error
        data["photo"] = new_settings.photo.model_dump(mode="json")

    if "robot_model" in data:
        current = await asyncio.to_thread(file_service.load_settings)
        data["robot_model"] = RobotModelSettings.model_validate(
            {**current.get("robot_model", {}), **data["robot_model"]}
        ).model_dump()

    logger.info("Updating settings with %s", data)

    new_data = await asyncio.to_thread(file_service.save_settings, data)
    await connection_manager.broadcast_json({"type": "settings", "payload": data})

    await robot_communication_service.refresh_robot_settings(new_data)

    return new_data
