from fastapi import APIRouter
from fastapi.responses import FileResponse

router = APIRouter()


# Landing page
@router.get("/", response_class=FileResponse)
async def home_page():
    return FileResponse("ui/index.html")


# Users and events lists; the API lets only admins read them
@router.get("/admin", response_class=FileResponse)
async def admin_page():
    return FileResponse("ui/admin.html")
