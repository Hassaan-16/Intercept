"""Unit tests for kill probability and engagement resolution."""

import random

import numpy as np

from intercept.simulation.defence import Interceptor, InterceptorConfig
from intercept.simulation.engagement import (
    check_intercept_proximity,
    compute_pk,
    compute_salvo_pk,
    resolve_engagement,
)
from intercept.simulation.threats import ThreatSpawner, ThreatType


def test_compute_pk_in_range():
    pk = compute_pk(base_pk=0.8, distance=50.0, max_range=150.0, seeker_active=False, threat_type=ThreatType.DRONE)
    assert np.isclose(pk, 0.8 * 0.95)


def test_compute_pk_at_max_range_degraded():
    pk_close = compute_pk(0.8, distance=20.0, max_range=100.0, seeker_active=False, threat_type=ThreatType.CRUISE)
    pk_edge = compute_pk(0.8, distance=100.0, max_range=100.0, seeker_active=False, threat_type=ThreatType.CRUISE)
    assert pk_edge < pk_close
    assert np.isclose(pk_edge, 0.8 * 0.1 * 0.8)


def test_compute_pk_with_seeker_bonus():
    pk_off = compute_pk(0.7, distance=30.0, max_range=100.0, seeker_active=False, threat_type=ThreatType.FIGHTER)
    pk_on = compute_pk(0.7, distance=30.0, max_range=100.0, seeker_active=True, threat_type=ThreatType.FIGHTER)
    assert pk_on > pk_off
    assert np.isclose(pk_on, min(pk_off * 1.15, 0.99))


def test_salvo_pk():
    single = 0.5
    salvo2 = compute_salvo_pk(single, salvo_size=2)
    assert np.isclose(salvo2, 0.75)
    assert salvo2 > single


def test_resolve_engagement_deterministic_seed():
    spawner = ThreatSpawner()
    threat = spawner.create_threat(ThreatType.DRONE, np.array([10.0, 0.0, 1.0]), np.array([0.0, 0.0, 0.0]))
    cfg = InterceptorConfig(speed=1500.0, cost=2.0, kill_probability=0.9, seeker_range=15.0, max_range=150.0)
    interceptor = Interceptor(
        id="I1",
        launcher_id="L1",
        target_id=threat.id,
        position=np.array([10.2, 0.0, 1.0]),
        velocity=np.array([0.0, 0.0, 0.0]),
        config=cfg,
        seeker_active=True,
    )
    assert check_intercept_proximity(interceptor, threat, proximity_threshold=0.5)

    random.seed(42)
    result = resolve_engagement(interceptor, threat, salvo_size=2, current_time=12.5)
    assert result.interceptor_id == "I1"
    assert result.threat_id == threat.id
    assert result.time == 12.5
    assert 0.0 < result.pk <= 1.0
    assert isinstance(result.hit, bool)
