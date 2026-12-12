"""Main time-stepped headless simulation loop for Intercept."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional, Set, Tuple

import numpy as np

from intercept.simulation.defence import (
    SITE_TYPE_DEFAULTS,
    DefendedSite,
    Interceptor,
    InterceptorConfig,
    Launcher,
    RadarSite,
)
from intercept.simulation.engagement import check_intercept_proximity, resolve_engagement
from intercept.simulation.physics import update_interceptor_position, update_threat_position
from intercept.simulation.scenario import ScenarioConfig, load_scenario
from intercept.simulation.scoreboard import Scoreboard
from intercept.simulation.threats import Threat, ThreatSpawner

# Policy signature: (world_state) -> list of (launcher_id, threat_id) assignments
WTAPolicy = Callable[["WorldState"], List[Tuple[str, str]]]


@dataclass
class WorldState:
    """Mutable state container for a single simulation episode."""
    time: float = 0.0
    dt: float = 0.1
    decision_interval: float = 2.0
    duration: float = 300.0
    threats: List[Threat] = field(default_factory=list)
    interceptors: List[Interceptor] = field(default_factory=list)
    launchers: List[Launcher] = field(default_factory=list)
    radars: List[RadarSite] = field(default_factory=list)
    sites: List[DefendedSite] = field(default_factory=list)
    interceptor_config: InterceptorConfig = field(
        default_factory=lambda: InterceptorConfig(
            speed=1500.0, cost=2.0, kill_probability=0.7, seeker_range=15.0, max_range=150.0
        )
    )
    scoreboard: Scoreboard = field(default_factory=Scoreboard)
    salvo_size: int = 1
    doctrine: str = "shoot_look_shoot"
    pending_waves: List[dict] = field(default_factory=list)
    threat_spawner: ThreatSpawner = field(default_factory=ThreatSpawner)
    next_interceptor_id: int = 0

    def get_active_threats(self) -> List[Threat]:
        """Return all currently alive threats."""
        return [t for t in self.threats if t.alive]

    def get_active_interceptors(self) -> List[Interceptor]:
        """Return all currently in-flight interceptors."""
        return [i for i in self.interceptors if i.alive]

    def get_tracked_threat_ids(self) -> Set[str]:
        """Return IDs of all alive threats currently tracked by any radar."""
        tracked: Set[str] = set()
        active_ids = {t.id for t in self.threats if t.alive}
        for radar in self.radars:
            tracked.update(tid for tid in radar.active_tracks if tid in active_ids)
        return tracked

    def get_threat_by_id(self, threat_id: str) -> Optional[Threat]:
        """Look up a threat by its ID."""
        for threat in self.threats:
            if threat.id == threat_id:
                return threat
        return None

    def get_launcher_by_id(self, launcher_id: str) -> Optional[Launcher]:
        """Look up a launcher by its ID."""
        for launcher in self.launchers:
            if launcher.id == launcher_id:
                return launcher
        return None

    def get_site_by_id(self, site_id: Optional[str]) -> Optional[DefendedSite]:
        """Look up a defended site by its ID."""
        if not site_id:
            return None
        for site in self.sites:
            if site.id == site_id:
                return site
        return None


class Simulation:
    """Time-stepped headless simulation engine for Intercept."""

    def __init__(
        self,
        scenario: ScenarioConfig,
        wta_policy: Optional[WTAPolicy] = None,
        dt: float = 0.1,
        decision_interval: float = 2.0,
        proximity_threshold: float = 0.5,
    ) -> None:
        self.scenario = scenario
        self.wta_policy = wta_policy
        self.proximity_threshold = proximity_threshold
        self._last_decision_time = -decision_interval

        ic = scenario.interceptor_config
        interceptor_cfg = InterceptorConfig(
            speed=float(ic["speed"]),
            cost=float(ic["cost"]),
            kill_probability=float(ic["kill_probability"]),
            seeker_range=float(ic["seeker_range"]),
            max_range=float(ic["max_range"]),
        )

        launchers = [
            Launcher(
                id=str(l["id"]),
                position=np.asarray(l["position"], dtype=np.float64),
                magazine_capacity=int(l["magazine"]),
                magazine_remaining=int(l["magazine"]),
                reload_time=float(l.get("reload_time", 5.0)),
                engagement_range=float(l.get("engagement_range", interceptor_cfg.max_range)),
            )
            for l in scenario.launchers
        ]

        radars = [
            RadarSite(
                id=str(r["id"]),
                position=np.asarray(r["position"], dtype=np.float64),
                max_range=float(r["max_range"]),
                detection_probability=float(r.get("detection_probability", 0.95)),
                max_tracks=int(r.get("max_tracks", 20)),
            )
            for r in scenario.radars
        ]

        sites = [
            DefendedSite(
                id=str(s["id"]),
                name=str(s.get("name", s["id"])),
                site_type=str(s.get("type", s.get("site_type", "BASE"))).upper(),
                position=np.asarray(s["position"], dtype=np.float64),
                value=float(
                    s.get(
                        "value",
                        SITE_TYPE_DEFAULTS.get(str(s.get("type", "BASE")).upper(), 500.0),
                    )
                ),
            )
            for s in getattr(scenario, "sites", [])
        ]

        pending_waves = sorted(
            [dict(w) for w in scenario.waves],
            key=lambda w: float(w.get("time", 0.0)),
        )

        self.state = WorldState(
            time=0.0,
            dt=dt,
            decision_interval=decision_interval,
            duration=scenario.duration,
            launchers=launchers,
            radars=radars,
            sites=sites,
            interceptor_config=interceptor_cfg,
            salvo_size=scenario.salvo_size,
            doctrine=scenario.doctrine,
            pending_waves=pending_waves,
        )

    def _spawn_due_waves(self) -> None:
        """Spawn any threat waves whose scheduled time has arrived."""
        still_pending: List[dict] = []
        sites_by_id = {s.id: s for s in self.state.sites}
        for wave in self.state.pending_waves:
            wave_time = float(wave.get("time", 0.0))
            if self.state.time >= wave_time:
                new_threats = self.state.threat_spawner.spawn_wave(
                    wave,
                    spawn_time=self.state.time,
                    sites_by_id=sites_by_id,
                )
                for threat in new_threats:
                    self.state.threats.append(threat)
                    self.state.scoreboard.record_threat_spawned(
                        value=threat.value,
                        damage_cost=threat.destination_damage_cost,
                    )
                    self.state.scoreboard.log_event(
                        self.state.time,
                        "spawn",
                        threat_id=threat.id,
                        threat_type=threat.threat_type.value,
                        target_site_id=threat.target_site_id,
                        position=threat.position.round(3).tolist(),
                        destination=threat.destination.round(3).tolist(),
                    )
            else:
                still_pending.append(wave)
        self.state.pending_waves = still_pending

    def _execute_wta_decisions(self) -> None:
        """Query the WTA policy and launch assigned interceptors."""
        if self.wta_policy is None:
            return
        if not self.state.get_active_threats():
            return

        assignments = self.wta_policy(self.state) or []
        for launcher_id, threat_id in assignments:
            launcher = self.state.get_launcher_by_id(launcher_id)
            threat = self.state.get_threat_by_id(threat_id)
            if launcher is None or threat is None or not threat.alive:
                continue
            if not launcher.in_range(threat.position):
                continue
            if not launcher.can_fire(self.state.time):
                continue

            if launcher.fire(self.state.time):
                interceptor_id = f"I{self.state.next_interceptor_id:04d}"
                self.state.next_interceptor_id += 1

                direction = threat.position - launcher.position
                dist = float(np.linalg.norm(direction))
                if dist > 1e-6:
                    vel = (direction / dist) * self.state.interceptor_config.speed
                else:
                    vel = np.array([0.0, 0.0, self.state.interceptor_config.speed], dtype=np.float64)

                interceptor = Interceptor(
                    id=interceptor_id,
                    launcher_id=launcher.id,
                    target_id=threat.id,
                    position=launcher.position.copy(),
                    velocity=vel,
                    config=self.state.interceptor_config,
                    launched_at=self.state.time,
                )
                self.state.interceptors.append(interceptor)
                self.state.scoreboard.record_launch(self.state.interceptor_config.cost)
                self.state.scoreboard.log_event(
                    self.state.time,
                    "launch",
                    interceptor_id=interceptor.id,
                    launcher_id=launcher.id,
                    target_id=threat.id,
                    position=launcher.position.round(3).tolist(),
                )

    def step(self) -> bool:
        """Execute one physics timestep.

        Returns:
            ``True`` if the simulation should continue, ``False`` if finished.
        """
        st = self.state

        # 1. Spawn scheduled threat waves
        self._spawn_due_waves()

        # 2. Advance threats & 3. Check destination leaks
        for threat in st.threats:
            if not threat.alive:
                continue
            reached = update_threat_position(threat, st.dt, current_time=st.time)
            if reached or threat.has_reached_destination():
                threat.alive = False
                struck_site = st.get_site_by_id(threat.target_site_id)
                if struck_site is not None:
                    struck_site.hits_taken += 1
                st.scoreboard.record_leak(threat.destination_damage_cost)
                st.scoreboard.log_event(
                    st.time,
                    "leak",
                    threat_id=threat.id,
                    threat_type=threat.threat_type.value,
                    target_site_id=threat.target_site_id,
                    site_name=struck_site.name if struck_site else None,
                    damage_cost=round(threat.destination_damage_cost, 2),
                    position=threat.position.round(3).tolist(),
                )

        # 4. Radar scans
        for radar in st.radars:
            newly_detected = radar.update_tracks(st.threats)
            for tid in newly_detected:
                st.scoreboard.log_event(
                    st.time,
                    "detect",
                    radar_id=radar.id,
                    threat_id=tid,
                )

        # 5. Periodic WTA decision step
        if (st.time - self._last_decision_time) >= st.decision_interval - 1e-9:
            self._execute_wta_decisions()
            self._last_decision_time = st.time

        # 6. Update interceptors & 7. Resolve close-proximity engagements
        for interceptor in st.interceptors:
            if not interceptor.alive:
                continue
            target = st.get_threat_by_id(interceptor.target_id)
            if target is None or not target.alive:
                interceptor.alive = False
                continue

            update_interceptor_position(
                interceptor,
                target.position,
                st.dt,
                target_velocity=target.velocity,
            )

            # Drop interceptor if it flies well past max range without hitting
            launcher = st.get_launcher_by_id(interceptor.launcher_id)
            if launcher is not None:
                flown_dist = float(np.linalg.norm(interceptor.position - launcher.position))
                if flown_dist > interceptor.config.max_range * 1.25:
                    interceptor.alive = False
                    st.scoreboard.log_event(
                        st.time,
                        "miss_timeout",
                        interceptor_id=interceptor.id,
                        target_id=target.id,
                    )
                    continue

            if check_intercept_proximity(interceptor, target, self.proximity_threshold):
                result = resolve_engagement(
                    interceptor,
                    target,
                    salvo_size=st.salvo_size,
                    current_time=st.time,
                )
                interceptor.alive = False
                if result.hit:
                    target.alive = False
                    st.scoreboard.record_kill(target.value)
                    st.scoreboard.log_event(
                        st.time,
                        "kill",
                        interceptor_id=interceptor.id,
                        threat_id=target.id,
                        threat_type=target.threat_type.value,
                        pk=round(result.pk, 4),
                        position=target.position.round(3).tolist(),
                    )
                else:
                    st.scoreboard.log_event(
                        st.time,
                        "miss",
                        interceptor_id=interceptor.id,
                        threat_id=target.id,
                        pk=round(result.pk, 4),
                        position=interceptor.position.round(3).tolist(),
                    )

        # 8. Prune dead entities
        st.threats = [t for t in st.threats if t.alive]
        st.interceptors = [i for i in st.interceptors if i.alive]

        # 9. Advance simulation clock
        st.time += st.dt

        # Completion check: all waves spawned and no active entities, or past duration
        all_resolved = not st.pending_waves and not st.threats and not st.interceptors
        if all_resolved or st.time > st.duration:
            return False
        return True

    def run(self) -> Scoreboard:
        """Run the simulation until completion and return the final scoreboard."""
        while self.step():
            pass
        return self.state.scoreboard

    def run_headless(self, max_steps: Optional[int] = None) -> Scoreboard:
        """Run the simulation headlessly with an optional maximum step count."""
        steps = 0
        while True:
            if max_steps is not None and steps >= max_steps:
                break
            keep_going = self.step()
            steps += 1
            if not keep_going:
                break
        return self.state.scoreboard


def create_simulation_from_file(
    scenario_path: str | Path,
    wta_policy: Optional[WTAPolicy] = None,
    dt: float = 0.1,
    decision_interval: float = 2.0,
) -> Simulation:
    """Load a scenario YAML file and return a configured ``Simulation``."""
    scenario = load_scenario(scenario_path)
    return Simulation(
        scenario=scenario,
        wta_policy=wta_policy,
        dt=dt,
        decision_interval=decision_interval,
    )
