# Intercept — Defensive Missile System with ML-Optimized WTA

A simulated integrated air-and-missile defense system focused on solving the
**Weapon-Target Assignment (WTA)** problem using reinforcement learning.

## Quick Start

```bash
# Install Python dependencies
pip install -e ".[dev]"

# Run a headless simulation with heuristic baseline
python scripts/run_sim.py --scenario intercept/config/scenarios/mixed_salvo.yaml

# Run tests
pytest

# Launch the web app (Phase 5+)
python scripts/run_server.py
```

## Project Structure

See [INTERCEPT_PLAN.md](docs/INTERCEPT_PLAN.md) for the full architecture and development plan.

## License

Private — All rights reserved.
