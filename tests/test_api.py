"""Unit tests for the FastAPI backend routes."""

from intercept.api.app import app
from intercept.api.routes.replay import list_replays
from intercept.api.routes.scenarios import get_policies, get_scenario_detail, get_scenarios
from intercept.api.routes.simulation import compare_policies, run_simulation
from intercept.api.schemas import CompareRequest, SimulationRunRequest


def test_app_routes_registered():
    openapi_paths = set(app.openapi()["paths"].keys())
    assert "/api/health" in openapi_paths
    assert "/api/scenarios" in openapi_paths
    assert "/api/policies" in openapi_paths
    assert "/api/sim/run" in openapi_paths
    assert "/api/sim/compare" in openapi_paths
    assert "/api/replays" in openapi_paths
    assert "/api/training/start" in openapi_paths


def test_scenarios_and_policies():
    sc = get_scenarios()
    assert len(sc["scenarios"]) >= 4
    detail = get_scenario_detail("mixed_salvo.yaml")
    assert detail["name"] == "mixed_salvo_01"

    pol = get_policies()
    ids = {p["id"] for p in pol["policies"]}
    assert "greedy_cost_effective" in ids
    assert "do_nothing" in ids


def test_run_and_compare_simulation():
    res = run_simulation(
        SimulationRunRequest(
            scenario_name="basic_icbm.yaml",
            policy="greedy_cost_effective",
            dt=0.5,
            frame_stride=2,
            save_log=False,
        )
    )
    assert len(res["frames"]) > 1
    assert "summary" in res
    assert "composite_reward" in res

    cmp = compare_policies(
        CompareRequest(
            scenario_name="basic_icbm.yaml",
            policy_a="greedy_cost_effective",
            policy_b="nearest_threat_first",
            dt=0.5,
            frame_stride=4,
        )
    )
    assert "a" in cmp and "b" in cmp
    assert isinstance(list_replays()["replays"], list)
