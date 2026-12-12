"""Pydantic request and response schemas for the Intercept web API."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class SiteInput(BaseModel):
    """A defended installation (airstrip, base, headquarters, etc.)."""
    id: str = Field(default="S1")
    name: str = Field(default="Central HQ")
    type: str = Field(default="HEADQUARTERS", description="HEADQUARTERS, AIRSTRIP, BASE, POWER_PLANT, DEPOT, CITY, or custom")
    position: List[float] = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    value: Optional[float] = Field(default=None, ge=0.0)


class LauncherInput(BaseModel):
    """A defensive interceptor launcher battery."""
    id: str = Field(default="L1")
    position: List[float] = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    magazine: int = Field(default=10, ge=0, le=2000)
    reload_time: float = Field(default=5.0, ge=0.0, le=300.0)
    engagement_range: float = Field(default=150.0, ge=5.0, le=2000.0)


class RadarInput(BaseModel):
    """A ground radar station."""
    id: str = Field(default="R1")
    position: List[float] = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    max_range: float = Field(default=300.0, ge=10.0, le=5000.0)
    detection_probability: float = Field(default=0.95, ge=0.0, le=1.0)
    max_tracks: int = Field(default=25, ge=1, le=2000)


class AttackerGroupInput(BaseModel):
    """A group of incoming attackers of a chosen type and count."""
    type: str = Field(default="CRUISE", description="ICBM, CRUISE, DRONE, or FIGHTER")
    count: int = Field(default=2, ge=0, le=500)
    target_site: Optional[str] = Field(default="AUTO", description="Target site ID or 'AUTO'")
    bearing: str = Field(default="AUTO", description="AUTO, N, NE, E, SE, S, SW, W, NW")
    distance_km: Optional[float] = Field(default=140.0, ge=5.0, le=3000.0)
    origin: Optional[List[float]] = Field(default=None)
    destination: Optional[List[float]] = Field(default=None)
    spawn_time: float = Field(default=0.0, ge=0.0, le=7200.0)


class InterceptorInput(BaseModel):
    """Interceptor missile parameters."""
    speed: float = Field(default=1500.0, ge=50.0, le=50000.0)
    cost: float = Field(default=2.0, ge=0.0)
    kill_probability: float = Field(default=0.75, ge=0.01, le=1.0)
    seeker_range: float = Field(default=15.0, ge=0.0)
    max_range: float = Field(default=150.0, ge=1.0)


class CustomScenarioPayload(BaseModel):
    """User-authored custom scenario definition."""
    name: str = Field(default="custom_defense", min_length=1, max_length=120)
    description: str = Field(default="")
    duration: float = Field(default=300.0, ge=10.0, le=10000.0)
    sites: List[SiteInput] = Field(default_factory=list)
    launchers: List[LauncherInput] = Field(default_factory=list)
    radars: List[RadarInput] = Field(default_factory=list)
    attackers: List[AttackerGroupInput] = Field(default_factory=list)
    waves: Optional[List[Dict[str, Any]]] = Field(default=None)
    interceptor: Optional[InterceptorInput] = Field(default=None)
    salvo_size: int = Field(default=2, ge=1, le=5)
    doctrine: str = Field(default="shoot_look_shoot")
    objective: Optional[Dict[str, float]] = Field(default=None)
    overwrite: bool = Field(default=True)


class SimulationRunRequest(BaseModel):
    """Request payload to execute a simulation and capture 3D replay frames."""
    scenario_name: str = Field(default="mixed_salvo.yaml", description="YAML filename in config/scenarios/")
    custom_scenario: Optional[CustomScenarioPayload] = Field(
        default=None,
        description="Optional inline custom scenario payload (overrides scenario_name when set)",
    )
    policy: str = Field(default="greedy_cost_effective", description="Heuristic name, 'do_nothing', or checkpoint name")
    objective: str = Field(default="balanced", description="Objective preset for composite reward")
    doctrine: Optional[str] = Field(default=None, description="Optional override: shoot_look_shoot or shoot_shoot")
    salvo_size: Optional[int] = Field(default=None, ge=1, le=5)
    dt: float = Field(default=0.25, gt=0.01, le=2.0)
    frame_stride: int = Field(default=4, ge=1, le=20, description="Capture 1 replay frame every N physics steps")
    seed: int = Field(default=42)
    save_log: bool = Field(default=True)


class TrainingStartRequest(BaseModel):
    """Request payload to launch a background PPO training job."""
    objective: str = Field(default="balanced")
    episodes: int = Field(default=32, ge=4, le=500)
    batch_episodes: int = Field(default=8, ge=1, le=64)
    lr: float = Field(default=3e-4, gt=0.0)
    curriculum: bool = Field(default=True)
    seed: int = Field(default=42)


class CompareRequest(BaseModel):
    """Compare two policies side-by-side on the same scenario and seed."""
    scenario_name: str = Field(default="mixed_salvo.yaml")
    custom_scenario: Optional[CustomScenarioPayload] = Field(default=None)
    policy_a: str = Field(default="greedy_cost_effective")
    policy_b: str = Field(default="nearest_threat_first")
    objective: str = Field(default="balanced")
    dt: float = Field(default=0.25, gt=0.01, le=2.0)
    frame_stride: int = Field(default=4, ge=1, le=20)
    seed: int = Field(default=42)


class ScenarioSummary(BaseModel):
    """Lightweight scenario listing entry."""
    filename: str
    name: str
    description: str
    duration: float
    sites: int = 0
    launchers: int
    radars: int
    salvo_size: int
    doctrine: str
    is_custom: bool = False


class SimulationReplayResponse(BaseModel):
    """Full simulation summary plus frame-by-frame positions for 3D playback."""
    scenario: Dict[str, Any]
    policy: str
    objective: str
    summary: Dict[str, Any]
    composite_reward: float
    frames: List[Dict[str, Any]]
    events: List[Dict[str, Any]]
    log_file: Optional[str] = None
