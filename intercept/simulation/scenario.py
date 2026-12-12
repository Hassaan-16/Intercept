"""Scenario configuration loader, custom builder, YAML saver, and random generator."""

from __future__ import annotations

import math
import random
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from intercept.simulation.defence import SITE_TYPE_DEFAULTS
from intercept.simulation.threats import THREAT_DEFAULTS, ThreatType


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
    sites: List[Dict[str, Any]] = field(default_factory=list)


_VALID_DOCTRINES = {"shoot_look_shoot", "shoot_shoot"}
_VALID_THREAT_TYPES = {"ICBM", "CRUISE", "DRONE", "FIGHTER"}

_BEARING_DEGREES: Dict[str, float] = {
    "N": 90.0,
    "NE": 45.0,
    "E": 0.0,
    "SE": 315.0,
    "S": 270.0,
    "SW": 225.0,
    "W": 180.0,
    "NW": 135.0,
}


def slugify_scenario_name(name: str) -> str:
    """Convert a scenario display name into a safe YAML filename stem."""
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip().lower()).strip("_")
    return cleaned or "custom_scenario"


def _validate_scenario(cfg: ScenarioConfig) -> None:
    """Perform basic validation on a ScenarioConfig."""
    if cfg.duration <= 0:
        raise ValueError(f"Scenario duration must be positive, got {cfg.duration}")
    if cfg.salvo_size < 1:
        raise ValueError(f"salvo_size must be >= 1, got {cfg.salvo_size}")
    if cfg.doctrine not in _VALID_DOCTRINES:
        raise ValueError(f"Unknown doctrine '{cfg.doctrine}'; expected one of {_VALID_DOCTRINES}")
    for site in cfg.sites:
        if float(site.get("value", 0.0)) < 0:
            raise ValueError(f"Site value must be non-negative, got {site.get('value')}")
    for wave in cfg.waves:
        for threat in wave.get("threats", []):
            ttype = threat.get("type")
            if ttype not in _VALID_THREAT_TYPES:
                raise ValueError(f"Unknown threat type '{ttype}'; expected one of {_VALID_THREAT_TYPES}")


