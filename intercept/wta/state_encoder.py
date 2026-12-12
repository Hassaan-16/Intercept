"""State encoder transforming ``WorldState`` into fixed-size numpy arrays.

Produces per-threat, per-launcher, pairwise, and global feature tensors plus
a boolean action mask for valid ``(launcher, threat)`` assignments.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

import numpy as np

from intercept.simulation.engagement import compute_pk
from intercept.simulation.physics import compute_distance, compute_time_to_impact
from intercept.simulation.threats import ThreatType
from intercept.simulation.world import WorldState

_THREAT_TYPE_ORDER: List[ThreatType] = [
    ThreatType.ICBM,
    ThreatType.CRUISE,
    ThreatType.DRONE,
    ThreatType.FIGHTER,
]
_TYPE_TO_IDX: Dict[ThreatType, int] = {t: i for i, t in enumerate(_THREAT_TYPE_ORDER)}

# Feature dimensions per entity
THREAT_FEATURE_DIM = 14  # pos(3) + vel(3) + type_onehot(4) + val + dmg + tti + engaged
LAUNCHER_FEATURE_DIM = 6  # pos(3) + mag_frac + reload_ready + eng_range_norm
PAIRWISE_FEATURE_DIM = 3  # dist_norm + in_range + pk
GLOBAL_FEATURE_DIM = 3    # total_inv_norm + threats_remaining_norm + time_frac


@dataclass
class EncodedState:
    """Fixed-size numeric representation of a ``WorldState``."""
    threat_features: np.ndarray      # (max_threats, THREAT_FEATURE_DIM)
    launcher_features: np.ndarray    # (max_launchers, LAUNCHER_FEATURE_DIM)
    pairwise_features: np.ndarray    # (max_launchers, max_threats, PAIRWISE_FEATURE_DIM)
    global_features: np.ndarray      # (GLOBAL_FEATURE_DIM,)
    action_mask: np.ndarray          # (max_launchers, max_threats) bool
    threat_ids: List[str]            # IDs corresponding to populated threat slots
    launcher_ids: List[str]          # IDs corresponding to populated launcher slots

    def flatten(self) -> np.ndarray:
        """Return a single 1D float32 feature vector suitable for an MLP."""
        return np.concatenate([
            self.threat_features.ravel(),
            self.launcher_features.ravel(),
            self.pairwise_features.ravel(),
            self.global_features.ravel(),
        ]).astype(np.float32)


class StateEncoder:
    """Encodes ``WorldState`` snapshots into normalized fixed-size tensors."""

    def __init__(
        self,
        max_threats: int = 20,
        max_launchers: int = 5,
        pos_scale_km: float = 300.0,
        vel_scale_mps: float = 7000.0,
        value_scale: float = 500.0,
        time_scale_s: float = 300.0,
    ) -> None:
        self.max_threats = max_threats
        self.max_launchers = max_launchers
        self.pos_scale_km = pos_scale_km
        self.vel_scale_mps = vel_scale_mps
        self.value_scale = value_scale
        self.time_scale_s = time_scale_s

    @property
    def flat_dim(self) -> int:
        """Total length of ``EncodedState.flatten()``."""
        return (
            self.max_threats * THREAT_FEATURE_DIM
            + self.max_launchers * LAUNCHER_FEATURE_DIM
            + self.max_launchers * self.max_threats * PAIRWISE_FEATURE_DIM
            + GLOBAL_FEATURE_DIM
        )

    def encode(self, world: WorldState) -> EncodedState:
        """Encode the current ``WorldState`` into normalized numpy arrays."""
        threat_feats = np.zeros((self.max_threats, THREAT_FEATURE_DIM), dtype=np.float32)
        launcher_feats = np.zeros((self.max_launchers, LAUNCHER_FEATURE_DIM), dtype=np.float32)
        pairwise_feats = np.zeros(
            (self.max_launchers, self.max_threats, PAIRWISE_FEATURE_DIM),
            dtype=np.float32,
        )
        action_mask = np.zeros((self.max_launchers, self.max_threats), dtype=bool)

        # Count in-flight interceptors per target
        engaged_counts: Dict[str, int] = {}
        for interceptor in world.interceptors:
            if interceptor.alive:
                engaged_counts[interceptor.target_id] = (
                    engaged_counts.get(interceptor.target_id, 0) + 1
                )

        active_threats = world.get_active_threats()
        if world.radars:
            tracked_ids = world.get_tracked_threat_ids()
            active_threats = [t for t in active_threats if t.id in tracked_ids]
        # Prioritize most urgent threats if more than max_threats exist
        active_threats = sorted(active_threats, key=compute_time_to_impact)[: self.max_threats]

        launchers = world.launchers[: self.max_launchers]
        threat_ids = [t.id for t in active_threats]
        launcher_ids = [l.id for l in launchers]

        for j, threat in enumerate(active_threats):
            type_idx = _TYPE_TO_IDX.get(threat.threat_type, 0)
            tti = compute_time_to_impact(threat)
            tti_norm = float(np.clip(tti / self.time_scale_s, 0.0, 2.0)) if np.isfinite(tti) else 2.0

            threat_feats[j, 0:3] = threat.position / self.pos_scale_km
            threat_feats[j, 3:6] = threat.velocity / self.vel_scale_mps
            threat_feats[j, 6 + type_idx] = 1.0
            threat_feats[j, 10] = threat.value / self.value_scale
            threat_feats[j, 11] = threat.destination_damage_cost / self.value_scale
            threat_feats[j, 12] = tti_norm
            threat_feats[j, 13] = float(engaged_counts.get(threat.id, 0)) / 5.0

        total_cap = sum(l.magazine_capacity for l in world.launchers)
        total_rem = sum(l.magazine_remaining for l in world.launchers)

        for i, launcher in enumerate(launchers):
            mag_frac = (
                launcher.magazine_remaining / launcher.magazine_capacity
                if launcher.magazine_capacity > 0
                else 0.0
            )
            ready = 1.0 if launcher.can_fire(world.time) else 0.0
            launcher_feats[i, 0:3] = launcher.position / self.pos_scale_km
            launcher_feats[i, 3] = mag_frac
            launcher_feats[i, 4] = ready
            launcher_feats[i, 5] = launcher.engagement_range / self.pos_scale_km

            for j, threat in enumerate(active_threats):
                dist = compute_distance(launcher.position, threat.position)
                in_range = launcher.in_range(threat.position)
                pk = compute_pk(
                    base_pk=world.interceptor_config.kill_probability,
                    distance=dist,
                    max_range=world.interceptor_config.max_range,
                    seeker_active=True,
                    threat_type=threat.threat_type,
                )
                pairwise_feats[i, j, 0] = float(np.clip(dist / self.pos_scale_km, 0.0, 2.0))
                pairwise_feats[i, j, 1] = 1.0 if in_range else 0.0
                pairwise_feats[i, j, 2] = pk

                can_assign = bool(in_range and launcher.can_fire(world.time))
                if world.doctrine == "shoot_look_shoot" and engaged_counts.get(threat.id, 0) > 0:
                    can_assign = False
                action_mask[i, j] = can_assign

        global_feats = np.array([
            total_rem / max(total_cap, 1),
            len(active_threats) / max(self.max_threats, 1),
            float(np.clip(world.time / max(world.duration, 1.0), 0.0, 1.0)),
        ], dtype=np.float32)

        return EncodedState(
            threat_features=threat_feats,
            launcher_features=launcher_feats,
            pairwise_features=pairwise_feats,
            global_features=global_feats,
            action_mask=action_mask,
            threat_ids=threat_ids,
            launcher_ids=launcher_ids,
        )
