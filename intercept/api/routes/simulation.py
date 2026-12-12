"""REST routes for running simulations and side-by-side policy comparisons."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from intercept.api.runner import payload_to_scenario_config, run_recorded_simulation
from intercept.api.schemas import CompareRequest, SimulationRunRequest

router = APIRouter(prefix="/api/sim", tags=["simulation"])


@router.post("/run")
def run_simulation(req: SimulationRunRequest):
    """Execute a simulation (preset or inline custom) and return 3D playback frames."""
    try:
        override = (
            payload_to_scenario_config(req.custom_scenario, seed=req.seed)
            if req.custom_scenario is not None
            else None
        )
        return run_recorded_simulation(
            scenario_name=req.scenario_name,
            policy_id=req.policy,
            objective=req.objective,
            doctrine=req.doctrine,
            salvo_size=req.salvo_size,
            dt=req.dt,
            frame_stride=req.frame_stride,
            seed=req.seed,
            save_log=req.save_log,
            scenario_override=override,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/compare")
def compare_policies(req: CompareRequest):
    """Run two policies on identical scenario/seed for side-by-side comparison."""
    try:
        override = (
            payload_to_scenario_config(req.custom_scenario, seed=req.seed)
            if req.custom_scenario is not None
            else None
        )
        a = run_recorded_simulation(
            scenario_name=req.scenario_name,
            policy_id=req.policy_a,
            objective=req.objective,
            dt=req.dt,
            frame_stride=req.frame_stride,
            seed=req.seed,
            save_log=False,
            scenario_override=override,
        )
        b = run_recorded_simulation(
            scenario_name=req.scenario_name,
            policy_id=req.policy_b,
            objective=req.objective,
            dt=req.dt,
            frame_stride=req.frame_stride,
            seed=req.seed,
            save_log=False,
            scenario_override=override,
        )
        return {"a": a, "b": b}
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
