"""Intercept core simulation package."""

from intercept.simulation.defence import (
    SITE_TYPE_DEFAULTS,
    DefendedSite,
    Interceptor,
    InterceptorConfig,
    Launcher,
    RadarSite,
)
from intercept.simulation.engagement import (
    THREAT_TYPE_DIFFICULTY,
    EngagementResult,
    check_intercept_proximity,
    compute_pk,
    compute_salvo_pk,
    resolve_engagement,
)
from intercept.simulation.physics import (
    can_intercept_in_time,
    compute_distance,
    compute_intercept_time,
    compute_time_to_impact,
    update_interceptor_position,
    update_threat_position,
)
from intercept.simulation.scenario import (
    ScenarioConfig,
    build_custom_scenario,
    generate_random_scenario,
    load_scenario,
    save_scenario,
    scenario_from_dict,
    scenario_to_dict,
)
from intercept.simulation.scoreboard import Scoreboard
from intercept.simulation.threats import (
    THREAT_DEFAULTS,
    Threat,
    ThreatSpawner,
    ThreatType,
    Waypoint,
)
from intercept.simulation.world import (
    Simulation,
    WorldState,
    create_simulation_from_file,
)

__all__ = [
    "ThreatType",
    "Threat",
    "Waypoint",
    "ThreatSpawner",
    "THREAT_DEFAULTS",
    "SITE_TYPE_DEFAULTS",
    "DefendedSite",
    "RadarSite",
    "Launcher",
    "InterceptorConfig",
    "Interceptor",
    "Scoreboard",
    "compute_distance",
    "update_threat_position",
    "update_interceptor_position",
    "compute_time_to_impact",
    "compute_intercept_time",
    "can_intercept_in_time",
    "THREAT_TYPE_DIFFICULTY",
    "EngagementResult",
    "compute_pk",
    "compute_salvo_pk",
    "check_intercept_proximity",
    "resolve_engagement",
    "ScenarioConfig",
    "load_scenario",
    "save_scenario",
    "scenario_from_dict",
    "scenario_to_dict",
    "build_custom_scenario",
    "generate_random_scenario",
    "WorldState",
    "Simulation",
    "create_simulation_from_file",
]
