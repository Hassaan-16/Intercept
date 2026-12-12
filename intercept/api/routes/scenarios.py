"""REST routes for listing and inspecting YAML scenarios."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from intercept.api.runner import SCENARIOS_DIR, list_available_policies
from intercept.simulation.scenario import generate_random_scenario, load_scenario

router = APIRouter(prefix="/api", tags=["scenarios"])


@router.get("/scenarios")
def get_scenarios():
    """List all YAML scenarios available in ``intercept/config/scenarios``."""
    items = []
    if SCENARIOS_DIR.exists():
        for path in sorted(SCENARIOS_DIR.glob("*.yaml")):
            cfg = load_scenario(path)
            items.append({
                "filename": path.name,
                "name": cfg.name,
                "description": cfg.description,
                "duration": cfg.duration,
                "launchers": len(cfg.launchers),
                "radars": len(cfg.radars),
                "salvo_size": cfg.salvo_size,
                "doctrine": cfg.doctrine,
            })
    return {"scenarios": items}


@router.get("/scenarios/{filename}")
def get_scenario_detail(filename: str):
    """Return full YAML configuration for a single scenario."""
    path = SCENARIOS_DIR / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Scenario '{filename}' not found")
    cfg = load_scenario(path)
    return {
        "filename": filename,
        "name": cfg.name,
        "description": cfg.description,
        "duration": cfg.duration,
        "interceptor_config": cfg.interceptor_config,
        "launchers": cfg.launchers,
        "radars": cfg.radars,
        "salvo_size": cfg.salvo_size,
        "doctrine": cfg.doctrine,
        "waves": cfg.waves,
        "objective": cfg.objective,
    }


@router.get("/policies")
def get_policies():
    """List all heuristic and trained ML policies available for simulation."""
    return {"policies": list_available_policies()}


@router.get("/scenarios/random/preview")
def preview_random_scenario(difficulty: str = "medium", seed: int = 42):
    """Generate a preview of a randomized scenario without saving it."""
    cfg = generate_random_scenario(difficulty=difficulty, seed=seed)
    return {
        "name": cfg.name,
        "description": cfg.description,
        "duration": cfg.duration,
        "launchers": cfg.launchers,
        "radars": cfg.radars,
        "salvo_size": cfg.salvo_size,
        "doctrine": cfg.doctrine,
        "waves": cfg.waves,
        "objective": cfg.objective,
    }
