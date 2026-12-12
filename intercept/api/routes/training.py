"""REST routes for launching and monitoring background PPO training jobs."""

from __future__ import annotations

import threading
import uuid
from dataclasses import asdict
from typing import Any, Dict

from fastapi import APIRouter, HTTPException

from intercept.api.runner import MODELS_DIR
from intercept.api.schemas import TrainingStartRequest
from intercept.wta.cost_functions import OBJECTIVE_PRESETS
from intercept.wta.training import PPOConfig, train_wta_ppo

router = APIRouter(prefix="/api/training", tags=["training"])

_JOBS: Dict[str, Dict[str, Any]] = {}


def _run_job(job_id: str, req: TrainingStartRequest) -> None:
    job = _JOBS[job_id]
    try:
        weights = OBJECTIVE_PRESETS.get(req.objective, OBJECTIVE_PRESETS["balanced"])
        save_path = MODELS_DIR / f"wta_{req.objective}.pt"
        cfg = PPOConfig(
            episodes=req.episodes,
            batch_episodes=req.batch_episodes,
            lr=req.lr,
            curriculum=req.curriculum,
            seed=req.seed,
            dt=0.25,
        )
        _model, metrics = train_wta_ppo(
            weights=weights,
            cfg=cfg,
            run_name=f"wta_{req.objective}_{job_id[:6]}",
            save_path=save_path,
            verbose=False,
        )
        job["status"] = "completed"
        job["checkpoint"] = save_path.name
        job["metrics"] = asdict(metrics)
    except Exception as exc:
        job["status"] = "failed"
        job["error"] = str(exc)


@router.post("/start")
def start_training(req: TrainingStartRequest):
    """Launch a background PPO training run."""
    job_id = str(uuid.uuid4())
    _JOBS[job_id] = {
        "job_id": job_id,
        "status": "running",
        "objective": req.objective,
        "episodes": req.episodes,
        "checkpoint": None,
        "metrics": None,
        "error": None,
    }
    thread = threading.Thread(target=_run_job, args=(job_id, req), daemon=True)
    thread.start()
    return _JOBS[job_id]


@router.get("/jobs")
def list_jobs():
    """Return all training jobs started during this server session."""
    return {"jobs": list(_JOBS.values())}


@router.get("/jobs/{job_id}")
def get_job(job_id: str):
    """Fetch status and metrics for a specific training job."""
    if job_id not in _JOBS:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
    return _JOBS[job_id]
