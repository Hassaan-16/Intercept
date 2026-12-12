"""CLI script to evaluate all WTA heuristic baselines across scenarios."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from intercept.simulation.scenario import load_scenario
from intercept.wta.cost_functions import OBJECTIVE_PRESETS
from intercept.wta.evaluation import (
    evaluate_baselines,
    format_comparison_table,
    save_evaluation_json,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate WTA heuristic baselines.")
    parser.add_argument(
        "--scenario",
        type=str,
        default=None,
        help="Optional single YAML scenario file to evaluate on.",
    )
    parser.add_argument(
        "--num-scenarios",
        type=int,
        default=10,
        help="Number of random scenarios when --scenario is omitted.",
    )
    parser.add_argument(
        "--difficulty",
        choices=["easy", "medium", "hard"],
        default="medium",
        help="Difficulty for generated scenarios.",
    )
    parser.add_argument(
        "--objective",
        choices=list(OBJECTIVE_PRESETS.keys()),
        default="balanced",
        help="Objective weight preset for composite reward ranking.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for reproducible scenario generation and Pk rolls.",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="experiments/results/baseline_eval.json",
        help="Path to write JSON evaluation summary.",
    )
    args = parser.parse_args()

    weights = OBJECTIVE_PRESETS[args.objective]
    scenarios = [load_scenario(args.scenario)] if args.scenario else None

    results = evaluate_baselines(
        scenarios=scenarios,
        num_scenarios=args.num_scenarios,
        difficulty=args.difficulty,
        weights=weights,
        seed=args.seed,
    )

    label = args.scenario or f"{args.num_scenarios} random {args.difficulty} scenarios"
    print(f"=== WTA Baseline Evaluation ({label} | objective={args.objective}) ===\n")
    print(format_comparison_table(results))
    save_evaluation_json(results, args.output)
    print(f"\nSaved evaluation report to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
