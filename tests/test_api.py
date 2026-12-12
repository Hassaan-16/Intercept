"""Unit tests for the FastAPI backend routes, including custom scenario authoring."""

from fastapi import HTTPException

from intercept.api.app import app
from intercept.api.routes.replay import list_replays
from intercept.api.routes.scenarios import (
    create_custom_scenario,
    delete_custom_scenario,
    get_builder_catalog,
    get_policies,
    get_scenario_detail,
    get_scenarios,
    preview_custom_scenario,
)
from intercept.api.routes.simulation import compare_policies, run_simulation
from intercept.api.schemas import (
    AttackerGroupInput,
    CompareRequest,
    CustomScenarioPayload,
    LauncherInput,
    RadarInput,
    SimulationRunRequest,
    SiteInput,
)


def test_app_routes_registered():
    openapi_paths = set(app.openapi()["paths"].keys())
    assert "/api/health" in openapi_paths
    assert "/api/catalog" in openapi_paths
    assert "/api/scenarios" in openapi_paths
    assert "/api/scenarios/preview" in openapi_paths
    assert "/api/policies" in openapi_paths
    assert "/api/sim/run" in openapi_paths
    assert "/api/sim/compare" in openapi_paths
    assert "/api/replays" in openapi_paths
    assert "/api/training/start" in openapi_paths


def test_scenarios_and_policies():
    cat = get_builder_catalog()
    site_types = {s["type"] for s in cat["site_types"]}
    assert {"HEADQUARTERS", "AIRSTRIP", "BASE"}.issubset(site_types)

    sc = get_scenarios()
    assert len(sc["scenarios"]) >= 4
    detail = get_scenario_detail("mixed_salvo.yaml")
    assert detail["name"] == "mixed_salvo_01"
    assert len(detail["sites"]) == 3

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


def test_custom_scenario_crud_and_inline_run():
    payload = CustomScenarioPayload(
        name="unit_test_custom_sector",
        duration=160.0,
        sites=[
            SiteInput(id="S1", name="HQ Bunker", type="HEADQUARTERS", position=[0.0, 0.0, 0.0], value=1000.0),
            SiteInput(id="S2", name="South Airstrip", type="AIRSTRIP", position=[20.0, -15.0, 0.0], value=600.0),
        ],
        launchers=[
            LauncherInput(id="L1", position=[5.0, 0.0, 0.0], magazine=8, reload_time=3.0, engagement_range=150.0),
        ],
        radars=[
            RadarInput(id="R1", position=[0.0, 0.0, 0.0], max_range=300.0, detection_probability=0.98, max_tracks=20),
        ],
        attackers=[
            AttackerGroupInput(type="DRONE", count=2, target_site="S1", bearing="N", distance_km=50.0, spawn_time=0.0),
            AttackerGroupInput(type="CRUISE", count=1, target_site="S2", bearing="E", distance_km=70.0, spawn_time=5.0),
        ],
        salvo_size=1,
        doctrine="shoot_look_shoot",
    )

    preview = preview_custom_scenario(payload)
    assert preview["total_threats"] == 3
    assert len(preview["sites"]) == 2

    saved = create_custom_scenario(payload)
    filename = saved["filename"]
    assert filename == "unit_test_custom_sector.yaml"
    assert saved["is_custom"] is True

    try:
        # Run inline custom simulation and verify site telemetry is included in frames
        sim_res = run_simulation(
            SimulationRunRequest(
                custom_scenario=payload,
                policy="highest_damage_first",
                dt=0.5,
                frame_stride=4,
                save_log=False,
            )
        )
        assert len(sim_res["frames"]) > 1
        assert len(sim_res["frames"][0]["sites"]) == 2
        assert sim_res["summary"]["threats_total"] == 3

        # Built-in presets cannot be deleted
        blocked = False
        try:
            delete_custom_scenario("mixed_salvo.yaml")
        except HTTPException as exc:
            blocked = exc.status_code == 400
        assert blocked
    finally:
        deleted = delete_custom_scenario(filename)
        assert deleted["deleted"] == filename
