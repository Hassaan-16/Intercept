"""Defence assets: radar sites, launchers, and interceptor models."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

import numpy as np


# Default strategic values for common defended site types (500.0 = baseline military base)
SITE_TYPE_DEFAULTS: Dict[str, float] = {
    "HEADQUARTERS": 1000.0,
    "AIRSTRIP": 600.0,
    "BASE": 500.0,
    "POWER_PLANT": 750.0,
    "DEPOT": 300.0,
    "CITY": 1200.0,
}


@dataclass
class DefendedSite:
    """A high-value ground asset or installation protected by the defence network.

    Attributes:
        id: Unique identifier (e.g. 'S1').
        name: Human-readable label (e.g. 'Alpha Airstrip').
        site_type: Classification (e.g. 'AIRSTRIP', 'BASE', 'HEADQUARTERS').
        position: [x, y, z] coordinates in km.
        value: Strategic value of the site (scales damage incurred if struck).
        hits_taken: Number of threats that leaked onto this site during an episode.
    """
    id: str
    name: str
    site_type: str
    position: np.ndarray
    value: float = 500.0
    hits_taken: int = 0

    def __post_init__(self):
        self.position = np.asarray(self.position, dtype=np.float64)
        self.site_type = str(self.site_type).upper()


@dataclass
class RadarSite:
    """A ground-based radar station that detects and tracks threats.

    Attributes:
        id: Unique identifier.
        position: [x, y, z] in km.
        max_range: Maximum detection range in km.
        detection_probability: Base probability of detection at max range.
        max_tracks: Maximum simultaneous track capacity.
        active_tracks: List of currently tracked threat IDs.
    """
    id: str
    position: np.ndarray
    max_range: float
    detection_probability: float
    max_tracks: int
    active_tracks: List[str] = field(default_factory=list)

    def __post_init__(self):
        self.position = np.asarray(self.position, dtype=np.float64)

    def _distance_to(self, target_position: np.ndarray) -> float:
        """Compute distance to a target in km."""
        return float(np.linalg.norm(np.asarray(target_position) - self.position))

    def can_detect(self, threat_position: np.ndarray, rcs: float) -> bool:
        """Check if a threat is within detection range.

        Detection range scales with RCS: effective_range = max_range * (rcs / 1.0)^0.25
        Larger RCS → easier to detect at range.

        Args:
            threat_position: Threat [x, y, z] in km.
            rcs: Radar cross section in m².

        Returns:
            True if threat is within effective detection range.
        """
        distance = self._distance_to(threat_position)
        # RCS scaling: fourth-root relationship (radar equation)
        rcs_factor = (rcs / 1.0) ** 0.25
        effective_range = self.max_range * max(rcs_factor, 0.1)
        return distance <= effective_range

    def detection_roll(self, threat_position: np.ndarray, rcs: float) -> bool:
        """Probabilistic detection check.

        Pd scales with range (higher at closer range) and RCS (larger targets
        are easier). Perfect data transfer assumed.

        Args:
            threat_position: Threat [x, y, z] in km.
            rcs: Radar cross section in m².

        Returns:
            True if threat is detected this scan.
        """
        if not self.can_detect(threat_position, rcs):
            return False

        distance = self._distance_to(threat_position)
        range_ratio = distance / self.max_range

        # Pd is highest at close range, degrades toward max range
        range_factor = max(0.1, 1.0 - 0.5 * range_ratio)

        # RCS bonus: larger targets are easier to detect
        rcs_factor = min(1.5, (rcs / 1.0) ** 0.25)

        pd = self.detection_probability * range_factor * rcs_factor
        pd = min(pd, 0.999)

        return np.random.random() < pd

    def update_tracks(self, threats: list) -> List[str]:
        """Scan all threats and update the track list.

        Args:
            threats: List of Threat objects (must have .id, .position, .rcs, .alive).

        Returns:
            List of newly detected threat IDs (not previously tracked).
        """
        newly_detected = []

        for threat in threats:
            if not threat.alive:
                # Remove dead threats from tracks
                if threat.id in self.active_tracks:
                    self.active_tracks.remove(threat.id)
                continue

            if threat.id in self.active_tracks:
                # Already tracking — maintain track
                continue

            if len(self.active_tracks) >= self.max_tracks:
                # At capacity
                continue

            if self.detection_roll(threat.position, threat.radar_cross_section):
                self.active_tracks.append(threat.id)
                newly_detected.append(threat.id)

        return newly_detected


@dataclass
class InterceptorConfig:
    """Shared configuration for a type of interceptor.

    Attributes:
        speed: Maximum speed in m/s.
        cost: Monetary cost per unit.
        kill_probability: Base single-shot kill probability.
        seeker_range: Distance (km) at which on-board radar activates.
        max_range: Maximum engagement range in km.
    """
    speed: float
    cost: float
    kill_probability: float
    seeker_range: float
    max_range: float


@dataclass
class Launcher:
    """A ground-based launcher site with finite magazine.

    Attributes:
        id: Unique identifier.
        position: [x, y, z] in km.
        magazine_capacity: Total interceptor capacity.
        magazine_remaining: Current inventory count.
        reload_time: Minimum seconds between consecutive launches.
        last_launch_time: Sim time of last launch (for reload tracking).
        engagement_range: Maximum range this launcher can service (km).
    """
    id: str
    position: np.ndarray
    magazine_capacity: int
    magazine_remaining: int
    reload_time: float
    last_launch_time: float = -999.0
    engagement_range: float = 150.0

    def __post_init__(self):
        self.position = np.asarray(self.position, dtype=np.float64)

    def can_fire(self, current_time: float) -> bool:
        """Check if this launcher can fire now.

        Returns True if magazine has ammo AND reload time has elapsed.
        """
        if self.magazine_remaining <= 0:
            return False
        if (current_time - self.last_launch_time) < self.reload_time:
            return False
        return True

    def fire(self, current_time: float) -> bool:
        """Attempt to fire one interceptor.

        Deducts from magazine and updates last_launch_time.

        Returns:
            True if fired successfully, False if unable to fire.
        """
        if not self.can_fire(current_time):
            return False
        self.magazine_remaining -= 1
        self.last_launch_time = current_time
        return True

    def in_range(self, target_position: np.ndarray) -> bool:
        """Check if a target is within this launcher's engagement range."""
        distance = float(np.linalg.norm(np.asarray(target_position) - self.position))
        return distance <= self.engagement_range


