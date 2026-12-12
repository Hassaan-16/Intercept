# Intercept — Architecture Guide

## Layers

1. **Simulation Engine (`intercept/simulation/`)**
   - `threats.py`: `ThreatType`, `Waypoint`, `Threat`, `ThreatSpawner` (parabolic arc for ICBMs, linear for cruise/drone/fighter)
   - `defence.py`: `RadarSite` (RCS/range detection), `Launcher` (finite magazine + reload delay), `InterceptorConfig`, `Interceptor`
   - `physics.py`: point-mass kinematics, waypoint interpolation, proportional navigation guidance, lead-pursuit intercept geometry
   - `engagement.py`: range/seeker/type-adjusted `compute_pk`, `compute_salvo_pk`, `resolve_engagement`
   - `scoreboard.py`: economics ledger (`defence_score`, `leak_rate`, `cost_per_kill`, `inventory_efficiency`) and JSON export
   - `scenario.py`: YAML loader/validator and `generate_random_scenario`
   - `world.py`: `WorldState` and time-stepped `Simulation` loop

2. **WTA Decision Engine (`intercept/wta/`)**
   - `heuristics.py`: 5 baseline policies (`nearest_threat_first`, `highest_value_first`, `highest_damage_first`, `most_urgent_first`, `greedy_cost_effective`) plus `do_nothing`
   - `state_encoder.py`: encodes `WorldState` into normalized per-threat, per-launcher, pairwise, and global arrays plus a boolean `(max_launchers, max_threats)` action mask
   - `cost_functions.py`: `(alpha, beta, gamma)` composite reward/loss and per-step shaped `step_reward`
   - `model.py`: PyTorch `WTAPolicyValueNet` actor-critic with masked discrete `(launcher, threat) + HOLD` logits and `LearnedWTAPolicy` wrapper
   - `training.py`: PPO trainer with GAE, clipping, curriculum learning (`easy` → `medium` → `hard`), and optional TensorBoard logging
   - `evaluation.py`: shared-seed multi-scenario evaluator and ASCII/JSON reporting
   - `experiments.py`: Pareto frontier sweep, doctrine comparison (`shoot_look_shoot` vs `shoot_shoot`), threat-mix sensitivity, ablations, and Markdown report generation

3. **Web Backend (`intercept/api/`)**
   - FastAPI REST routes (`scenarios`, `simulation`, `replay`, `training`), WebSocket `/ws/sim`, and static hosting of `frontend/`

4. **3D Console (`frontend/`)**
   - Zero-build Three.js ESM frontend (`SceneManager.js`, `client.js`, `main.js`, `styles.css`)
   - Supports running scenarios, scrubbing 3D playback, inspecting launcher magazines and event logs, side-by-side policy comparison, and launching PPO training jobs.

## Coordinate Convention

- Simulation: right-handed `(X = East, Y = North, Z = Up)` in kilometres; velocities in m/s.
- Three.js: mapped `(x, z, -y)` so altitude aligns with Three.js `+Y`.
