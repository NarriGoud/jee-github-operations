
import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel

from config import settings
from api.git_routes import router as git_router
from api.github_routes import router as github_router


# --------------------------------------------------
# Logging
# --------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

logger = logging.getLogger("jee.github_operations")


# --------------------------------------------------
# Response Models
# --------------------------------------------------

class HealthResponse(BaseModel):
    status: str
    service: str
    environment: str
    version: str


# --------------------------------------------------
# Application Lifecycle
# --------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.workspace_root.mkdir(
        parents=True,
        exist_ok=True,
    )

    logger.info("JEE GitHub Operations service starting")
    logger.info("Environment: %s", settings.app_env)
    logger.info("Workspace root: %s", settings.workspace_root)

    yield

    logger.info("JEE GitHub Operations service shutting down")


# --------------------------------------------------
# FastAPI Application
# --------------------------------------------------

app = FastAPI(
    title="JEE GitHub Operations",
    description=(
        "Git and GitHub operations service "
        "for the Jarvis Evolution Engine."
    ),
    version="0.1.0",
    lifespan=lifespan,
)


# --------------------------------------------------
# API Routers
# --------------------------------------------------

app.include_router(git_router)
app.include_router(github_router)


# --------------------------------------------------
# Health Endpoint
# --------------------------------------------------

@app.get(
    "/health",
    response_model=HealthResponse,
    tags=["System"],
)
def health_check():
    return HealthResponse(
        status="healthy",
        service="jee-github-operations",
        environment=settings.app_env,
        version="0.1.0",
    )


# --------------------------------------------------
# Application Entry Point
# --------------------------------------------------

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.is_development,
        log_level="info",
    )
