"""Unit tests for Scoreboard economics tracking and JSON event export."""

import json

import numpy as np

from intercept.simulation.scoreboard import Scoreboard


def test_record_launch():
    sb = Scoreboard()
    sb.record_launch(2.5)
    sb.record_launch(2.5)
    assert sb.interceptors_fired == 2
    assert np.isclose(sb.interceptor_cost_total, 5.0)


def test_record_kill_and_leak():
    sb = Scoreboard()
    sb.record_threat_spawned(value=100.0, damage_cost=500.0)
    sb.record_threat_spawned(value=50.0, damage_cost=100.0)
    sb.record_kill(100.0)
    sb.record_leak(100.0)

    assert sb.threats_total == 2
    assert sb.threats_destroyed == 1
    assert sb.threats_leaked == 1
    assert np.isclose(sb.attacker_value_destroyed, 100.0)
    assert np.isclose(sb.damage_incurred, 100.0)
    assert np.isclose(sb.leak_rate, 0.5)


def test_defence_score():
    sb = Scoreboard()
    sb.record_threat_spawned(value=100.0, damage_cost=400.0)
    sb.record_leak(100.0)
    assert np.isclose(sb.defence_score, 0.75)


def test_export_events_json(tmp_path):
    sb = Scoreboard()
    sb.record_threat_spawned(10.0, 50.0)
    sb.log_event(1.5, "spawn", threat_id="T0000")
    out_file = tmp_path / "events.json"
    sb.export_events_json(str(out_file))

    assert out_file.exists()
    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert "summary" in data
    assert "events" in data
    assert len(data["events"]) == 1
    assert data["events"][0]["threat_id"] == "T0000"
