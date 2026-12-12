"""Economics tracking and event logging for the Intercept simulation."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List


@dataclass
class Scoreboard:
    """Tracks all economic metrics and events during a simulation run.

    Accumulates costs, kills, leaks, and values to compute
    defence effectiveness metrics.
    """
    interceptors_fired: int = 0
    interceptor_cost_total: float = 0.0
    threats_destroyed: int = 0
    threats_leaked: int = 0
    threats_total: int = 0
    attacker_value_destroyed: float = 0.0
    damage_incurred: float = 0.0
    total_threat_value: float = 0.0
    max_possible_damage: float = 0.0
    events: List[Dict[str, Any]] = field(default_factory=list)

    # ── Recording methods ────────────────────────────────────────────

    def record_launch(self, interceptor_cost: float) -> None:
        """Record an interceptor launch.

        Args:
            interceptor_cost: Cost of the launched interceptor.
        """
        self.interceptors_fired += 1
        self.interceptor_cost_total += interceptor_cost

    def record_kill(self, threat_value: float) -> None:
        """Record a successful threat destruction.

        Args:
            threat_value: Strategic value of the destroyed threat.
        """
        self.threats_destroyed += 1
        self.attacker_value_destroyed += threat_value

    def record_leak(self, damage_cost: float) -> None:
        """Record a threat that reached its destination.

        Args:
            damage_cost: Damage cost incurred by this leak.
        """
        self.threats_leaked += 1
        self.damage_incurred += damage_cost

    def record_threat_spawned(self, value: float, damage_cost: float) -> None:
        """Record a new threat entering the simulation.

        Args:
            value: Strategic value of the threat.
            damage_cost: Potential damage cost if it leaks.
        """
        self.threats_total += 1
        self.total_threat_value += value
        self.max_possible_damage += damage_cost

    def log_event(self, time: float, event_type: str, **kwargs: Any) -> None:
        """Append an event to the event log.

        Args:
            time: Simulation time of the event.
            event_type: Type string (e.g. 'launch', 'kill', 'leak', 'spawn').
            **kwargs: Additional event data.
        """
        event = {"time": round(time, 3), "type": event_type, **kwargs}
        self.events.append(event)

    # ── Computed metrics (properties) ────────────────────────────────

    @property
    def defence_score(self) -> float:
        """Fraction of damage prevented. Higher is better (0.0–1.0)."""
        if self.max_possible_damage <= 0:
            return 1.0
        return 1.0 - (self.damage_incurred / self.max_possible_damage)

    @property
    def leak_rate(self) -> float:
        """Fraction of threats that reached their destination."""
        if self.threats_total <= 0:
            return 0.0
        return self.threats_leaked / self.threats_total

    @property
    def cost_per_kill(self) -> float:
        """Average interceptor cost per successful kill."""
        if self.threats_destroyed <= 0:
            return float("inf")
        return self.interceptor_cost_total / self.threats_destroyed

    @property
    def interceptors_per_kill(self) -> float:
        """Average interceptors fired per kill."""
        if self.threats_destroyed <= 0:
            return float("inf")
        return self.interceptors_fired / self.threats_destroyed

    @property
    def value_destroyed_pct(self) -> float:
        """Percentage of total threat value that was destroyed."""
        if self.total_threat_value <= 0:
            return 0.0
        return self.attacker_value_destroyed / self.total_threat_value

    @property
    def inventory_efficiency(self) -> float:
        """Kills per interceptor fired."""
        if self.interceptors_fired <= 0:
            return 0.0
        return self.threats_destroyed / self.interceptors_fired

    # ── Export methods ───────────────────────────────────────────────

    def to_dict(self) -> Dict[str, Any]:
        """Return a summary dictionary of all metrics."""
        return {
            "interceptors_fired": self.interceptors_fired,
            "interceptor_cost_total": round(self.interceptor_cost_total, 2),
            "threats_total": self.threats_total,
            "threats_destroyed": self.threats_destroyed,
            "threats_leaked": self.threats_leaked,
            "attacker_value_destroyed": round(self.attacker_value_destroyed, 2),
            "damage_incurred": round(self.damage_incurred, 2),
            "total_threat_value": round(self.total_threat_value, 2),
            "max_possible_damage": round(self.max_possible_damage, 2),
            "defence_score": round(self.defence_score, 4),
            "leak_rate": round(self.leak_rate, 4),
            "cost_per_kill": round(self.cost_per_kill, 4) if self.threats_destroyed > 0 else None,
            "interceptors_per_kill": (
                round(self.interceptors_per_kill, 4) if self.threats_destroyed > 0 else None
            ),
            "value_destroyed_pct": round(self.value_destroyed_pct, 4),
            "inventory_efficiency": round(self.inventory_efficiency, 4),
        }

    def export_events_json(self, filepath: str) -> None:
        """Write the event log to a JSON file.

        Args:
            filepath: Output file path.
        """
        path = Path(filepath)
        path.parent.mkdir(parents=True, exist_ok=True)

        output = {
            "summary": self.to_dict(),
            "events": self.events,
        }
        with open(path, "w") as f:
            json.dump(output, f, indent=2, default=str)

    def __str__(self) -> str:
        """Human-readable summary."""
        lines = [
            "═══ Scoreboard ═══",
            f"  Threats:     {self.threats_total} total, "
            f"{self.threats_destroyed} destroyed, {self.threats_leaked} leaked",
            f"  Defence:     {self.defence_score:.1%} damage prevented",
            f"  Leak rate:   {self.leak_rate:.1%}",
            f"  Interceptors: {self.interceptors_fired} fired, "
            f"cost {self.interceptor_cost_total:.1f}",
            f"  Efficiency:  {self.inventory_efficiency:.2f} kills/interceptor",
            f"  Damage:      {self.damage_incurred:.1f} incurred "
            f"/ {self.max_possible_damage:.1f} possible",
            f"  Value destroyed: {self.value_destroyed_pct:.1%} "
            f"({self.attacker_value_destroyed:.1f} / {self.total_threat_value:.1f})",
        ]
        return "\n".join(lines)