def scenario_from_dict(raw: Dict[str, Any]) -> ScenarioConfig:
    """Parse and validate a ``ScenarioConfig`` from a raw YAML/JSON dictionary."""
    defence = raw.get("defence", {})
    raw_sites = raw.get("sites", defence.get("sites", [])) or []
    normalized_sites: List[Dict[str, Any]] = []
    for idx, s in enumerate(raw_sites):
        stype = str(s.get("type", s.get("site_type", "BASE"))).upper()
        default_val = SITE_TYPE_DEFAULTS.get(stype, 500.0)
        sid = str(s.get("id", f"S{idx + 1}"))
        pos = list(s.get("position", [0.0, 0.0, 0.0]))
        if len(pos) == 2:
            pos.append(0.0)
        normalized_sites.append({
            "id": sid,
            "name": str(s.get("name", f"{stype.title()} {sid}")),
            "type": stype,
            "position": [float(pos[0]), float(pos[1]), float(pos[2])],
            "value": float(s.get("value", default_val)),
        })

    default_ic = {
        "speed": 1500.0,
        "cost": 2.0,
        "kill_probability": 0.75,
        "seeker_range": 15.0,
        "max_range": 150.0,
    }
    ic_raw = defence.get("interceptor") or raw.get("interceptor_config") or default_ic
    interceptor_config = {
        "speed": float(ic_raw.get("speed", 1500.0)),
        "cost": float(ic_raw.get("cost", 2.0)),
        "kill_probability": float(ic_raw.get("kill_probability", 0.75)),
        "seeker_range": float(ic_raw.get("seeker_range", 15.0)),
        "max_range": float(ic_raw.get("max_range", 150.0)),
    }

    raw_launchers = defence.get("launchers", raw.get("launchers", [])) or []
    launchers = []
    for idx, l in enumerate(raw_launchers):
        pos = list(l.get("position", [0.0, 0.0, 0.0]))
        if len(pos) == 2:
            pos.append(0.0)
        launchers.append({
            "id": str(l.get("id", f"L{idx + 1}")),
            "position": [float(pos[0]), float(pos[1]), float(pos[2])],
            "magazine": int(l.get("magazine", 8)),
            "reload_time": float(l.get("reload_time", 5.0)),
            "engagement_range": float(l.get("engagement_range", interceptor_config["max_range"])),
        })

    raw_radars = defence.get("radars", raw.get("radars", [])) or []
    radars = []
    for idx, r in enumerate(raw_radars):
        pos = list(r.get("position", [0.0, 0.0, 0.0]))
        if len(pos) == 2:
            pos.append(0.0)
        radars.append({
            "id": str(r.get("id", f"R{idx + 1}")),
            "position": [float(pos[0]), float(pos[1]), float(pos[2])],
            "max_range": float(r.get("max_range", 300.0)),
            "detection_probability": float(r.get("detection_probability", 0.95)),
            "max_tracks": int(r.get("max_tracks", 25)),
        })

    raw_waves = raw.get("threats", {}).get("waves") if "threats" in raw else raw.get("waves", [])
    waves = [dict(w) for w in (raw_waves or [])]

    cfg = ScenarioConfig(
        name=str(raw.get("name", "custom_scenario")),
        description=str(raw.get("description", "")),
        duration=float(raw.get("duration", 300.0)),
        interceptor_config=interceptor_config,
        launchers=launchers,
        radars=radars,
        salvo_size=int(defence.get("salvo_size", raw.get("salvo_size", 1))),
        doctrine=str(defence.get("doctrine", raw.get("doctrine", "shoot_look_shoot"))),
        waves=waves,
        objective=dict(raw.get("objective", {"alpha": 0.6, "beta": 0.3, "gamma": 0.1})),
        sites=normalized_sites,
    )
    _validate_scenario(cfg)
    return cfg


def scenario_to_dict(cfg: ScenarioConfig) -> Dict[str, Any]:
    """Serialize a ``ScenarioConfig`` into the canonical YAML structure."""
    data: Dict[str, Any] = {
        "name": cfg.name,
        "description": cfg.description,
        "duration": float(cfg.duration),
        "sites": [dict(s) for s in cfg.sites],
        "defence": {
            "interceptor": dict(cfg.interceptor_config),
            "launchers": [dict(l) for l in cfg.launchers],
            "radars": [dict(r) for r in cfg.radars],
            "salvo_size": int(cfg.salvo_size),
            "doctrine": cfg.doctrine,
        },
        "threats": {
            "waves": [dict(w) for w in cfg.waves],
        },
        "objective": dict(cfg.objective),
    }
    return data