@dataclass
class Interceptor:
    """An individual in-flight interceptor.

    Attributes:
        id: Unique identifier.
        launcher_id: ID of the launcher that fired this interceptor.
        target_id: ID of the assigned threat target.
        position: Current [x, y, z] in km.
        velocity: Current [vx, vy, vz] in m/s.
        config: Shared interceptor configuration.
        seeker_active: Whether on-board radar is active.
        alive: Whether this interceptor is still in flight.
        launched_at: Sim time when launched.
    """
    id: str
    launcher_id: str
    target_id: str
    position: np.ndarray
    velocity: np.ndarray
    config: InterceptorConfig
    seeker_active: bool = False
    alive: bool = True
    launched_at: float = 0.0

    def __post_init__(self):
        self.position = np.asarray(self.position, dtype=np.float64)
        self.velocity = np.asarray(self.velocity, dtype=np.float64)

    def distance_to_target(self, target_position: np.ndarray) -> float:
        """Distance to assigned target in km."""
        return float(np.linalg.norm(np.asarray(target_position) - self.position))

    def activate_seeker(self, target_position: np.ndarray) -> None:
        """Activate on-board seeker radar if within seeker range.

        Args:
            target_position: Current target [x, y, z] in km.
        """
        if not self.seeker_active:
            dist = self.distance_to_target(target_position)
            if dist <= self.config.seeker_range:
                self.seeker_active = True

    @property
    def cost(self) -> float:
        """Cost of this interceptor."""
        return self.config.cost

    @property
    def speed(self) -> float:
        """Maximum speed from config in m/s."""
        return self.config.speed
