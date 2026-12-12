"""Unit tests for Phase 2 WTA heuristics, state encoder, cost functions, and evaluation."""

from pathlib import Path

import numpy as np

from intercept.simulation.defence import InterceptorConfig, Launcher, RadarSite
from intercept.simulation.scenario import generate_random_scenario
from intercept.simulation.scoreboard import Scoreboard
from intercept.simulation.threats import ThreatSpawner, ThreatType
from intercept.simulation.world import WorldState
from intercept.wta.cost_functions import OBJECTIVE_PRESETS, composite_loss, composite_reward
from intercept.wta.evaluation import evaluate_baselines, format_comparison_table
from intercept.wta.heuristics import (
    HEURISTICS,
    greedy_cost_effective,
    highest_damage_first,
    highest_value_first,
    most_urgent_first,
    nearest_threat_first,
)
from intercept.wta.state_encoder import (
    GLOBAL_FEATURE_DIM,
    LAUNCHER_FEATURE_DIM,
    PAIRWISE_FEATURE_DIM,
    THREAT_FEATURE_DIM,
    StateEncoder,
)


def _make_world() -> WorldState:
    spawner = ThreatSpawner()
    # Close, low-value drone
    drone = spawner.create_threat(
        ThreatType.DRONE,
        origin=np.array([10.0, 0.0, 1.0]),
        destination=np.array([0.0, 0.0, 0.0]),
        threat_id="T_DRONE",
    )
    # Farther, high-value, high-damage ICBM
    icbm = spawner.create_threat(
        ThreatType.ICBM,
        origin=np.array([80.0, 0.0, 50.0]),
        destination=np.array([0.0, 0.0, 0.0]),
        threat_id="T_ICBM",
    )
    l1 = Launcher(
        id="L1",
        position=np.array([0.0, 0.0, 0.0]),
        magazine_capacity=5,
        magazine_remaining=5,
        reload_time=5.0,
        engagement_range=150.0,
    )
    r1 = RadarSite(
        id="R1",
        position=np.array([0.0, 0.0, 0.0]),
        max_range=300.0,
        detection_probability=1.0,
        max_tracks=10,
        active_tracks=["T_DRONE", "T_ICBM"],
    )
    return WorldState(
        time=10.0,
        threats=[drone, icbm],
        launchers=[l1],
        radars=[r1],
        interceptor_config=InterceptorConfig(
            speed=1500.0, cost=2.0, kill_probability=0.8, seeker_range=15.0, max_range=150.0
        ),
    )


def test_nearest_threat_first():
    world = _make_world()
    assert nearest_threat_first(world) == [("L1", "T_DRONE")]


def test_highest_value_first():
    world = _make_world()
    assert highest_value_first(world) == [("L1", "T_ICBM")]


def test_highest_damage_first():
    world = _make_world()
    assert highest_damage_first(world) == [("L1", "T_ICBM")]


def test_most_urgent_first():
    world = _make_world()
    # ICBM (7000 m/s over ~94km = ~13s) arrives far sooner than drone (80 m/s over 10km = 125s)
    assert most_urgent_first(world) == [("L1", "T_ICBM")]


def test_greedy_cost_effective():
    world = _make_world()
    assignments = greedy_cost_effective(world)
    assert assignments == [("L1", "T_ICBM")]


def test_all_five_heuristics_registered():
    assert len(HEURISTICS) == 5


def test_state_encoder_shapes_and_mask():
    world = _make_world()
    encoder = StateEncoder(max_threats=6, max_launchers=2)
    encoded = encoder.encode(world)

    assert encoded.threat_features.shape == (6, THREAT_FEATURE_DIM)
    assert encoded.launcher_features.shape == (2, LAUNCHER_FEATURE_DIM)
    assert encoded.pairwise_features.shape == (2, 6, PAIRWISE_FEATURE_DIM)
    assert encoded.global_features.shape == (GLOBAL_FEATURE_DIM,)
    assert encoded.action_mask.shape == (2, 6)
    assert encoded.flatten().shape == (encoder.flat_dim,)
    # L1 can engage both tracked threats
    assert encoded.action_mask[0, 0] is np.True_ or bool(encoded.action_mask[0, 0])
    assert encoded.action_mask[0, 1] is np.True_ or bool(encoded.action_mask[0, 1])


def test_cost_functions():
    sb = Scoreboard(damage_incurred=100.0, interceptor_cost_total=10.0, attacker_value_destroyed=50.0)
    w = OBJECTIVE_PRESETS["balanced"]
    reward = composite_reward(sb, w)
    assert np.isclose(reward, -0.6 * 100.0 - 0.3 * 10.0 + 0.1 * 50.0)
    assert np.isclose(composite_loss(sb, w), -reward)


def test_evaluate_baselines_and_table():
    scenarios = [generate_random_scenario("easy", seed=7), generate_random_scenario("easy", seed=8)]
    results = evaluate_baselines(scenarios=scenarios, dt=0.5, seed=7)
    assert len(results) == 6  # do_nothing + 5 heuristics
    table = format_comparison_table(results)
    assert "greedy_cost_effective" in table
    assert "nearest_threat_first" in table
