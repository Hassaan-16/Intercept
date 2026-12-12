"""Unit tests for scenario YAML loading and random generation."""

from pathlib import Path

import pytest

from intercept.simulation.scenario import generate_random_scenario, load_scenario

SCENARIO_PATH = Path(__file__).resolve().parent.parent / "intercept" / "config" / "scenarios" / "mixed_salvo.yaml"


def test_load_scenario_mixed_salvo():
    cfg = load_scenario(SCENARIO_PATH)
    assert cfg.name == "mixed_salvo_01"
    assert cfg.duration == 300.0
    assert len(cfg.launchers) == 3
    assert len(cfg.radars) == 1
    assert cfg.salvo_size == 2
    assert cfg.doctrine == "shoot_look_shoot"
    assert len(cfg.waves) == 2


@pytest.mark.parametrize("difficulty", ["easy", "medium", "hard"])
def test_generate_random_scenario(difficulty):
    cfg = generate_random_scenario(difficulty=difficulty, seed=123)
    assert cfg.duration > 0
    assert len(cfg.launchers) >= 1
    assert len(cfg.radars) >= 1
    assert len(cfg.waves) >= 1
    assert cfg.salvo_size in (1, 2)
