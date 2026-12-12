"""Evaluation harness for comparing WTA policies across scenarios."""

from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import numpy as np

from intercept.simulation.scenario import ScenarioConfig, generate_random_scenario
from intercept.simulation.world import Simulation, WTAPolicy
from intercept.wta.cost_functions import ObjectiveWeights, composite_reward
from intercept.wta.heuristics import HEURISTICS, do_nothing


@dataclass
class PolicySummary:
    """Aggregated evaluation metrics for a single policy across N scenarios."""
    policy_name: str
    episodes: int
    defence_score: float
    leak_rate: float
    cost_per_kill: Optional[float]
    interceptors_per_kill: Optional[float]
    value_destroyed_pct: float
    inventory_efficiency: float
    interceptor_cost_total: float
    damage_incurred: float
    composite_reward: float


def evaluate_policy(
    policy_name: str,
    policy: WTAPolicy,
    scenarios: Sequence[ScenarioConfig],
    weights: Optional[ObjectiveWeights] = None,
    dt: float = 0.2,
    decision_interval: float = 2.0,
    seed: int = 42,
) -> PolicySummary:
    """Run ``policy`` on each scenario and return averaged evaluation metrics."""
    w = weights or ObjectiveWeights()

    defence_scores: List[float] = []
    leak_rates: List[float] = []
    value_destroyed_pcts: List[float] = []
    inv_effs: List[float] = []
    costs: List[float] = []
    damages: List[float] = []
    rewards: List[float] = []
    total_fired = 0
    total_cost = 0.0
    total_kills = 0

    for idx, scenario in enumerate(scenarios):
        # Seed RNG per episode so all policies see identical stochastic rolls
        episode_seed = seed + idx
        random.seed(episode_seed)
        np.random.seed(episode_seed)

        sim = Simulation(
            scenario=scenario,
            wta_policy=policy,
            dt=dt,
            decision_interval=decision_interval,
        )
        sb = sim.run_headless()

        defence_scores.append(sb.defence_score)
        leak_rates.append(sb.leak_rate)
        value_destroyed_pcts.append(sb.value_destroyed_pct)
        inv_effs.append(sb.inventory_efficiency)
        costs.append(sb.interceptor_cost_total)
        damages.append(sb.damage_incurred)
        rewards.append(composite_reward(sb, w))
        total_fired += sb.interceptors_fired
        total_cost += sb.interceptor_cost_total
        total_kills += sb.threats_destroyed

    return PolicySummary(
        policy_name=policy_name,
        episodes=len(scenarios),
        defence_score=float(np.mean(defence_scores)) if defence_scores else 0.0,
        leak_rate=float(np.mean(leak_rates)) if leak_rates else 0.0,
        cost_per_kill=(total_cost / total_kills) if total_kills > 0 else None,
        interceptors_per_kill=(total_fired / total_kills) if total_kills > 0 else None,
        value_destroyed_pct=float(np.mean(value_destroyed_pcts)) if value_destroyed_pcts else 0.0,
        inventory_efficiency=float(np.mean(inv_effs)) if inv_effs else 0.0,
        interceptor_cost_total=float(np.mean(costs)) if costs else 0.0,
        damage_incurred=float(np.mean(damages)) if damages else 0.0,
        composite_reward=float(np.mean(rewards)) if rewards else 0.0,
    )


def evaluate_baselines(
    scenarios: Optional[Sequence[ScenarioConfig]] = None,
    num_scenarios: int = 10,
    difficulty: str = "medium",
    weights: Optional[ObjectiveWeights] = None,
    dt: float = 0.2,
    decision_interval: float = 2.0,
    seed: int = 42,
    include_do_nothing: bool = True,
) -> List[PolicySummary]:
    """Evaluate all 5 heuristic baselines on a shared batch of scenarios."""
    if scenarios is None:
        scenarios = [
            generate_random_scenario(difficulty=difficulty, seed=seed + i)
            for i in range(num_scenarios)
        ]

    policies: Dict[str, WTAPolicy] = {}
    if include_do_nothing:
        policies["do_nothing"] = do_nothing
    policies.update(HEURISTICS)

    results = [
        evaluate_policy(
            policy_name=name,
            policy=fn,
            scenarios=scenarios,
            weights=weights,
            dt=dt,
            decision_interval=decision_interval,
            seed=seed,
        )
        for name, fn in policies.items()
    ]
    results.sort(key=lambda r: r.composite_reward, reverse=True)
    return results


def format_comparison_table(results: Sequence[PolicySummary]) -> str:
    """Format baseline evaluation results as a readable ASCII table."""
    header = (
        f"{'Policy':<24} {'Def%':>7} {'Leak%':>7} {'Val%':>7} "
        f"{'Cost':>7} {'Damage':>8} {'CPK':>7} {'Eff':>6} {'Reward':>9}"
    )
    sep = "-" * len(header)
    lines = [header, sep]
    for r in results:
        cpk = f"{r.cost_per_kill:.2f}" if r.cost_per_kill is not None else "n/a"
        lines.append(
            f"{r.policy_name:<24} "
            f"{r.defence_score * 100:>6.1f}% "
            f"{r.leak_rate * 100:>6.1f}% "
            f"{r.value_destroyed_pct * 100:>6.1f}% "
            f"{r.interceptor_cost_total:>7.1f} "
            f"{r.damage_incurred:>8.1f} "
            f"{cpk:>7} "
            f"{r.inventory_efficiency:>6.2f} "
            f"{r.composite_reward:>9.1f}"
        )
    return "\n".join(lines)


def save_evaluation_json(results: Sequence[PolicySummary], filepath: str | Path) -> None:
    """Save policy evaluation summaries to a JSON file."""
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = [asdict(r) for r in results]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
