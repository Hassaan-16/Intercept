"""Unit tests for the point-mass kinematics and guidance physics module."""

import numpy as np

from intercept.simulation.defence import Interceptor, InterceptorConfig
from intercept.simulation.physics import (
    can_intercept_in_time,
    compute_distance,
    compute_intercept_time,
    compute_time_to_impact,
    update_interceptor_position,
    update_threat_position,
)
from intercept.simulation.threats import ThreatSpawner, ThreatType


def test_compute_distance():
    a = np.array([0.0, 0.0, 0.0])
    b = np.array([3.0, 4.0, 0.0])
    assert np.isclose(compute_distance(a, b), 5.0)


def test_update_threat_position_advances():
    spawner = ThreatSpawner()
    threat = spawner.create_threat(
        ThreatType.DRONE,
        origin=np.array([0.0, 100.0, 1.0]),
        destination=np.array([0.0, 0.0, 0.0]),
    )
    start_dist = threat.distance_to_destination()
    reached = update_threat_position(threat, dt=1.0, current_time=10.0)
    assert not reached
    assert threat.distance_to_destination() < start_dist


def test_update_threat_position_reaches_destination():
    spawner = ThreatSpawner()
    threat = spawner.create_threat(
        ThreatType.ICBM,
        origin=np.array([10.0, 0.0, 5.0]),
        destination=np.array([0.0, 0.0, 0.0]),
    )
    reached = update_threat_position(threat, dt=0.1, current_time=999.0)
    assert reached
    np.testing.assert_allclose(threat.position, threat.destination, atol=1e-6)


def test_update_interceptor_position_moves_toward_target():
    cfg = InterceptorConfig(speed=1500.0, cost=2.0, kill_probability=0.7, seeker_range=15.0, max_range=150.0)
    interceptor = Interceptor(
        id="I0",
        launcher_id="L1",
        target_id="T0",
        position=np.array([0.0, 0.0, 0.0]),
        velocity=np.array([1500.0, 0.0, 0.0]),
        config=cfg,
    )
    target = np.array([10.0, 0.0, 0.0])
    d0 = interceptor.distance_to_target(target)
    update_interceptor_position(interceptor, target, dt=1.0)
    assert interceptor.distance_to_target(target) < d0
    assert interceptor.seeker_active is True


def test_compute_time_to_impact():
    spawner = ThreatSpawner()
    threat = spawner.create_threat(
        ThreatType.DRONE,
        origin=np.array([0.0, 8.0, 0.0]),
        destination=np.array([0.0, 0.0, 0.0]),
    )
    # 8 km at 80 m/s = 100 s
    assert np.isclose(compute_time_to_impact(threat), 100.0, rtol=1e-3)


def test_can_intercept_in_time():
    launcher = np.array([0.0, 0.0, 0.0])
    target = np.array([50.0, 0.0, 0.0])
    target_vel = np.array([-100.0, 0.0, 0.0])
    assert can_intercept_in_time(launcher, target, target_vel, interceptor_speed=1500.0, time_to_impact=500.0)
    t_int = compute_intercept_time(launcher, target, target_vel, interceptor_speed=1500.0)
    assert 0.0 < t_int < 50.0
    assert not can_intercept_in_time(launcher, target, target_vel, interceptor_speed=1500.0, time_to_impact=1.0)
