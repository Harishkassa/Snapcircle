from typing import Annotated, Literal
from fastapi import File
from fastapi.responses import FileResponse
from src.api.v1.endpoints.event import *
from src.api.v1.router import router

from src.models import UserRegister
from src.utils.file_validator import photos_file_validator
from src.services.v1 import get_current_user, EventService
from src.init import get_event_service
from src.utils import limiter

router = APIRouter()


# Uploads one or more photos for a given event (e.g. group/event photos to run face matching against)
@router.post("/{event_id}/photos",
            response_description="Upload Event Photos by event_id",
            response_class=JSONResponse)
@limiter.limit("10/minute")

async def upload_multi_event_photos(
    request: Request,
    event_id: UUID = Path(..., description="Event's ID"),
    uploaded_event_photos: List[UploadFile] = Depends(photos_file_validator),
    current_user: UserRegister = Depends(get_current_user),
    service: EventService = Depends(get_event_service)
):
    # Restricted to "User" role only
    if current_user.role_name != "User":
        raise HTTPException(status_code=403, detail="Forbidden")
    
    return await service.upload_multi_event_photos(current_user.user_id, uploaded_event_photos, event_id)


# Downloads one event photo, or its small copy for galleries; who may see it is decided in the service layer
@router.get("/{event_id}/photos/{event_photo_id}",
            response_description="Returns the photo file",
            response_class=FileResponse)

async def download_event_photo(
    event_id: UUID = Path(..., description="Event's ID"),
    event_photo_id: UUID = Path(..., description="Event photo's ID"),
    size: Literal["original", "thumb"] = Query("original", description="thumb = small copy for galleries"),
    current_user: UserRegister = Depends(get_current_user),
    service: EventService = Depends(get_event_service)
):
    if current_user.role_name != "User":
        raise HTTPException(status_code=403, detail="Forbidden")

    file_path = await service.get_photo_file(
        event_id=event_id, event_photo_id=event_photo_id, user_id=current_user.user_id, thumbnail=size == "thumb"
    )
    return FileResponse(file_path, headers={"Cache-Control": "private, no-store"})


# Returns the event's group photo, or its small copy for event lists; only members may see it
@router.get("/{event_id}/group-photo",
            response_description="Returns the group photo file",
            response_class=FileResponse)

async def download_group_photo(
    event_id: UUID = Path(..., description="Event's ID"),
    size: Literal["original", "thumb"] = Query("original", description="thumb = small copy for event lists"),
    current_user: UserRegister = Depends(get_current_user),
    service: EventService = Depends(get_event_service)
):
    if current_user.role_name != "User":
        raise HTTPException(status_code=403, detail="Forbidden")

    file_path = await service.get_group_photo_file(
        event_id=event_id, user_id=current_user.user_id, thumbnail=size == "thumb"
    )
    return FileResponse(file_path, headers={"Cache-Control": "private, no-store"})
