"""Pydantic request and response schemas for the Intercept web API."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class SimulationRunRequest(BaseModel):
    """Request payload to execute a simulation and capture 3D replay frames."""
    scenario_name: str = Field(default="mixed_salvo.yaml", description="YAML filename in config/scenarios/")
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
    launchers: int
    radars: int
    salvo_size: int
    doctrine: str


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
