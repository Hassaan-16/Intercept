"""Threat types, data models, and spawner for the Intercept simulation."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional

import numpy as np


class ThreatType(Enum):
    """Classification of incoming aerial threats."""
    ICBM = "ICBM"
    CRUISE = "CRUISE"
    DRONE = "DRONE"
    FIGHTER = "FIGHTER"


@dataclass
class Waypoint:
    """A point along a threat's pre-computed trajectory.

    Attributes:
        position: [x, y, z] coordinates in km.
        time: Seconds from scenario start when this waypoint is reached.
    """
    position: np.ndarray
    time: float

    def __post_init__(self):
        self.position = np.asarray(self.position, dtype=np.float64)


# Default parameters per threat type
THREAT_DEFAULTS: Dict[ThreatType, dict] = {
    ThreatType.ICBM: {
        "speed": 7000.0,         # m/s
        "altitude": 100.0,       # km (start)
        "rcs": 0.01,             # m²
        "value": 100.0,
        "damage_cost": 500.0,
    },
    ThreatType.CRUISE: {
        "speed": 300.0,
        "altitude": 2.0,
        "rcs": 0.1,
        "value": 40.0,
        "damage_cost": 200.0,
    },
    ThreatType.DRONE: {
        "speed": 80.0,
        "altitude": 1.0,
        "rcs": 0.5,
        "value": 10.0,
        "damage_cost": 50.0,
    },
    ThreatType.FIGHTER: {
        "speed": 600.0,
        "altitude": 10.0,
        "rcs": 3.0,
        "value": 60.0,
        "damage_cost": 150.0,
    },
}


@dataclass
class Threat:
    """An incoming aerial threat tracked by the defence system.

    Attributes:
        id: Unique identifier.
        threat_type: Classification (ICBM, CRUISE, DRONE, FIGHTER).
        position: Current [x, y, z] in km.
        velocity: Current [vx, vy, vz] in m/s.
        trajectory: Pre-computed list of waypoints.
        value: Strategic value (reward for destroying).
        destination: Target location [x, y, z] in km.
        destination_damage_cost: Cost incurred if threat reaches destination.
        radar_cross_section: RCS in m², affects detectability.
        alive: Whether this threat is still active.
        trajectory_index: Index of the next waypoint to reach.
        spawn_time: Sim time when this threat was spawned.
    """
    id: str
    threat_type: ThreatType
    position: np.ndarray
    velocity: np.ndarray
    trajectory: List[Waypoint]
    value: float
    destination: np.ndarray
    destination_damage_cost: float
    radar_cross_section: float
    alive: bool = True
    trajectory_index: int = 0
    spawn_time: float = 0.0
    target_site_id: Optional[str] = None

    def __post_init__(self):
        self.position = np.asarray(self.position, dtype=np.float64)
        self.velocity = np.asarray(self.velocity, dtype=np.float64)
        self.destination = np.asarray(self.destination, dtype=np.float64)

    @property
    def speed(self) -> float:
        """Current speed in m/s."""
        return float(np.linalg.norm(self.velocity))

    def distance_to_destination(self) -> float:
        """Distance to destination in km."""
        return float(np.linalg.norm(self.destination - self.position))

    def has_reached_destination(self, threshold_km: float = 0.5) -> bool:
        """Check if threat is within threshold of its destination."""
        return self.distance_to_destination() < threshold_km


class ThreatSpawner:
    """Factory for creating threats with pre-computed trajectories."""

    def __init__(self):
        self._next_id = 0

    def _generate_id(self) -> str:
        """Generate a unique threat ID."""
        tid = f"T{self._next_id:04d}"
        self._next_id += 1
        return tid

    def generate_trajectory(
        self,
        origin: np.ndarray,
        destination: np.ndarray,
        speed: float,
        threat_type: ThreatType,
        num_points: int = 50,
    ) -> List[Waypoint]:
        """Generate a pre-computed trajectory from origin to destination.

        For ICBMs: parabolic arc in z (altitude).
        For others: straight line at constant altitude.

        Args:
            origin: Starting position [x, y, z] in km.
            destination: Target position [x, y, z] in km.
            speed: Travel speed in m/s.
            threat_type: Type of threat (affects trajectory shape).
            num_points: Number of waypoints to generate.

        Returns:
            List of Waypoint objects along the trajectory.
        """
        origin = np.asarray(origin, dtype=np.float64)
        destination = np.asarray(destination, dtype=np.float64)

        # Horizontal distance and total travel time
        displacement = destination - origin
        horizontal_disp = displacement.copy()
        horizontal_disp[2] = 0
        horizontal_dist_km = float(np.linalg.norm(horizontal_disp))
        total_dist_km = float(np.linalg.norm(displacement))

        if total_dist_km < 1e-6:
            return [Waypoint(position=origin.copy(), time=0.0)]

        # Speed is in m/s, distance in km → time in seconds
        total_time = (total_dist_km * 1000.0) / speed

        waypoints = []
        for i in range(num_points + 1):
            t_frac = i / num_points
            t_sec = t_frac * total_time

            if threat_type == ThreatType.ICBM:
                # Parabolic arc: z peaks at midpoint then descends to destination
                xy = origin[:2] + t_frac * (destination[:2] - origin[:2])
                # Parabola: z = z_start + (z_end - z_start)*t + 4*h*t*(1-t)
                z_start = origin[2]
                z_end = destination[2]
                arc_height = max(z_start, 50.0)  # Minimum arc height 50km
                z = z_start + (z_end - z_start) * t_frac + 4 * arc_height * t_frac * (1 - t_frac)
                pos = np.array([xy[0], xy[1], max(z, 0.0)])
            else:
                # Straight line from origin to destination
                pos = origin + t_frac * displacement

            waypoints.append(Waypoint(position=pos, time=t_sec))

        return waypoints

    def create_threat(
        self,
        threat_type: ThreatType,
        origin: np.ndarray,
        destination: np.ndarray,
        threat_id: Optional[str] = None,
        spawn_time: float = 0.0,
        damage_cost: Optional[float] = None,
        value: Optional[float] = None,
        target_site_id: Optional[str] = None,
    ) -> Threat:
        """Create a single threat with a pre-computed trajectory.

        Args:
            threat_type: Type of threat.
            origin: Starting position [x, y, z] in km.
            destination: Target position [x, y, z] in km.
            threat_id: Optional custom ID; auto-generated if None.
            spawn_time: Simulation time when this threat appears.
            damage_cost: Optional override for destination damage cost.
            value: Optional override for strategic value of destroying this threat.
            target_site_id: Optional ID of the defended site being targeted.

        Returns:
            Configured Threat instance at its origin.
        """
        origin = np.asarray(origin, dtype=np.float64)
        destination = np.asarray(destination, dtype=np.float64)

        defaults = THREAT_DEFAULTS[threat_type]
        speed = defaults["speed"]

        trajectory = self.generate_trajectory(origin, destination, speed, threat_type)

        # Initial velocity: direction toward destination, at speed
        direction = destination - origin
        dist = np.linalg.norm(direction)
        if dist > 1e-6:
            velocity = (direction / dist) * speed
        else:
            velocity = np.zeros(3)

        resolved_damage = float(damage_cost) if damage_cost is not None else float(defaults["damage_cost"])
        resolved_value = float(value) if value is not None else float(defaults["value"])

        return Threat(
            id=threat_id or self._generate_id(),
            threat_type=threat_type,
            position=origin.copy(),
            velocity=velocity,
            trajectory=trajectory,
            value=resolved_value,
            destination=destination.copy(),
            destination_damage_cost=resolved_damage,
            radar_cross_section=defaults["rcs"],
            spawn_time=spawn_time,
            target_site_id=target_site_id,
        )

    def spawn_wave(
        self,
        wave_config: dict,
        spawn_time: float = 0.0,
        sites_by_id: Optional[Dict[str, object]] = None,
    ) -> List[Threat]:
        """Spawn a wave of threats from a scenario wave configuration.

        Args:
            wave_config: Dict with 'threats' key containing list of
                         {type, count, origin, destination?, target_site?, damage_cost?}.
            spawn_time: Simulation time for this wave.
            sites_by_id: Optional mapping of site_id -> DefendedSite to resolve
                         target positions and scale damage costs by site value.

        Returns:
            List of Threat instances.
        """
        threats = []
        sites_map = sites_by_id or {}

        for threat_def in wave_config.get("threats", []):
            ttype = ThreatType(threat_def["type"])
            count = int(threat_def.get("count", 1))
            if count <= 0:
                continue
            origin = np.asarray(threat_def["origin"], dtype=np.float64)

            target_site_id = threat_def.get("target_site")
            site_obj = sites_map.get(target_site_id) if target_site_id else None

            if site_obj is not None:
                destination = np.asarray(site_obj.position, dtype=np.float64)
            elif "destination" in threat_def and threat_def["destination"] is not None:
                destination = np.asarray(threat_def["destination"], dtype=np.float64)
                # Auto-associate if destination coincides with a defended site
                for sid, candidate in sites_map.items():
                    if float(np.linalg.norm(candidate.position - destination)) <= 1.0:
                        target_site_id = sid
                        site_obj = candidate
                        break
            elif sites_map:
                # Fallback: pick first site if neither destination nor target_site given
                first_sid, site_obj = next(iter(sites_map.items()))
                target_site_id = first_sid
                destination = np.asarray(site_obj.position, dtype=np.float64)
            else:
                destination = np.zeros(3, dtype=np.float64)

            explicit_damage = threat_def.get("damage_cost")
            if explicit_damage is not None:
                damage_cost = float(explicit_damage)
            elif site_obj is not None:
                # Baseline site value 500.0 preserves default threat damage costs
                base_damage = THREAT_DEFAULTS[ttype]["damage_cost"]
                damage_cost = base_damage * (float(site_obj.value) / 500.0)
            else:
                damage_cost = None

            explicit_val = threat_def.get("value")
            threat_val = float(explicit_val) if explicit_val is not None else None

            for _ in range(count):
                # Add slight random offset to avoid exact overlap
                offset = np.random.uniform(-0.5, 0.5, size=3) if count > 1 else np.zeros(3)
                offset[2] = 0  # Don't offset altitude
                threat = self.create_threat(
                    threat_type=ttype,
                    origin=origin + offset,
                    destination=destination,
                    spawn_time=spawn_time,
                    damage_cost=damage_cost,
                    value=threat_val,
                    target_site_id=target_site_id,
                )
                threats.append(threat)

        return threats
