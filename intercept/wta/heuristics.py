"""Five baseline heuristic policies for Weapon-Target Assignment (WTA).

Each heuristic accepts a ``WorldState`` and returns a list of
``(launcher_id, threat_id)`` assignment pairs respecting magazine capacity,
reload readiness, engagement range, and doctrine (``shoot_look_shoot`` vs
``shoot_shoot``).
"""

from __future__ import annotations

from typing import Callable, Dict, List, Set, Tuple

import numpy as np

from intercept.simulation.defence import Launcher
from intercept.simulation.engagement import compute_pk
from intercept.simulation.physics import compute_distance, compute_time_to_impact
from intercept.simulation.threats import Threat
from intercept.simulation.world import WorldState

HeuristicPolicy = Callable[[WorldState], List[Tuple[str, str]]]


def _engaged_threat_counts(world: WorldState) -> Dict[str, int]:
    """Count how many active interceptors are currently assigned to each threat."""
    counts: Dict[str, int] = {}
    for interceptor in world.interceptors:
        if interceptor.alive:
            counts[interceptor.target_id] = counts.get(interceptor.target_id, 0) + 1
    return counts


def _candidate_threats(world: WorldState) -> List[Threat]:
    """Return alive, tracked (or all if no radar) threats eligible for engagement."""
    active = world.get_active_threats()
    if not active:
        return []

    if world.radars:
        tracked_ids = world.get_tracked_threat_ids()
        candidates = [t for t in active if t.id in tracked_ids]
    else:
        candidates = active

    if world.doctrine == "shoot_look_shoot":
        engaged = _engaged_threat_counts(world)
        candidates = [t for t in candidates if engaged.get(t.id, 0) == 0]

    return candidates


def _ready_launchers(world: WorldState) -> List[Launcher]:
    """Return launchers that can fire at the current simulation time."""
    return [l for l in world.launchers if l.can_fire(world.time)]


def _pair_pk(world: WorldState, launcher: Launcher, threat: Threat) -> float:
    """Estimate single-shot Pk for a (launcher, threat) pair."""
    dist = compute_distance(launcher.position, threat.position)
    return compute_pk(
        base_pk=world.interceptor_config.kill_probability,
        distance=dist,
        max_range=world.interceptor_config.max_range,
        seeker_active=True,  # Expected terminal seeker activation on approach
        threat_type=threat.threat_type,
    )


def _assign_by_priority(
    world: WorldState,
    sorted_threats: List[Threat],
    launcher_key: Callable[[Launcher, Threat], float],
    reverse_launcher: bool = False,
) -> List[Tuple[str, str]]:
    """Assign each ready launcher at most once to the highest-priority in-range threat."""
    ready = _ready_launchers(world)
    if not ready or not sorted_threats:
        return []

    used_launchers: Set[str] = set()
    assigned_threats: Set[str] = set()
    assignments: List[Tuple[str, str]] = []

    for threat in sorted_threats:
        if threat.id in assigned_threats:
            continue
        eligible = [
            l for l in ready
            if l.id not in used_launchers and l.in_range(threat.position)
        ]
        if not eligible:
            continue
        chosen = sorted(
            eligible,
            key=lambda l: launcher_key(l, threat),
            reverse=reverse_launcher,
        )[0]
        assignments.append((chosen.id, threat.id))
        used_launchers.add(chosen.id)
        assigned_threats.add(threat.id)

        if len(used_launchers) == len(ready):
            break

    return assignments


def nearest_threat_first(world: WorldState) -> List[Tuple[str, str]]:
    """Baseline 1: prioritize threats closest to any ready launcher."""
    ready = _ready_launchers(world)
    threats = _candidate_threats(world)
    if not ready or not threats:
        return []

    sorted_threats = sorted(
        threats,
        key=lambda t: min(compute_distance(l.position, t.position) for l in ready),
    )
    return _assign_by_priority(
        world,
        sorted_threats,
        launcher_key=lambda l, t: compute_distance(l.position, t.position),
        reverse_launcher=False,
    )


def highest_value_first(world: WorldState) -> List[Tuple[str, str]]:
    """Baseline 2: prioritize threats with the highest strategic value."""
    threats = _candidate_threats(world)
    sorted_threats = sorted(threats, key=lambda t: t.value, reverse=True)
    return _assign_by_priority(
        world,
        sorted_threats,
        launcher_key=lambda l, t: _pair_pk(world, l, t),
        reverse_launcher=True,
    )


def highest_damage_first(world: WorldState) -> List[Tuple[str, str]]:
    """Baseline 3: prioritize threats with the highest destination damage cost."""
    threats = _candidate_threats(world)
    sorted_threats = sorted(threats, key=lambda t: t.destination_damage_cost, reverse=True)
    return _assign_by_priority(
        world,
        sorted_threats,
        launcher_key=lambda l, t: _pair_pk(world, l, t),
        reverse_launcher=True,
    )


def most_urgent_first(world: WorldState) -> List[Tuple[str, str]]:
    """Baseline 4: prioritize threats with the shortest time to impact."""
    threats = _candidate_threats(world)
    sorted_threats = sorted(threats, key=compute_time_to_impact)
    return _assign_by_priority(
        world,
        sorted_threats,
        launcher_key=lambda l, t: compute_distance(l.position, t.position),
        reverse_launcher=False,
    )


def greedy_cost_effective(world: WorldState) -> List[Tuple[str, str]]:
    """Baseline 5: greedily assign pairs by ``value * Pk / interceptor_cost``."""
    ready = _ready_launchers(world)
    threats = _candidate_threats(world)
    if not ready or not threats:
        return []

    unit_cost = max(world.interceptor_config.cost, 1e-6)
    scored_pairs: List[Tuple[float, str, str]] = []
    for launcher in ready:
        for threat in threats:
            if not launcher.in_range(threat.position):
                continue
            pk = _pair_pk(world, launcher, threat)
            efficiency = (threat.value * pk) / unit_cost
            scored_pairs.append((efficiency, launcher.id, threat.id))

    scored_pairs.sort(key=lambda item: item[0], reverse=True)

    used_launchers: Set[str] = set()
    assigned_threats: Set[str] = set()
    assignments: List[Tuple[str, str]] = []

    for _eff, lid, tid in scored_pairs:
        if lid in used_launchers or tid in assigned_threats:
            continue
        assignments.append((lid, tid))
        used_launchers.add(lid)
        assigned_threats.add(tid)

    return assignments


def do_nothing(_world: WorldState) -> List[Tuple[str, str]]:
    """Reference no-defence policy returning no assignments."""
    return []


HEURISTICS: Dict[str, HeuristicPolicy] = {
    "nearest_threat_first": nearest_threat_first,
    "highest_value_first": highest_value_first,
    "highest_damage_first": highest_damage_first,
    "most_urgent_first": most_urgent_first,
    "greedy_cost_effective": greedy_cost_effective,
}
