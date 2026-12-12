"""Point-mass kinematics and proportional navigation guidance.

All positions are in kilometres (km) and all velocities are in metres per second (m/s).
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from intercept.simulation.defence import Interceptor
    from intercept.simulation.threats import Threat

# Navigation constant for proportional navigation (dimensionless, typically 3-5)
NAV_CONSTANT = 4.0

# Maximum lateral acceleration cap for interceptors (m/s^2)
MAX_LATERAL_ACCEL = 300.0


def compute_distance(pos_a: np.ndarray, pos_b: np.ndarray) -> float:
    """Compute Euclidean distance between two 3D positions in km."""
    a = np.asarray(pos_a, dtype=np.float64)
    b = np.asarray(pos_b, dtype=np.float64)
    return float(np.linalg.norm(b - a))


def update_threat_position(threat: Threat, dt: float, current_time: float | None = None) -> bool:
    """Advance a threat along its pre-computed waypoint trajectory.

    Uses linear interpolation between consecutive waypoints based on
    elapsed time since ``threat.spawn_time``.

    Args:
        threat: Threat instance to advance.
        dt: Physics timestep in seconds.
        current_time: Optional absolute simulation time in seconds. When
            omitted, advances by ``dt`` from the current segment position.

    Returns:
        True if the threat has reached its final waypoint (destination).
    """
    if not threat.alive or not threat.trajectory:
        return False

    if len(threat.trajectory) == 1:
        threat.position = threat.trajectory[0].position.copy()
        threat.velocity = np.zeros(3, dtype=np.float64)
        return True

    if current_time is not None:
        elapsed = max(0.0, current_time - threat.spawn_time)
    else:
        # Advance based on current speed and dt along the current trajectory
        current_idx = min(threat.trajectory_index, len(threat.trajectory) - 2)
        wp_start = threat.trajectory[current_idx]
        wp_end = threat.trajectory[current_idx + 1]
        seg_vec = wp_end.position - wp_start.position
        seg_len_km = float(np.linalg.norm(seg_vec))
        seg_dt = max(wp_end.time - wp_start.time, 1e-9)

        step_km = (threat.speed * dt) / 1000.0
        to_end = wp_end.position - threat.position
        dist_to_end_km = float(np.linalg.norm(to_end))

        while step_km >= dist_to_end_km and current_idx < len(threat.trajectory) - 2:
            step_km -= dist_to_end_km
            current_idx += 1
            threat.position = threat.trajectory[current_idx].position.copy()
            wp_start = threat.trajectory[current_idx]
            wp_end = threat.trajectory[current_idx + 1]
            seg_vec = wp_end.position - wp_start.position
            seg_len_km = float(np.linalg.norm(seg_vec))
            seg_dt = max(wp_end.time - wp_start.time, 1e-9)
            to_end = wp_end.position - threat.position
            dist_to_end_km = float(np.linalg.norm(to_end))

        threat.trajectory_index = current_idx
        if current_idx == len(threat.trajectory) - 2 and step_km >= dist_to_end_km:
            threat.position = threat.trajectory[-1].position.copy()
            if seg_len_km > 1e-9:
                threat.velocity = (seg_vec * 1000.0) / seg_dt
            else:
                threat.velocity = np.zeros(3, dtype=np.float64)
            return True

        if dist_to_end_km > 1e-9:
            direction = to_end / dist_to_end_km
            threat.position = threat.position + direction * step_km
            threat.velocity = (seg_vec * 1000.0) / seg_dt if seg_len_km > 1e-9 else direction * threat.speed
        return False

    total_time = threat.trajectory[-1].time
    if elapsed >= total_time:
        prev_wp = threat.trajectory[-2]
        last_wp = threat.trajectory[-1]
        threat.position = last_wp.position.copy()
        seg_dt = max(last_wp.time - prev_wp.time, 1e-9)
        threat.velocity = ((last_wp.position - prev_wp.position) * 1000.0) / seg_dt
        threat.trajectory_index = len(threat.trajectory) - 1
        return True

    idx = threat.trajectory_index
    while idx < len(threat.trajectory) - 2 and threat.trajectory[idx + 1].time <= elapsed:
        idx += 1
    threat.trajectory_index = idx

    wp_a = threat.trajectory[idx]
    wp_b = threat.trajectory[idx + 1]
    seg_dt = max(wp_b.time - wp_a.time, 1e-9)
    frac = float(np.clip((elapsed - wp_a.time) / seg_dt, 0.0, 1.0))

    threat.position = wp_a.position + frac * (wp_b.position - wp_a.position)
    threat.velocity = ((wp_b.position - wp_a.position) * 1000.0) / seg_dt
    return False


def update_interceptor_position(
    interceptor: Interceptor,
    target_position: np.ndarray,
    dt: float,
    target_velocity: np.ndarray | None = None,
    nav_constant: float = NAV_CONSTANT,
    max_accel: float = MAX_LATERAL_ACCEL,
) -> None:
    """Update an interceptor's velocity and position using proportional navigation.

    Computes the line-of-sight (LOS) rotation rate and applies a lateral
    acceleration command ``a = N * V_c * (omega x r_hat)``, capped by
    ``max_accel``. Speed is maintained at ``interceptor.config.speed`` after
    steering. Activates the terminal seeker once within ``seeker_range``.

    Args:
        interceptor: Interceptor instance to update.
        target_position: Target [x, y, z] position in km.
        dt: Physics timestep in seconds.
        target_velocity: Optional target [vx, vy, vz] velocity in m/s.
        nav_constant: Proportional navigation gain N.
        max_accel: Maximum lateral acceleration in m/s^2.
    """
    if not interceptor.alive or dt <= 0.0:
        return

    target_pos = np.asarray(target_position, dtype=np.float64)
    target_vel = (
        np.asarray(target_velocity, dtype=np.float64)
        if target_velocity is not None
        else np.zeros(3, dtype=np.float64)
    )

    rel_pos_m = (target_pos - interceptor.position) * 1000.0
    dist_m = float(np.linalg.norm(rel_pos_m))
    speed = interceptor.config.speed

    if dist_m > 1e-6:
        los_hat = rel_pos_m / dist_m
        rel_vel = target_vel - interceptor.velocity
        # Closing velocity (positive when closing on target)
        closing_vel = -float(np.dot(rel_vel, los_hat))

        # Angular rotation rate of LOS vector: omega = (r x v) / |r|^2
        omega = np.cross(rel_pos_m, rel_vel) / (dist_m * dist_m)

        # Proportional navigation acceleration perpendicular to LOS
        accel = nav_constant * max(closing_vel, speed * 0.5) * np.cross(omega, los_hat)
        accel_mag = float(np.linalg.norm(accel))
        if accel_mag > max_accel:
            accel = accel * (max_accel / accel_mag)

        new_vel = interceptor.velocity + accel * dt
        new_speed = float(np.linalg.norm(new_vel))

        if new_speed < 1e-6:
            new_vel = los_hat * speed
        else:
            # Blend slight direct steering when LOS rate is tiny (initial launch/head-on)
            vel_hat = new_vel / new_speed
            if accel_mag < 1e-3:
                blended = vel_hat + 0.1 * (los_hat - vel_hat)
                blended_norm = float(np.linalg.norm(blended))
                vel_hat = blended / blended_norm if blended_norm > 1e-6 else los_hat
            new_vel = vel_hat * speed

        interceptor.velocity = new_vel
        interceptor.position = interceptor.position + (interceptor.velocity * dt) / 1000.0

    # Check terminal seeker radar activation
    interceptor.activate_seeker(target_pos)


def compute_time_to_impact(threat: Threat) -> float:
    """Estimate remaining seconds until a threat reaches its destination."""
    if not threat.alive:
        return float("inf")
    speed = threat.speed
    if speed <= 1e-6:
        return float("inf")
    dist_km = threat.distance_to_destination()
    return (dist_km * 1000.0) / speed


def compute_intercept_time(
    launcher_pos: np.ndarray,
    target_pos: np.ndarray,
    target_vel: np.ndarray,
    interceptor_speed: float,
) -> float:
    """Solve constant-velocity lead-pursuit intercept time in seconds.

    Solves ``|(r + v * t)| = s * t`` for the smallest positive root ``t``.

    Args:
        launcher_pos: Launcher [x, y, z] position in km.
        target_pos: Target [x, y, z] position in km.
        target_vel: Target [vx, vy, vz] velocity in m/s.
        interceptor_speed: Interceptor speed in m/s.

    Returns:
        Estimated intercept time in seconds, or ``float('inf')`` if unreachable.
    """
    if interceptor_speed <= 1e-6:
        return float("inf")

    r = (np.asarray(target_pos, dtype=np.float64) - np.asarray(launcher_pos, dtype=np.float64)) * 1000.0
    v = np.asarray(target_vel, dtype=np.float64)
    s = float(interceptor_speed)

    a = float(np.dot(v, v)) - s * s
    b = 2.0 * float(np.dot(r, v))
    c = float(np.dot(r, r))

    if c <= 1e-9:
        return 0.0

    if abs(a) < 1e-9:
        if abs(b) < 1e-9:
            return float("inf")
        t = -c / b
        return t if t >= 0.0 else float("inf")

    disc = b * b - 4.0 * a * c
    if disc < 0.0:
        return float("inf")

    sqrt_disc = math.sqrt(disc)
    t1 = (-b - sqrt_disc) / (2.0 * a)
    t2 = (-b + sqrt_disc) / (2.0 * a)
    candidates = [t for t in (t1, t2) if t >= 0.0]
    return min(candidates) if candidates else float("inf")


def can_intercept_in_time(
    launcher_pos: np.ndarray,
    target_pos: np.ndarray,
    target_vel: np.ndarray,
    interceptor_speed: float,
    time_to_impact: float,
) -> bool:
    """Return True if an interceptor can reach the target before impact."""
    t_int = compute_intercept_time(launcher_pos, target_pos, target_vel, interceptor_speed)
    return t_int <= time_to_impact
