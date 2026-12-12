"""CLI script to run Phase 4 multi-objective Pareto sweep and research experiments."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from intercept.wta.experiments import (
    compare_doctrines,
    generate_research_report,
    generate_simplex_grid,
    run_ablation_study,
    run_pareto_sweep,
    run_threat_mix_sensitivity,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Phase 4 multi-objective WTA experiments.")
    parser.add_argument("--episodes", type=int, default=16, help="PPO episodes per Pareto point.")
    parser.add_argument(
        "--full-grid",
        action="store_true",
        help="Use full (alpha, beta, gamma) simplex grid (step=0.5) instead of 4 presets.",
    )
    parser.add_argument("--seed", type=int, default=42, help="Base random seed.")
    parser.add_argument(
        "--report-md",
        type=str,
        default="experiments/results/research_report.md",
        help="Output Markdown report path.",
    )
    parser.add_argument(
        "--report-json",
        type=str,
        default="experiments/results/phase4_results.json",
        help="Output JSON data path.",
    )
    args = parser.parse_args()

    grid = generate_simplex_grid(step=0.5) if args.full_grid else None

    print("1/4 Running Pareto sweep...")
    pareto_points = run_pareto_sweep(grid=grid, episodes_per_point=args.episodes, seed=args.seed)
    optimal_count = sum(1 for p in pareto_points if p.is_pareto_optimal)
    print(f"    Evaluated {len(pareto_points)} points ({optimal_count} Pareto-optimal)")

    print("2/4 Comparing engagement doctrines (SLS vs SS)...")
    doctrine_results = compare_doctrines(seed=args.seed)

    print("3/4 Running threat mix sensitivity analysis...")
    sensitivity_results = run_threat_mix_sensitivity(seed=args.seed)

    print("4/4 Running ablation study...")
    ablation_results = run_ablation_study(episodes=args.episodes, seed=args.seed)

    generate_research_report(
        pareto_points=pareto_points,
        doctrine_results=doctrine_results,
        sensitivity_results=sensitivity_results,
        ablation_results=ablation_results,
        output_md=args.report_md,
        output_json=args.report_json,
    )
    print(f"\nReport written to {args.report_md}")
    print(f"Data written to   {args.report_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
