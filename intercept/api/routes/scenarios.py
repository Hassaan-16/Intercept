"""REST routes for listing, inspecting, creating, and deleting YAML scenarios."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException

from intercept.api.runner import (
    BUILT_IN_SCENARIOS,
    SCENARIOS_DIR,
    list_available_policies,
    payload_to_scenario_config,
)
from intercept.api.schemas import CustomScenarioPayload
from intercept.simulation.defence import SITE_TYPE_DEFAULTS
from intercept.simulation.scenario import (
    ScenarioConfig,
    generate_random_scenario,
    load_scenario,
    save_scenario,
    slugify_scenario_name,
)
from intercept.simulation.threats import THREAT_DEFAULTS

router = APIRouter(prefix="/api", tags=["scenarios"])


def _serialize_scenario(cfg: ScenarioConfig, filename: str = "") -> dict:
    total_threats = sum(
        int(t.get("count", 1))
        for w in cfg.waves
        for t in w.get("threats", [])
    )
    return {
        "filename": filename,
        "name": cfg.name,
        "description": cfg.description,
        "duration": cfg.duration,
        "sites": cfg.sites,
        "interceptor_config": cfg.interceptor_config,
        "launchers": cfg.launchers,
        "radars": cfg.radars,
        "salvo_size": cfg.salvo_size,
        "doctrine": cfg.doctrine,
        "waves": cfg.waves,
        "objective": cfg.objective,
        "total_threats": total_threats,
        "is_custom": bool(filename) and filename not in BUILT_IN_SCENARIOS,
    }


@router.get("/catalog")
def get_builder_catalog():
    """Return site types (with default strategic values) and threat type defaults."""
    return {
        "site_types": [
            {"type": stype, "label": stype.replace("_", " ").title(), "default_value": val}
            for stype, val in SITE_TYPE_DEFAULTS.items()
        ],
        "threat_types": [
            {
                "type": ttype.value,
                "speed": params["speed"],
                "altitude": params["altitude"],
                "rcs": params["rcs"],
                "value": params["value"],
                "base_damage_cost": params["damage_cost"],
            }
            for ttype, params in THREAT_DEFAULTS.items()
        ],
    }


@router.get("/scenarios")
def get_scenarios():
    """List all YAML scenarios available in ``intercept/config/scenarios``."""
    items = []
    if SCENARIOS_DIR.exists():
        for path in sorted(SCENARIOS_DIR.glob("*.yaml")):
            cfg = load_scenario(path)
            total_threats = sum(
                int(t.get("count", 1))
                for w in cfg.waves
                for t in w.get("threats", [])
            )
            items.append({
                "filename": path.name,
                "name": cfg.name,
                "description": cfg.description,
                "duration": cfg.duration,
                "sites": len(cfg.sites),
                "launchers": len(cfg.launchers),
                "radars": len(cfg.radars),
                "threats": total_threats,
                "salvo_size": cfg.salvo_size,
                "doctrine": cfg.doctrine,
                "is_custom": path.name not in BUILT_IN_SCENARIOS,
            })
    return {"scenarios": items}


@router.post("/scenarios")
def create_custom_scenario(payload: CustomScenarioPayload):
    """Validate and save a user-created custom scenario to ``config/scenarios/``."""
    try:
        cfg = payload_to_scenario_config(payload)
        slug = slugify_scenario_name(payload.name)
        filename = f"{slug}.yaml"
        if filename in BUILT_IN_SCENARIOS:
            filename = f"{slug}_custom.yaml"

        target_path = SCENARIOS_DIR / filename
        if target_path.exists() and not payload.overwrite:
            raise HTTPException(
                status_code=409,
                detail=f"Scenario '{filename}' already exists (set overwrite=true to replace)",
            )

        save_scenario(cfg, target_path)
        return _serialize_scenario(cfg, filename=filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/scenarios/preview")
def preview_custom_scenario(payload: CustomScenarioPayload):
    """Resolve a custom scenario payload (sites, launchers, radars, waves) without saving."""
    try:
        cfg = payload_to_scenario_config(payload)
        return _serialize_scenario(cfg, filename="")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/scenarios/random/preview")
def preview_random_scenario(difficulty: str = "medium", seed: int = 42):
    """Generate a preview of a randomized scenario without saving it."""
    cfg = generate_random_scenario(difficulty=difficulty, seed=seed)
    return _serialize_scenario(cfg, filename="")


@router.get("/scenarios/{filename}")
def get_scenario_detail(filename: str):
    """Return full YAML configuration for a single scenario."""
    safe_name = Path(filename).name
    path = SCENARIOS_DIR / safe_name
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Scenario '{safe_name}' not found")
    cfg = load_scenario(path)
    return _serialize_scenario(cfg, filename=safe_name)


@router.delete("/scenarios/{filename}")
def delete_custom_scenario(filename: str):
    """Delete a user-created custom scenario YAML file."""
    safe_name = Path(filename).name
    if safe_name in BUILT_IN_SCENARIOS:
        raise HTTPException(status_code=400, detail=f"Cannot delete built-in preset '{safe_name}'")
    path = SCENARIOS_DIR / safe_name
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Scenario '{safe_name}' not found")
    path.unlink()
    return {"deleted": safe_name}


@router.get("/policies")
def get_policies():
    """List all heuristic and trained ML policies available for simulation."""
    return {"policies": list_available_policies()}
