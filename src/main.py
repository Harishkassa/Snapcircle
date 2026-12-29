from src import *

from slowapi import _rate_limit_exceeded_handler
import logging
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

# internal imports
from src.api.v1.router import router as v1_router
from src.web.router import router as web_router
from src.exception import register_exception_handlers
from src.db import db, Base, redisconnection
from src.core.logger import setup_logging
from src.utils import limiter

logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # ---- startup ----
    await db.check_connection()

    async with db.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    await redisconnection.connect()

    yield  # app runs while paused here

    # ---- shutdown ----
    try:
        await redisconnection.disconnect()
    finally:
        await db.engine.dispose()   # close database connections even if Redis fails to close

# Initialize FastAPI app
app = FastAPI(title="SnapCircle", lifespan=lifespan)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

setup_logging()

register_exception_handlers(app=app)

app.include_router(v1_router, prefix="/api/v1")

# Web pages; their css and js files are served from /ui
app.include_router(web_router)
app.mount("/ui", StaticFiles(directory="ui"), name="ui")

# --- Health Check ---

@app.get("/health")
async def health_check():
    # Checks the two things every request needs; 503 tells Docker/load balancers the app is not ready
    checks = {}
    try:
        async with db.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        logger.error("Health check: database unreachable", exc_info=True)
        checks["database"] = "unavailable"
    try:
        await redisconnection.redis_client.ping()
        checks["redis"] = "ok"
    except Exception:
        logger.error("Health check: redis unreachable", exc_info=True)
        checks["redis"] = "unavailable"

    healthy = all(v == "ok" for v in checks.values())
    return JSONResponse(status_code=200 if healthy else 503,
                        content={"status": "ok" if healthy else "degraded", **checks})
