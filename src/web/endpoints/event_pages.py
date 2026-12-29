from fastapi import APIRouter
from fastapi.responses import FileResponse

router = APIRouter()


# Dashboard: events the user has joined
@router.get("/joined", response_class=FileResponse)
async def joined_events_page():
    return FileResponse("ui/dashboard.html")


# Create event form
@router.get("/new", response_class=FileResponse)
async def new_event_page():
    return FileResponse("ui/create-event.html")


# One event; keep this last, or it would catch /joined and /new. The page reads the id from its URL
@router.get("/{event_id}", response_class=FileResponse)
async def event_page():
    return FileResponse("ui/event.html")