def load_scenario(filepath: str | Path) -> ScenarioConfig:
    """Load and validate a scenario definition from a YAML file."""
    path = Path(filepath)
    with open(path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    return scenario_from_dict(raw)


def save_scenario(cfg: ScenarioConfig, filepath: str | Path) -> Path:
    """Validate and save a ``ScenarioConfig`` to a YAML file."""
    _validate_scenario(cfg)
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = scenario_to_dict(cfg)
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(payload, f, sort_keys=False, default_flow_style=None)
    return path


def build_custom_scenario(
    name: str,
    description: str = "",
    duration: float = 300.0,
    sites: Optional[List[Dict[str, Any]]] = None,
    launchers: Optional[List[Dict[str, Any]]] = None,
    radars: Optional[List[Dict[str, Any]]] = None,
    attackers: Optional[List[Dict[str, Any]]] = None,
    waves: Optional[List[Dict[str, Any]]] = None,
    interceptor_config: Optional[Dict[str, float]] = None,
    salvo_size: int = 1,
    doctrine: str = "shoot_look_shoot",
    objective: Optional[Dict[str, float]] = None,
    seed: int = 42,
) -> ScenarioConfig:
    """Construct a ``ScenarioConfig`` from high-level user builder inputs.

    ``attackers`` accepts intuitive group entries of the form:
    ``{type, count, target_site?, bearing?, distance_km?, origin?, spawn_time?}``
    and converts them into standard simulation waves targeting the defended sites.
    """
    rng = random.Random(seed)
    site_list = list(sites or [])
    launcher_list = list(launchers or [])
    radar_list = list(radars or [])

    # Normalize sites first so attacker groups can reference their coordinates
    norm_sites: List[Dict[str, Any]] = []
    for idx, s in enumerate(site_list):
        stype = str(s.get("type", s.get("site_type", "BASE"))).upper()
        default_val = SITE_TYPE_DEFAULTS.get(stype, 500.0)
        sid = str(s.get("id", f"S{idx + 1}"))
        pos = list(s.get("position", [0.0, 0.0, 0.0]))
        if len(pos) == 2:
            pos.append(0.0)
        norm_sites.append({
            "id": sid,
            "name": str(s.get("name", f"{stype.replace('_', ' ').title()} {sid}")),
            "type": stype,
            "position": [float(pos[0]), float(pos[1]), float(pos[2])],
            "value": float(s.get("value", default_val)),
        })

    sites_by_id = {s["id"]: s for s in norm_sites}

    built_waves: List[Dict[str, Any]] = []
    if waves:
        built_waves = [dict(w) for w in waves]
    elif attackers:
        waves_by_time: Dict[float, List[Dict[str, Any]]] = {}
        for grp_idx, grp in enumerate(attackers):
            ttype_str = str(grp.get("type", "CRUISE")).upper()
            count = int(grp.get("count", 0))
            if count <= 0:
                continue
            ttype_enum = ThreatType(ttype_str)
            default_alt = float(THREAT_DEFAULTS[ttype_enum]["altitude"])
            spawn_time = float(grp.get("spawn_time", 0.0))

            target_site_id = grp.get("target_site")
            if target_site_id == "AUTO" or not target_site_id:
                target_site_id = None

            # Resolve destination(s): if AUTO and sites exist, split count across sites
            if target_site_id and target_site_id in sites_by_id:
                target_entries = [(target_site_id, sites_by_id[target_site_id]["position"], count)]
            elif "destination" in grp and grp["destination"] is not None:
                dest_pos = list(grp["destination"])
                if len(dest_pos) == 2:
                    dest_pos.append(0.0)
                target_entries = [(None, [float(dest_pos[0]), float(dest_pos[1]), float(dest_pos[2])], count)]
            elif norm_sites:
                # Distribute attackers across defended sites (weighted toward higher-value sites by order)
                base_n = count // len(norm_sites)
                rem = count % len(norm_sites)
                ordered_sites = sorted(norm_sites, key=lambda s: s["value"], reverse=True)
                target_entries = []
                for s_idx, s_obj in enumerate(ordered_sites):
                    c_here = base_n + (1 if s_idx < rem else 0)
                    if c_here > 0:
                        target_entries.append((s_obj["id"], s_obj["position"], c_here))
            elif launcher_list:
                l0 = launcher_list[0].get("position", [0.0, 0.0, 0.0])
                target_entries = [(None, [float(l0[0]), float(l0[1]), 0.0], count)]
            else:
                target_entries = [(None, [0.0, 0.0, 0.0], count)]

            for sub_idx, (resolved_sid, dest_pos, sub_count) in enumerate(target_entries):
                if "origin" in grp and grp["origin"] is not None:
                    orig = list(grp["origin"])
                    if len(orig) == 2:
                        orig.append(default_alt)
                    origin = [round(float(orig[0]), 1), round(float(orig[1]), 1), round(float(orig[2]), 1)]
                else:
                    dist_km = float(grp.get("distance_km") or (240.0 if ttype_str == "ICBM" else 140.0 if ttype_str in ("FIGHTER", "CRUISE") else 95.0))
                    bearing_key = str(grp.get("bearing", "AUTO")).upper()
                    if bearing_key in _BEARING_DEGREES:
                        angle_rad = math.radians(_BEARING_DEGREES[bearing_key]) + rng.uniform(-0.12, 0.12)
                    else:
                        # Spread multi-axis attack vectors deterministically around perimeter
                        angle_rad = ((grp_idx * 137.5 + sub_idx * 55.0) % 360.0) * (math.pi / 180.0)
                    origin = [
                        round(dest_pos[0] + dist_km * math.cos(angle_rad), 1),
                        round(dest_pos[1] + dist_km * math.sin(angle_rad), 1),
                        default_alt,
                    ]

                entry: Dict[str, Any] = {
                    "type": ttype_str,
                    "count": sub_count,
                    "origin": origin,
                    "destination": [round(float(dest_pos[0]), 1), round(float(dest_pos[1]), 1), round(float(dest_pos[2]), 1)],
                }
                if resolved_sid:
                    entry["target_site"] = resolved_sid
                waves_by_time.setdefault(spawn_time, []).append(entry)

        built_waves = [
            {"time": float(t), "threats": threats_at_t}
            for t, threats_at_t in sorted(waves_by_time.items(), key=lambda kv: kv[0])
        ]

    raw_dict = {
        "name": name,
        "description": description or f"Custom scenario: {name}",
        "duration": duration,
        "sites": norm_sites,
        "defence": {
            "interceptor": interceptor_config or {
                "speed": 1500.0,
                "cost": 2.0,
                "kill_probability": 0.75,
                "seeker_range": 15.0,
                "max_range": 150.0,
            },
            "launchers": launcher_list,
            "radars": radar_list,
            "salvo_size": salvo_size,
            "doctrine": doctrine,
        },
        "threats": {"waves": built_waves},
        "objective": objective or {"alpha": 0.6, "beta": 0.3, "gamma": 0.1},
    }
    return scenario_from_dict(raw_dict)


def generate_random_scenario(
    difficulty: str = "medium",
    seed: Optional[int] = None,
) -> ScenarioConfig:
    """Generate a randomized scenario for training or evaluation."""
    rng = random.Random(seed)

    presets = {
        "easy": {"threats": (2, 5), "launchers": (1, 2), "sites": 1, "waves": 1, "duration": 240.0},
        "medium": {"threats": (5, 15), "launchers": (2, 3), "sites": 2, "waves": 2, "duration": 300.0},
        "hard": {"threats": (15, 50), "launchers": (3, 5), "sites": 3, "waves": 3, "duration": 360.0},
    }
    if difficulty not in presets:
        raise ValueError(f"Unknown difficulty '{difficulty}'; expected one of {set(presets)}")

    preset = presets[difficulty]
    total_threats = rng.randint(*preset["threats"])
    num_launchers = rng.randint(*preset["launchers"])

    site_templates = [
        ("HEADQUARTERS", "Command HQ"),
        ("AIRSTRIP", "Forward Airstrip"),
        ("BASE", "Garrison Base"),
        ("POWER_PLANT", "Grid Station"),
        ("DEPOT", "Logistics Depot"),
    ]
    chosen_templates = site_templates[: preset["sites"]]
    sites: List[Dict[str, Any]] = []
    for idx, (stype, label) in enumerate(chosen_templates):
        s_angle = (2.0 * math.pi * idx) / max(len(chosen_templates), 1)
        s_rad = 0.0 if idx == 0 else rng.uniform(18.0, 45.0)
        sites.append({
            "id": f"S{idx + 1}",
            "name": label,
            "type": stype,
            "position": [round(s_rad * math.cos(s_angle), 1), round(s_rad * math.sin(s_angle), 1), 0.0],
            "value": SITE_TYPE_DEFAULTS[stype],
        })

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
            target_site = rng.choice(sites)
            dest = [target_site["position"][0], target_site["position"][1], 0.0]
            wave_threats.append({
                "type": ttype,
                "count": group_size,
                "origin": origin,
                "destination": dest,
                "target_site": target_site["id"],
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
        sites=sites,
    )
    _validate_scenario(cfg)
    return cfg
