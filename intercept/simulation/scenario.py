"""Scenario configuration loader and random scenario generator."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml


@dataclass
class ScenarioConfig:
    """Typed configuration for a single simulation scenario."""
    name: str
    description: str
    duration: float
    interceptor_config: Dict[str, float]
    launchers: List[Dict[str, Any]]
    radars: List[Dict[str, Any]]
    salvo_size: int
    doctrine: str
    waves: List[Dict[str, Any]]
    objective: Dict[str, float]


_VALID_DOCTRINES = {"shoot_look_shoot", "shoot_shoot"}
_VALID_THREAT_TYPES = {"ICBM", "CRUISE", "DRONE", "FIGHTER"}


def _validate_scenario(cfg: ScenarioConfig) -> None:
    """Perform basic validation on a loaded ScenarioConfig."""
    if cfg.duration <= 0:
        raise ValueError(f"Scenario duration must be positive, got {cfg.duration}")
    if cfg.salvo_size < 1:
        raise ValueError(f"salvo_size must be >= 1, got {cfg.salvo_size}")
    if cfg.doctrine not in _VALID_DOCTRINES:
        raise ValueError(f"Unknown doctrine '{cfg.doctrine}'; expected one of {_VALID_DOCTRINES}")
    for wave in cfg.waves:
        for threat in wave.get("threats", []):
            ttype = threat.get("type")
            if ttype not in _VALID_THREAT_TYPES:
                raise ValueError(f"Unknown threat type '{ttype}'; expected one of {_VALID_THREAT_TYPES}")


def load_scenario(filepath: str | Path) -> ScenarioConfig:
    """Load and validate a scenario definition from a YAML file."""
    path = Path(filepath)
    with open(path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    defence = raw["defence"]
    cfg = ScenarioConfig(
        name=raw["name"],
        description=raw.get("description", ""),
        duration=float(raw["duration"]),
        interceptor_config=dict(defence["interceptor"]),
        launchers=[dict(l) for l in defence.get("launchers", [])],
        radars=[dict(r) for r in defence.get("radars", [])],
        salvo_size=int(defence.get("salvo_size", 1)),
        doctrine=str(defence.get("doctrine", "shoot_look_shoot")),
        waves=[dict(w) for w in raw.get("threats", {}).get("waves", [])],
        objective=dict(raw.get("objective", {"alpha": 0.6, "beta": 0.3, "gamma": 0.1})),
    )
    _validate_scenario(cfg)
    return cfg


def generate_random_scenario(
    difficulty: str = "medium",
    seed: Optional[int] = None,
) -> ScenarioConfig:
    """Generate a randomized scenario for training or evaluation.

    Args:
        difficulty: One of ``"easy"``, ``"medium"``, or ``"hard"``.
        seed: Optional RNG seed for reproducibility.

    Returns:
        A validated ``ScenarioConfig``.
    """
    rng = random.Random(seed)

    presets = {
        "easy": {"threats": (2, 5), "launchers": (1, 2), "waves": 1, "duration": 240.0},
        "medium": {"threats": (5, 15), "launchers": (2, 3), "waves": 2, "duration": 300.0},
        "hard": {"threats": (15, 50), "launchers": (3, 5), "waves": 3, "duration": 360.0},
    }
    if difficulty not in presets:
        raise ValueError(f"Unknown difficulty '{difficulty}'; expected one of {set(presets)}")

    preset = presets[difficulty]
    total_threats = rng.randint(*preset["threats"])
    num_launchers = rng.randint(*preset["launchers"])

    # Distribute launchers around the defended center (0, 0, 0)
    launchers: List[Dict[str, Any]] = []
    mag_per_launcher = max(4, math.ceil((total_threats * 1.6) / num_launchers))
    for i in range(num_launchers):
        angle = (2.0 * math.pi * i) / num_launchers + rng.uniform(-0.3, 0.3)
        radius = rng.uniform(10.0, 60.0) if num_launchers > 1 else 0.0
        launchers.append({
            "id": f"L{i + 1}",
            "position": [round(radius * math.cos(angle), 1), round(radius * math.sin(angle), 1), 0.0],
            "magazine": mag_per_launcher,
            "reload_time": 5.0,
            "engagement_range": 150.0,
        })

    radars = [{
        "id": "R1",
        "position": [0.0, 0.0, 0.0],
        "max_range": 350.0,
        "detection_probability": 0.95,
        "max_tracks": max(20, total_threats),
    }]

    # Create waves of randomized threats
    num_waves = preset["waves"]
    type_choices = ["ICBM", "CRUISE", "DRONE", "FIGHTER"]
    altitudes = {"ICBM": 100.0, "CRUISE": 2.0, "DRONE": 1.0, "FIGHTER": 10.0}

    remaining = total_threats
    waves: List[Dict[str, Any]] = []
    for w_idx in range(num_waves):
        if w_idx == num_waves - 1:
            wave_count = remaining
        else:
            wave_count = max(1, remaining // (num_waves - w_idx))
        remaining -= wave_count
        if wave_count <= 0:
            continue

        wave_threats: List[Dict[str, Any]] = []
        assigned = 0
        while assigned < wave_count:
            ttype = rng.choice(type_choices)
            group_size = rng.randint(1, min(4, wave_count - assigned))
            angle = rng.uniform(0.0, 2.0 * math.pi)
            dist = rng.uniform(160.0, 300.0)
            origin = [
                round(dist * math.cos(angle), 1),
                round(dist * math.sin(angle), 1),
                altitudes[ttype],
            ]
            target_launcher = rng.choice(launchers)
            dest = [target_launcher["position"][0], target_launcher["position"][1], 0.0]
            wave_threats.append({
                "type": ttype,
                "count": group_size,
                "origin": origin,
                "destination": dest,
            })
            assigned += group_size

        waves.append({
            "time": float(w_idx * 30),
            "threats": wave_threats,
        })

    alpha = round(rng.uniform(0.2, 0.8), 2)
    beta = round(rng.uniform(0.1, 1.0 - alpha), 2)
    gamma = round(max(0.0, 1.0 - alpha - beta), 2)

    cfg = ScenarioConfig(
        name=f"random_{difficulty}_{seed if seed is not None else 'noseed'}",
        description=f"Auto-generated {difficulty} scenario: {total_threats} threats vs {num_launchers} launchers",
        duration=preset["duration"],
        interceptor_config={
            "speed": 1500.0,
            "cost": 2.0,
            "kill_probability": 0.7,
            "seeker_range": 15.0,
            "max_range": 150.0,
        },
        launchers=launchers,
        radars=radars,
        salvo_size=rng.choice([1, 2]),
        doctrine=rng.choice(["shoot_look_shoot", "shoot_shoot"]),
        waves=waves,
        objective={"alpha": alpha, "beta": beta, "gamma": gamma},
    )
    _validate_scenario(cfg)
    return cfg
