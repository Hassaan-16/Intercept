"""Engagement resolution and kill probability (Pk) models."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Dict

import numpy as np

from intercept.simulation.threats import Threat, ThreatType

# Difficulty multipliers per threat type (lower = harder to intercept)
THREAT_TYPE_DIFFICULTY: Dict[ThreatType, float] = {
    ThreatType.ICBM: 0.5,
    ThreatType.CRUISE: 0.8,
    ThreatType.DRONE: 0.95,
    ThreatType.FIGHTER: 0.7,
}


@dataclass
class EngagementResult:
    """Outcome of a single interceptor-threat engagement."""
    interceptor_id: str
    threat_id: str
    hit: bool
    pk: float
    distance: float
    time: float


def compute_pk(
    base_pk: float,
    distance: float,
    max_range: float,
    seeker_active: bool,
    threat_type: ThreatType,
) -> float:
    """Compute single-shot kill probability adjusted for range, seeker, and target type.

    - Range factor is 1.0 within 70% of ``max_range``, then degrades linearly to 0.1.
    - Terminal seeker activation provides a 1.15x bonus.
    - Threat type applies a difficulty multiplier from ``THREAT_TYPE_DIFFICULTY``.
    - Result is clamped to ``[0.0, 0.99]``.
    """
    safe_max_range = max(float(max_range), 1e-6)
    range_ratio = float(distance) / safe_max_range
    if range_ratio < 0.7:
        range_factor = 1.0
    else:
        range_factor = max(0.1, 1.0 - (range_ratio - 0.7) / 0.3)

    seeker_factor = 1.15 if seeker_active else 1.0
    type_factor = THREAT_TYPE_DIFFICULTY.get(threat_type, 1.0)

    pk = float(base_pk) * range_factor * seeker_factor * type_factor
    return float(np.clip(pk, 0.0, 0.99))


def compute_salvo_pk(single_pk: float, salvo_size: int) -> float:
    """Compute combined kill probability for a salvo of ``salvo_size`` shots."""
    if salvo_size <= 0:
        return 0.0
    pk = float(np.clip(single_pk, 0.0, 1.0))
    return 1.0 - (1.0 - pk) ** int(salvo_size)


def check_intercept_proximity(
    interceptor,
    threat: Threat,
    proximity_threshold: float = 0.5,
) -> bool:
    """Return True if an interceptor is within ``proximity_threshold`` km of a threat."""
    dist = float(np.linalg.norm(np.asarray(threat.position) - np.asarray(interceptor.position)))
    return dist <= proximity_threshold


def resolve_engagement(
    interceptor,
    threat: Threat,
    salvo_size: int = 1,
    current_time: float = 0.0,
) -> EngagementResult:
    """Resolve an engagement between an interceptor and a threat via a Pk roll."""
    distance = float(np.linalg.norm(np.asarray(threat.position) - np.asarray(interceptor.position)))
    single_pk = compute_pk(
        base_pk=interceptor.config.kill_probability,
        distance=distance,
        max_range=interceptor.config.max_range,
        seeker_active=interceptor.seeker_active,
        threat_type=threat.threat_type,
    )
    effective_pk = compute_salvo_pk(single_pk, salvo_size)
    hit = random.random() < effective_pk

    return EngagementResult(
        interceptor_id=interceptor.id,
        threat_id=threat.id,
        hit=hit,
        pk=effective_pk,
        distance=distance,
        time=current_time,
    )
