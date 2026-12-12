"""Unit tests for Phase 4 multi-objective Pareto and experiment utilities."""

from pathlib import Path

from intercept.wta.experiments import (
    ParetoPoint,
    compare_doctrines,
    generate_research_report,
    generate_simplex_grid,
    mark_pareto_frontier,
    run_threat_mix_sensitivity,
)


def test_generate_simplex_grid():
    grid = generate_simplex_grid(step=0.5)
    assert len(grid) == 6
    for w in grid:
        assert abs((w.alpha + w.beta + w.gamma) - 1.0) < 1e-6


def test_mark_pareto_frontier():
    pts = [
        ParetoPoint(1.0, 0.0, 0.0, "dominated", defence_score=0.5, cost=20.0, value_destroyed_pct=0.2, leak_rate=0.5, composite_reward=-10.0),
        ParetoPoint(1.0, 0.0, 0.0, "best_def", defence_score=0.9, cost=10.0, value_destroyed_pct=0.8, leak_rate=0.1, composite_reward=-2.0),
        ParetoPoint(0.0, 1.0, 0.0, "zero_cost", defence_score=0.2, cost=0.0, value_destroyed_pct=0.0, leak_rate=0.8, composite_reward=0.0),
    ]
    marked = mark_pareto_frontier(pts)
    status = {p.policy_name: p.is_pareto_optimal for p in marked}
    assert status["dominated"] is False
    assert status["best_def"] is True
    assert status["zero_cost"] is True


def test_compare_doctrines_and_report(tmp_path):
    doctrines = compare_doctrines(dt=0.5, seed=7)
    assert "shoot_look_shoot" in doctrines
    assert "shoot_shoot" in doctrines
    sensitivity = run_threat_mix_sensitivity(dt=0.5, seed=7)
    assert set(sensitivity.keys()) == {"ICBM", "CRUISE", "DRONE", "FIGHTER"}

    md_out = tmp_path / "report.md"
    json_out = tmp_path / "data.json"
    generate_research_report([], doctrines, sensitivity, [], output_md=md_out, output_json=json_out)
    assert md_out.exists()
    assert json_out.exists()
