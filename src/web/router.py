from fastapi import APIRouter

router = APIRouter()

from src.web.endpoints import home_pages, user_pages, event_pages

# HTML pages, not API: the same prefixes as /api/v1, and kept out of /docs
router.include_router(home_pages.router, include_in_schema=False)
router.include_router(user_pages.router, prefix="/users", include_in_schema=False)
router.include_router(event_pages.router, prefix="/events", include_in_schema=False)
