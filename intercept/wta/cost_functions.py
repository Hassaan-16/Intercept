"""Configurable multi-objective cost and reward functions for WTA."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

from intercept.simulation.scoreboard import Scoreboard


@dataclass(frozen=True)
class ObjectiveWeights:
    """Weights (alpha, beta, gamma) for the three defensive objectives."""
    alpha: float = 0.6  # Maximise defence (penalise damage incurred)
    beta: float = 0.3   # Minimise cost (penalise interceptor spend)
    gamma: float = 0.1  # Maximise attacker loss (reward destroyed threat value)

    @classmethod
    def from_dict(cls, data: Dict[str, float]) -> "ObjectiveWeights":
        return cls(
            alpha=float(data.get("alpha", 0.6)),
            beta=float(data.get("beta", 0.3)),
            gamma=float(data.get("gamma", 0.1)),
        )


OBJECTIVE_PRESETS: Dict[str, ObjectiveWeights] = {
    "maximise_defence": ObjectiveWeights(alpha=1.0, beta=0.1, gamma=0.0),
    "minimise_cost": ObjectiveWeights(alpha=0.3, beta=1.0, gamma=0.0),
    "maximise_attacker_loss": ObjectiveWeights(alpha=0.2, beta=0.1, gamma=1.0),
    "balanced": ObjectiveWeights(alpha=0.6, beta=0.3, gamma=0.1),
}


def composite_reward(scoreboard: Scoreboard, weights: ObjectiveWeights) -> float:
    """Compute the episode-level composite reward (higher is better).

    ``reward = -alpha * damage_incurred - beta * interceptor_cost_total + gamma * attacker_value_destroyed``
    """
    return (
        -weights.alpha * scoreboard.damage_incurred
        - weights.beta * scoreboard.interceptor_cost_total
        + weights.gamma * scoreboard.attacker_value_destroyed
    )


def composite_loss(scoreboard: Scoreboard, weights: ObjectiveWeights) -> float:
    """Compute the episode-level composite loss (lower is better)."""
    return -composite_reward(scoreboard, weights)


def step_reward(
    delta_damage: float,
    delta_cost: float,
    delta_value_destroyed: float,
    weights: ObjectiveWeights,
    scale: float = 0.01,
) -> float:
    """Compute dense per-step shaped reward from scoreboard deltas."""
    raw = (
        -weights.alpha * delta_damage
        - weights.beta * delta_cost
        + weights.gamma * delta_value_destroyed
    )
    return float(raw * scale)
