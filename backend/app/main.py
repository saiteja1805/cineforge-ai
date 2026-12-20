from datetime import datetime, timezone

from fastapi import FastAPI

from app.api.projects import router as projects_router
from app.api.story import router as story_router
from app.api.screenplay import router as screenplay_router
from app.api.characters import router as characters_router
from app.api.visuals import router as visuals_router
from app.api.shots import router as shots_router
from app.database import initialize_database


app = FastAPI(
    title="CineForge AI",
    description="Automated cinematic video production platform",
    version="0.3.0",
)


@app.on_event("startup")
def startup():
    initialize_database()


app.include_router(projects_router)
app.include_router(story_router)
app.include_router(screenplay_router)
app.include_router(characters_router)
app.include_router(visuals_router)
app.include_router(shots_router)


@app.get("/")
def root():
    return {
        "application": "CineForge AI",
        "message": "Welcome to CineForge AI!",
        "version": "0.3.0",
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
