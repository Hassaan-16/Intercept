"""FastAPI application entry point for the Intercept web app."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from intercept.api.routes import replay, scenarios, simulation, training
from intercept.api.websocket import router as ws_router

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
FRONTEND_DIR = ROOT_DIR / "frontend"

app = FastAPI(
    title="Intercept — WTA Defensive Missile System",
    version="0.1.0",
    description="API and 3D playback server for Intercept WTA research.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def disable_static_cache(request: Request, call_next):
    """Prevent browser caching of static JS/CSS/HTML during local development."""
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, max-age=0"
    return response


app.include_router(scenarios.router)
app.include_router(simulation.router)
app.include_router(replay.router)
app.include_router(training.router)
app.include_router(ws_router)


@app.get("/api/health")
def health_check():
    """Health check endpoint."""
    return {"status": "ok", "service": "intercept"}


# Serve static Three.js frontend directly so no separate build step is required
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
