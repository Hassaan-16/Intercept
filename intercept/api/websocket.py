"""WebSocket endpoint for live frame-by-frame simulation streaming."""

from __future__ import annotations

import asyncio
import random

import numpy as np
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from intercept.api.runner import (
    SCENARIOS_DIR,
    payload_to_scenario_config,
    resolve_policy,
    snapshot_frame,
)
from intercept.api.schemas import CustomScenarioPayload
from intercept.simulation.scenario import load_scenario
from intercept.simulation.world import Simulation

router = APIRouter()


@router.websocket("/ws/sim")
async def websocket_simulation(ws: WebSocket):
    """Stream simulation frames live over WebSocket."""
    await ws.accept()
    try:
        params = await ws.receive_json()
        scenario_name = params.get("scenario_name", "mixed_salvo.yaml")
        custom_raw = params.get("custom_scenario")
        policy_id = params.get("policy", "greedy_cost_effective")
        dt = float(params.get("dt", 0.25))
        frame_stride = int(params.get("frame_stride", 4))
        seed = int(params.get("seed", 42))

        if custom_raw:
            scenario = payload_to_scenario_config(CustomScenarioPayload(**custom_raw), seed=seed)
        else:
            scenario = load_scenario(SCENARIOS_DIR / scenario_name)
        policy = resolve_policy(policy_id)

        random.seed(seed)
        np.random.seed(seed)
        sim = Simulation(scenario=scenario, wta_policy=policy, dt=dt)

        step_idx = 0
        await ws.send_json({"type": "frame", "data": snapshot_frame(sim)})
        while True:
            keep_going = sim.step()
            step_idx += 1
            if step_idx % frame_stride == 0 or not keep_going:
                await ws.send_json({"type": "frame", "data": snapshot_frame(sim)})
                await asyncio.sleep(0.02)
            if not keep_going:
                break

        await ws.send_json({
            "type": "done",
            "summary": sim.state.scoreboard.to_dict(),
            "events": sim.state.scoreboard.events,
        })
    except WebSocketDisconnect:
        return
    except Exception as exc:
        await ws.send_json({"type": "error", "detail": str(exc)})
