"""CLI script to train a PyTorch PPO WTA agent and compare against heuristics."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from intercept.simulation.scenario import generate_random_scenario
from intercept.wta.cost_functions import OBJECTIVE_PRESETS
from intercept.wta.evaluation import (
    evaluate_baselines,
    evaluate_policy,
    format_comparison_table,
)
from intercept.wta.model import LearnedWTAPolicy
from intercept.wta.training import PPOConfig, train_wta_ppo


def main() -> int:
    parser = argparse.ArgumentParser(description="Train a PPO WTA model.")
    parser.add_argument(
        "--objective",
        choices=list(OBJECTIVE_PRESETS.keys()),
        default="balanced",
        help="Objective preset (sets alpha, beta, gamma weights).",
    )
    parser.add_argument("--episodes", type=int, default=64, help="Total training episodes.")
    parser.add_argument("--batch-episodes", type=int, default=8, help="Episodes per PPO update.")
    parser.add_argument("--lr", type=float, default=3e-4, help="Adam learning rate.")
    parser.add_argument("--no-curriculum", action="store_true", help="Disable curriculum learning.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed.")
    parser.add_argument(
        "--save-path",
        type=str,
        default=None,
        help="Checkpoint path (defaults to models/wta_<objective>.pt).",
    )
    parser.add_argument(
        "--eval",
        action="store_true",
        help="Evaluate trained model against heuristic baselines after training.",
    )
    parser.add_argument(
        "--eval-scenarios",
        type=int,
        default=10,
        help="Number of held-out medium scenarios for evaluation.",
    )
    args = parser.parse_args()

    weights = OBJECTIVE_PRESETS[args.objective]
    save_path = args.save_path or f"models/wta_{args.objective}.pt"
    run_name = f"wta_{args.objective}"

    cfg = PPOConfig(
        episodes=args.episodes,
        batch_episodes=args.batch_episodes,
        lr=args.lr,
        curriculum=not args.no_curriculum,
        seed=args.seed,
    )

    print(f"Training {run_name} for {cfg.episodes} episodes -> {save_path}")
    model, metrics = train_wta_ppo(
        weights=weights,
        cfg=cfg,
        run_name=run_name,
        save_path=save_path,
        verbose=True,
    )
    metrics_path = f"logs/{run_name}_metrics.json"
    metrics.save_json(metrics_path)
    print(f"Saved model to {save_path} and metrics to {metrics_path}")

    if args.eval:
        scenarios = [
            generate_random_scenario("medium", seed=1000 + i)
            for i in range(args.eval_scenarios)
        ]
        results = evaluate_baselines(scenarios=scenarios, weights=weights, seed=1000)
        rl_summary = evaluate_policy(
            policy_name=f"ppo_{args.objective}",
            policy=LearnedWTAPolicy(model),
            scenarios=scenarios,
            weights=weights,
            seed=1000,
        )
        results.append(rl_summary)
        results.sort(key=lambda r: r.composite_reward, reverse=True)
        print(f"\n=== Evaluation vs Baselines ({args.objective}) ===\n")
        print(format_comparison_table(results))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
