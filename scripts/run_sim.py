"""CLI entry point to run a headless Intercept simulation."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow running directly as `python scripts/run_sim.py` without installing package
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from intercept.simulation.world import create_simulation_from_file


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a headless Intercept simulation.")
    parser.add_argument(
        "--scenario",
        type=str,
        default="intercept/config/scenarios/mixed_salvo.yaml",
        help="Path to the scenario YAML file.",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="logs/events.json",
        help="Path to write JSON event logs.",
    )
    parser.add_argument(
        "--dt",
        type=float,
        default=0.1,
        help="Physics timestep in seconds.",
    )
    args = parser.parse_args()

    sim = create_simulation_from_file(args.scenario, wta_policy=None, dt=args.dt)
    scoreboard = sim.run_headless()
    print(scoreboard)
    scoreboard.export_events_json(args.output)
    print(f"\nExported {len(scoreboard.events)} events to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
