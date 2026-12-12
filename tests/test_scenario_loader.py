"""Unit tests for scenario YAML loading, custom scenario building, and random generation."""

from pathlib import Path

import numpy as np

try:
    import pytest  # type: ignore
except ImportError:  # pragma: no cover
    pytest = None

from intercept.simulation.scenario import (
    build_custom_scenario,
    generate_random_scenario,
    load_scenario,
    save_scenario,
)
from intercept.simulation.world import Simulation
from intercept.wta.heuristics import highest_damage_first

SCENARIO_PATH = Path(__file__).resolve().parent.parent / "intercept" / "config" / "scenarios" / "mixed_salvo.yaml"


def test_load_scenario_mixed_salvo():
    cfg = load_scenario(SCENARIO_PATH)
    assert cfg.name == "mixed_salvo_01"
    assert cfg.duration == 300.0
    assert len(cfg.launchers) == 3
    assert len(cfg.radars) == 1
    assert len(cfg.sites) == 3
    assert cfg.salvo_size == 2
    assert cfg.doctrine == "shoot_look_shoot"
    assert len(cfg.waves) == 2


def test_generate_random_scenario(difficulty: str = "medium"):
    domains = [difficulty] if pytest is not None else ["easy", "medium", "hard"]
    for diff in domains:
        cfg = generate_random_scenario(difficulty=diff, seed=123)
        assert cfg.duration > 0
        assert len(cfg.launchers) >= 1
        assert len(cfg.radars) >= 1
        assert len(cfg.sites) >= 1
        assert len(cfg.waves) >= 1
        assert cfg.salvo_size in (1, 2)


if pytest is not None:
    test_generate_random_scenario = pytest.mark.parametrize("difficulty", ["easy", "medium", "hard"])(
        test_generate_random_scenario
    )


def test_build_and_save_custom_scenario_with_sites(tmp_path):
    cfg = build_custom_scenario(
        name="Alpha Defense",
        duration=240.0,
        sites=[
            {"id": "S1", "name": "Main HQ", "type": "HEADQUARTERS", "position": [0.0, 0.0, 0.0], "value": 1200.0},
            {"id": "S2", "name": "Forward Strip", "type": "AIRSTRIP", "position": [30.0, 10.0, 0.0], "value": 400.0},
        ],
        launchers=[
            {"id": "L1", "position": [0.0, 0.0, 0.0], "magazine": 8, "reload_time": 4.0, "engagement_range": 160.0},
        ],
        radars=[
            {"id": "R1", "position": [0.0, 0.0, 0.0], "max_range": 320.0, "detection_probability": 1.0, "max_tracks": 20},
        ],
        attackers=[
            {"type": "CRUISE", "count": 1, "target_site": "S1", "bearing": "N", "distance_km": 60.0, "spawn_time": 0.0},
            {"type": "CRUISE", "count": 1, "target_site": "S2", "bearing": "E", "distance_km": 60.0, "spawn_time": 0.0},
        ],
        salvo_size=1,
        doctrine="shoot_look_shoot",
    )

    out_yaml = tmp_path / "alpha_defense.yaml"
    save_scenario(cfg, out_yaml)
    reloaded = load_scenario(out_yaml)

    assert len(reloaded.sites) == 2
    assert reloaded.sites[0]["type"] == "HEADQUARTERS"
    assert reloaded.sites[0]["value"] == 1200.0

    # Verify site values scale threat destination_damage_cost and guide highest_damage_first
    sim = Simulation(reloaded, wta_policy=None, dt=0.5)
    sim.step()  # Spawns wave at t=0 and runs radar detection
    threats_by_site = {t.target_site_id: t for t in sim.state.threats}
    assert np.isclose(threats_by_site["S1"].destination_damage_cost, 200.0 * (1200.0 / 500.0))
    assert np.isclose(threats_by_site["S2"].destination_damage_cost, 200.0 * (400.0 / 500.0))

    assignments = highest_damage_first(sim.state)
    assert assignments == [("L1", threats_by_site["S1"].id)]
