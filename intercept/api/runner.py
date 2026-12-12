"""Simulation recording helper shared by REST routes and WebSocket streaming."""

from __future__ import annotations

import copy
import random
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from intercept.api.schemas import CustomScenarioPayload
from intercept.simulation.scenario import ScenarioConfig, build_custom_scenario, load_scenario
from intercept.simulation.world import Simulation, WTAPolicy
from intercept.wta.cost_functions import OBJECTIVE_PRESETS, ObjectiveWeights, composite_reward
from intercept.wta.heuristics import HEURISTICS, do_nothing
from intercept.wta.model import LearnedWTAPolicy, WTAPolicyValueNet

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
SCENARIOS_DIR = ROOT_DIR / "intercept" / "config" / "scenarios"
MODELS_DIR = ROOT_DIR / "models"
LOGS_DIR = ROOT_DIR / "logs"

BUILT_IN_SCENARIOS = {
    "basic_icbm.yaml",
    "cruise_swarm.yaml",
    "drone_wave.yaml",
    "mixed_salvo.yaml",
}


def payload_to_scenario_config(payload: CustomScenarioPayload, seed: int = 42) -> ScenarioConfig:
    """Convert a ``CustomScenarioPayload`` request body into a validated ``ScenarioConfig``."""
    return build_custom_scenario(
        name=payload.name,
        description=payload.description,
        duration=payload.duration,
        sites=[s.model_dump(exclude_none=True) for s in payload.sites],
        launchers=[l.model_dump() for l in payload.launchers],
        radars=[r.model_dump() for r in payload.radars],
        attackers=[a.model_dump(exclude_none=True) for a in payload.attackers],
        waves=payload.waves,
        interceptor_config=payload.interceptor.model_dump() if payload.interceptor else None,
        salvo_size=payload.salvo_size,
        doctrine=payload.doctrine,
        objective=payload.objective,
        seed=seed,
    )


def list_available_policies() -> List[Dict[str, str]]:
    """Return all built-in heuristics plus any saved PyTorch checkpoints."""
    items: List[Dict[str, str]] = [
        {"id": "do_nothing", "label": "No Defence (Reference)", "kind": "baseline"}
    ]
    for name in HEURISTICS:
        items.append({"id": name, "label": name.replace("_", " ").title(), "kind": "heuristic"})
    if MODELS_DIR.exists():
        for ckpt in sorted(MODELS_DIR.glob("*.pt")):
            items.append({"id": f"model:{ckpt.stem}", "label": f"PPO: {ckpt.stem}", "kind": "ml"})
    return items


def resolve_policy(policy_id: str) -> WTAPolicy:
    """Resolve a policy ID string into a callable ``WTAPolicy``."""
    if policy_id == "do_nothing":
        return do_nothing
    if policy_id in HEURISTICS:
        return HEURISTICS[policy_id]
    if policy_id.startswith("model:"):
        model_name = policy_id.split("model:", 1)[1]
        ckpt_path = MODELS_DIR / f"{model_name}.pt"
        if not ckpt_path.exists():
            raise FileNotFoundError(f"Model checkpoint not found: {ckpt_path}")
        model, _meta = WTAPolicyValueNet.load(ckpt_path)
        return LearnedWTAPolicy(model)
    raise ValueError(f"Unknown policy '{policy_id}'")


def snapshot_frame(sim: Simulation) -> Dict[str, Any]:
    """Capture a lightweight JSON-serializable frame for Three.js playback."""
    st = sim.state
    return {
        "t": round(st.time, 2),
        "threats": [
            {
                "id": t.id,
                "type": t.threat_type.value,
                "pos": [round(float(x), 2) for x in t.position],
                "vel": [round(float(x), 1) for x in t.velocity],
                "dest": [round(float(x), 2) for x in t.destination],
                "value": t.value,
                "damage_cost": round(float(t.destination_damage_cost), 1),
                "target_site_id": t.target_site_id,
            }
            for t in st.threats
            if t.alive
        ],
        "interceptors": [
            {
                "id": i.id,
                "launcher_id": i.launcher_id,
                "target_id": i.target_id,
                "pos": [round(float(x), 2) for x in i.position],
                "seeker": bool(i.seeker_active),
            }
            for i in st.interceptors
            if i.alive
        ],
        "launchers": [
            {
                "id": l.id,
                "pos": [round(float(x), 2) for x in l.position],
                "mag": l.magazine_remaining,
                "cap": l.magazine_capacity,
                "ready": bool(l.can_fire(st.time)),
                "range": l.engagement_range,
            }
            for l in st.launchers
        ],
        "sites": [
            {
                "id": s.id,
                "name": s.name,
                "type": s.site_type,
                "pos": [round(float(x), 2) for x in s.position],
                "value": s.value,
                "hits": s.hits_taken,
            }
            for s in st.sites
        ],
        "metrics": st.scoreboard.to_dict(),
    }


def run_recorded_simulation(
    scenario_name: str = "mixed_salvo.yaml",
    policy_id: str = "greedy_cost_effective",
    objective: str = "balanced",
    doctrine: Optional[str] = None,
    salvo_size: Optional[int] = None,
    dt: float = 0.25,
    frame_stride: int = 4,
    seed: int = 42,
    save_log: bool = True,
    scenario_override: Optional[ScenarioConfig] = None,
) -> Dict[str, Any]:
    """Run a deterministic simulation and return summary, frames, and events."""
    if scenario_override is not None:
        scenario = copy.deepcopy(scenario_override)
        resolved_filename = f"{scenario.name}.yaml"
    else:
        scenario_path = SCENARIOS_DIR / scenario_name
        if not scenario_path.exists():
            raise FileNotFoundError(f"Scenario not found: {scenario_name}")
        scenario = copy.deepcopy(load_scenario(scenario_path))
        resolved_filename = scenario_name

    if doctrine:
        scenario.doctrine = doctrine
    if salvo_size is not None:
        scenario.salvo_size = salvo_size

    policy = resolve_policy(policy_id)
    weights: ObjectiveWeights = OBJECTIVE_PRESETS.get(objective, OBJECTIVE_PRESETS["balanced"])

    random.seed(seed)
    np.random.seed(seed)

    sim = Simulation(scenario=scenario, wta_policy=policy, dt=dt)
    frames: List[Dict[str, Any]] = [snapshot_frame(sim)]

    step_idx = 0
    while True:
        keep_going = sim.step()
        step_idx += 1
        if step_idx % frame_stride == 0 or not keep_going:
            frames.append(snapshot_frame(sim))
        if not keep_going:
            break

    sb = sim.state.scoreboard
    summary = sb.to_dict()
    reward = round(composite_reward(sb, weights), 2)

    log_file: Optional[str] = None
    if save_log:
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        safe_policy = policy_id.replace(":", "_")
        stem = Path(resolved_filename).stem
        out_path = LOGS_DIR / f"replay_{stem}_{safe_policy}.json"
        sb.export_events_json(str(out_path))
        log_file = out_path.name

    return {
        "scenario": {
            "filename": resolved_filename,
            "name": scenario.name,
            "description": scenario.description,
            "duration": scenario.duration,
            "doctrine": scenario.doctrine,
            "salvo_size": scenario.salvo_size,
            "sites": scenario.sites,
            "launchers": scenario.launchers,
            "radars": scenario.radars,
            "waves": scenario.waves,
            "interceptor_config": scenario.interceptor_config,
        },
        "policy": policy_id,
        "objective": objective,
        "summary": summary,
        "composite_reward": reward,
        "frames": frames,
        "events": sb.events,
        "log_file": log_file,
    }
