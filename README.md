# Intercept — WTA-Focused Defensive Missile System

A simulated integrated air-and-missile defense system focused on solving the
**Weapon-Target Assignment (WTA)** problem using PyTorch reinforcement learning,
with a FastAPI backend and a Three.js 3D playback console.

## Quick Start (Windows)

Double-click [`run.bat`](run.bat) or run from PowerShell / CMD:

```bat
run.bat server       :: Launch 3D web console at http://127.0.0.1:8000
run.bat sim          :: Run headless simulation -> logs/events.json
run.bat eval         :: Evaluate all 5 heuristic baselines
run.bat train        :: Train PPO WTA agent (balanced objective)
run.bat sweep        :: Run Phase 4 Pareto sweep + research report
run.bat test         :: Run pytest suite
run.bat install      :: Create .venv and install all dependencies
```

`run.bat` automatically picks `.venv\Scripts\python.exe` if present, then the
Windows `py` launcher, then `python`.

## CLI Commands (Direct)

```bash
# Headless simulation
py scripts/run_sim.py --scenario intercept/config/scenarios/mixed_salvo.yaml --output logs/events.json

# Heuristic baseline evaluation
py scripts/evaluate.py --num-scenarios 10 --difficulty medium --objective balanced

# Train PPO model for any objective preset
py scripts/train.py --objective maximise_defence --episodes 64 --eval
py scripts/train.py --objective minimise_cost --episodes 64 --eval
py scripts/train.py --objective maximise_attacker_loss --episodes 64 --eval

# Multi-objective Pareto sweep, doctrine comparison, sensitivity, ablations
py scripts/sweep.py --episodes 16

# Start web app + 3D console
py scripts/run_server.py
```

## Web App & API

Start the server and open **http://127.0.0.1:8000**.

| Endpoint | Description |
|---|---|
| `GET /api/health` | Health check |
| `GET /api/scenarios` | List built-in YAML scenarios |
| `GET /api/policies` | List heuristic baselines and saved `models/*.pt` checkpoints |
| `POST /api/sim/run` | Run simulation, export JSON event log, return 3D playback frames |
| `POST /api/sim/compare` | Side-by-side comparison of two policies on identical scenario/seed |
| `GET /api/replays` | List saved JSON replay logs in `logs/` |
| `POST /api/training/start` | Launch background PPO training job |
| `GET /api/training/jobs/{job_id}` | Poll training job status and metrics |
| `WS /ws/sim` | Stream live simulation frames over WebSocket |

## Pre-trained Checkpoints

Initial 24-episode PPO smoke-run checkpoints are saved under `models/`:
- `models/wta_maximise_defence.pt`
- `models/wta_minimise_cost.pt`
- `models/wta_maximise_attacker_loss.pt`

## Documentation

- [Project Plan](documents/INTERCEPT_PLAN.md)
- [Architecture & API Guide](documents/ARCHITECTURE.md)
- [Phase 4 Research Report](experiments/results/research_report.md)
