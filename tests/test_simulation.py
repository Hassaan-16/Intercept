"""Integration tests for the headless Simulation loop."""

from pathlib import Path

import numpy as np

from intercept.simulation.scenario import ScenarioConfig
from intercept.simulation.world import Simulation, create_simulation_from_file

SCENARIOS_DIR = Path(__file__).resolve().parent.parent / "intercept" / "config" / "scenarios"


def _simple_nearest_policy(world_state):
    """Simple test WTA policy: fire each ready launcher at the nearest alive threat."""
    assignments = []
    threats = world_state.get_active_threats()
    if not threats:
        return assignments
    for launcher in world_state.launchers:
        if not launcher.can_fire(world_state.time):
            continue
        in_range = [t for t in threats if launcher.in_range(t.position)]
        if not in_range:
            continue
        nearest = min(in_range, key=lambda t: np.linalg.norm(t.position - launcher.position))
        assignments.append((launcher.id, nearest.id))
    return assignments


def test_simulation_runs_to_completion():
    sim = create_simulation_from_file(SCENARIOS_DIR / "basic_icbm.yaml", wta_policy=None, dt=0.2)
    sb = sim.run_headless()
    assert sb.threats_total == 3
    assert sb.threats_leaked == 3
    assert sb.threats_destroyed == 0


def test_threats_leak_with_no_defence():
    cfg = ScenarioConfig(
        name="no_def",
        description="No launchers",
        duration=200.0,
        interceptor_config={
            "speed": 1500.0,
            "cost": 2.0,
            "kill_probability": 0.7,
            "seeker_range": 15.0,
            "max_range": 150.0,
        },
        launchers=[],
        radars=[],
        salvo_size=1,
        doctrine="shoot_look_shoot",
        waves=[
            {
                "time": 0.0,
                "threats": [
                    {
                        "type": "ICBM",
                        "count": 2,
                        "origin": [50.0, 0.0, 10.0],
                        "destination": [0.0, 0.0, 0.0],
                    }
                ],
            }
        ],
        objective={"alpha": 1.0, "beta": 0.0, "gamma": 0.0},
    )
    sb = Simulation(cfg).run()
    assert sb.threats_total == 2
    assert sb.threats_leaked == 2
    assert sb.damage_incurred > 0


def test_scoreboard_updated_with_policy():
    sim = create_simulation_from_file(
        SCENARIOS_DIR / "drone_wave.yaml",
        wta_policy=_simple_nearest_policy,
        dt=0.2,
    )
    sb = sim.run_headless(max_steps=600)
    assert sb.threats_total >= 5
    assert sb.interceptors_fired > 0
    assert sb.interceptor_cost_total > 0
    assert len(sb.events) > 0
