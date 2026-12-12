"""Multi-objective research experiments: Pareto sweep, doctrine, sensitivity, and ablations."""

from __future__ import annotations

import copy
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from intercept.simulation.scenario import ScenarioConfig, generate_random_scenario
from intercept.wta.cost_functions import OBJECTIVE_PRESETS, ObjectiveWeights
from intercept.wta.evaluation import (
    PolicySummary,
    evaluate_baselines,
    evaluate_policy,
    format_comparison_table,
)
from intercept.wta.heuristics import HEURISTICS, greedy_cost_effective
from intercept.wta.model import LearnedWTAPolicy
from intercept.wta.training import PPOConfig, train_wta_ppo


@dataclass
class ParetoPoint:
    """One evaluated (alpha, beta, gamma) configuration on the objective space."""
    alpha: float
    beta: float
    gamma: float
    policy_name: str
    defence_score: float
    cost: float
    value_destroyed_pct: float
    leak_rate: float
    composite_reward: float
    is_pareto_optimal: bool = False


def generate_simplex_grid(step: float = 0.2) -> List[ObjectiveWeights]:
    """Generate (alpha, beta, gamma) weight triplets summing to 1.0."""
    steps = int(round(1.0 / step))
    grid: List[ObjectiveWeights] = []
    for i in range(steps + 1):
        for j in range(steps + 1 - i):
            k = steps - i - j
            grid.append(
                ObjectiveWeights(
                    alpha=round(i * step, 4),
                    beta=round(j * step, 4),
                    gamma=round(k * step, 4),
                )
            )
    return grid


def mark_pareto_frontier(points: List[ParetoPoint]) -> List[ParetoPoint]:
    """Mark non-dominated points maximizing (defence_score, -cost, value_destroyed_pct)."""
    for idx, p in enumerate(points):
        dominated = False
        for jdx, q in enumerate(points):
            if idx == jdx:
                continue
            no_worse = (
                q.defence_score >= p.defence_score
                and q.cost <= p.cost
                and q.value_destroyed_pct >= p.value_destroyed_pct
            )
            strictly_better = (
                q.defence_score > p.defence_score
                or q.cost < p.cost
                or q.value_destroyed_pct > p.value_destroyed_pct
            )
            if no_worse and strictly_better:
                dominated = True
                break
        p.is_pareto_optimal = not dominated
    return points


def run_pareto_sweep(
    grid: Optional[Sequence[ObjectiveWeights]] = None,
    eval_scenarios: Optional[Sequence[ScenarioConfig]] = None,
    episodes_per_point: int = 16,
    batch_episodes: int = 8,
    seed: int = 42,
    include_heuristics: bool = True,
) -> List[ParetoPoint]:
    """Train a PPO model for each (alpha, beta, gamma) point and mark the Pareto frontier."""
    weights_grid = list(grid) if grid is not None else [
        OBJECTIVE_PRESETS["maximise_defence"],
        OBJECTIVE_PRESETS["minimise_cost"],
        OBJECTIVE_PRESETS["maximise_attacker_loss"],
        OBJECTIVE_PRESETS["balanced"],
    ]
    scenarios = list(eval_scenarios) if eval_scenarios is not None else [
        generate_random_scenario("medium", seed=2000 + i) for i in range(5)
    ]

    points: List[ParetoPoint] = []
    for idx, w in enumerate(weights_grid):
        name = f"ppo_a{w.alpha:.1f}_b{w.beta:.1f}_g{w.gamma:.1f}"
        cfg = PPOConfig(
            episodes=episodes_per_point,
            batch_episodes=min(batch_episodes, episodes_per_point),
            hidden_dim=64,
            dt=0.25,
            log_dir="",
            seed=seed + idx * 100,
        )
        model, _metrics = train_wta_ppo(weights=w, cfg=cfg, run_name=name, verbose=False)
        summary = evaluate_policy(
            policy_name=name,
            policy=LearnedWTAPolicy(model),
            scenarios=scenarios,
            weights=w,
            dt=0.25,
            seed=2000,
        )
        points.append(
            ParetoPoint(
                alpha=w.alpha,
                beta=w.beta,
                gamma=w.gamma,
                policy_name=name,
                defence_score=summary.defence_score,
                cost=summary.interceptor_cost_total,
                value_destroyed_pct=summary.value_destroyed_pct,
                leak_rate=summary.leak_rate,
                composite_reward=summary.composite_reward,
            )
        )

    if include_heuristics:
        balanced = OBJECTIVE_PRESETS["balanced"]
        for h_name, h_fn in HEURISTICS.items():
            summary = evaluate_policy(
                policy_name=h_name,
                policy=h_fn,
                scenarios=scenarios,
                weights=balanced,
                dt=0.25,
                seed=2000,
            )
            points.append(
                ParetoPoint(
                    alpha=balanced.alpha,
                    beta=balanced.beta,
                    gamma=balanced.gamma,
                    policy_name=h_name,
                    defence_score=summary.defence_score,
                    cost=summary.interceptor_cost_total,
                    value_destroyed_pct=summary.value_destroyed_pct,
                    leak_rate=summary.leak_rate,
                    composite_reward=summary.composite_reward,
                )
            )

    return mark_pareto_frontier(points)


def compare_doctrines(
    scenarios: Optional[Sequence[ScenarioConfig]] = None,
    weights: Optional[ObjectiveWeights] = None,
    dt: float = 0.25,
    seed: int = 42,
) -> Dict[str, List[PolicySummary]]:
    """Compare all 5 heuristics under ``shoot_look_shoot`` vs ``shoot_shoot``."""
    base_scenarios = list(scenarios) if scenarios is not None else [
        generate_random_scenario("medium", seed=3000 + i) for i in range(6)
    ]
    results: Dict[str, List[PolicySummary]] = {}
    for doctrine in ("shoot_look_shoot", "shoot_shoot"):
        modified: List[ScenarioConfig] = []
        for s in base_scenarios:
            sc = copy.deepcopy(s)
            sc.doctrine = doctrine
            modified.append(sc)
        results[doctrine] = evaluate_baselines(
            scenarios=modified,
            weights=weights or OBJECTIVE_PRESETS["balanced"],
            dt=dt,
            seed=seed,
            include_do_nothing=False,
        )
    return results


def run_threat_mix_sensitivity(
    weights: Optional[ObjectiveWeights] = None,
    dt: float = 0.25,
    seed: int = 42,
) -> Dict[str, List[PolicySummary]]:
    """Evaluate heuristics across pure threat-type mixes (ICBM, CRUISE, DRONE, FIGHTER)."""
    w = weights or OBJECTIVE_PRESETS["balanced"]
    altitudes = {"ICBM": 100.0, "CRUISE": 2.0, "DRONE": 1.0, "FIGHTER": 10.0}
    results: Dict[str, List[PolicySummary]] = {}

    for ttype in ("ICBM", "CRUISE", "DRONE", "FIGHTER"):
        sc = ScenarioConfig(
            name=f"mix_{ttype.lower()}",
            description=f"Pure {ttype} sensitivity test",
            duration=300.0,
            interceptor_config={
                "speed": 1500.0,
                "cost": 2.0,
                "kill_probability": 0.75,
                "seeker_range": 15.0,
                "max_range": 150.0,
            },
            launchers=[
                {"id": "L1", "position": [-20.0, 0.0, 0.0], "magazine": 10, "reload_time": 4.0, "engagement_range": 150.0},
                {"id": "L2", "position": [20.0, 0.0, 0.0], "magazine": 10, "reload_time": 4.0, "engagement_range": 150.0},
            ],
            radars=[
                {"id": "R1", "position": [0.0, 0.0, 0.0], "max_range": 350.0, "detection_probability": 0.98, "max_tracks": 20},
            ],
            salvo_size=2,
            doctrine="shoot_look_shoot",
            waves=[
                {
                    "time": 0.0,
                    "threats": [
                        {"type": ttype, "count": 4, "origin": [-100.0, 120.0, altitudes[ttype]], "destination": [-20.0, 0.0, 0.0]},
                        {"type": ttype, "count": 4, "origin": [100.0, 120.0, altitudes[ttype]], "destination": [20.0, 0.0, 0.0]},
                    ],
                }
            ],
            objective=asdict(w),
        )
        results[ttype] = evaluate_baselines(
            scenarios=[sc],
            weights=w,
            dt=dt,
            seed=seed,
            include_do_nothing=False,
        )
    return results


def run_ablation_study(
    eval_scenarios: Optional[Sequence[ScenarioConfig]] = None,
    episodes: int = 16,
    seed: int = 42,
) -> List[dict]:
    """Compare small vs default network and curriculum on vs off."""
    scenarios = list(eval_scenarios) if eval_scenarios is not None else [
        generate_random_scenario("medium", seed=4000 + i) for i in range(5)
    ]
    weights = OBJECTIVE_PRESETS["balanced"]
    configs = [
        ("h64_curriculum", 64, True),
        ("h128_curriculum", 128, True),
        ("h64_no_curriculum", 64, False),
    ]
    out: List[dict] = []
    for label, hidden_dim, curriculum in configs:
        cfg = PPOConfig(
            episodes=episodes,
            batch_episodes=8,
            hidden_dim=hidden_dim,
            curriculum=curriculum,
            dt=0.25,
            log_dir="",
            seed=seed,
        )
        model, _metrics = train_wta_ppo(weights=weights, cfg=cfg, run_name=label, verbose=False)
        summary = evaluate_policy(
            policy_name=label,
            policy=LearnedWTAPolicy(model),
            scenarios=scenarios,
            weights=weights,
            dt=0.25,
            seed=4000,
        )
        out.append({
            "variant": label,
            "hidden_dim": hidden_dim,
            "curriculum": curriculum,
            "metrics": asdict(summary),
        })
    return out


def generate_research_report(
    pareto_points: Sequence[ParetoPoint],
    doctrine_results: Dict[str, List[PolicySummary]],
    sensitivity_results: Dict[str, List[PolicySummary]],
    ablation_results: Sequence[dict],
    output_md: str | Path = "experiments/results/research_report.md",
    output_json: str | Path = "experiments/results/phase4_results.json",
) -> None:
    """Write Phase 4 findings as both JSON and a Markdown research report."""
    json_path = Path(output_json)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "pareto_sweep": [asdict(p) for p in pareto_points],
                "doctrine_comparison": {
                    k: [asdict(r) for r in v] for k, v in doctrine_results.items()
                },
                "threat_mix_sensitivity": {
                    k: [asdict(r) for r in v] for k, v in sensitivity_results.items()
                },
                "ablations": list(ablation_results),
            },
            f,
            indent=2,
        )

    lines: List[str] = [
        "# Intercept — Phase 4 Multi-Objective Research Report",
        "",
        "## 1. Pareto Frontier Sweep",
        "",
        "| Policy | α | β | γ | Def% | Cost | Val% | Leak% | Reward | Pareto Optimal |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|:---:|",
    ]
    for p in pareto_points:
        star = "YES" if p.is_pareto_optimal else "no"
        lines.append(
            f"| `{p.policy_name}` | {p.alpha:.1f} | {p.beta:.1f} | {p.gamma:.1f} | "
            f"{p.defence_score*100:.1f}% | {p.cost:.1f} | {p.value_destroyed_pct*100:.1f}% | "
            f"{p.leak_rate*100:.1f}% | {p.composite_reward:.1f} | {star} |"
        )

    lines.extend(["", "## 2. Engagement Doctrine Comparison", ""])
    for doctrine, res in doctrine_results.items():
        lines.append(f"### `{doctrine}`")
        lines.append("```text")
        lines.append(format_comparison_table(res))
        lines.append("```")
        lines.append("")

    lines.extend(["## 3. Threat Mix Sensitivity", ""])
    for ttype, res in sensitivity_results.items():
        best = res[0]
        lines.append(
            f"- **{ttype}**: best heuristic `{best.policy_name}` "
            f"(Def `{best.defence_score*100:.1f}%`, Val `{best.value_destroyed_pct*100:.1f}%`, "
            f"Cost `{best.interceptor_cost_total:.1f}`, Reward `{best.composite_reward:.1f}`)"
        )

    lines.extend([
        "",
        "## 4. Ablation Study",
        "",
        "| Variant | hidden_dim | Curriculum | Def% | Leak% | Cost | Reward |",
        "|---|---:|:---:|---:|---:|---:|---:|",
    ])
    for row in ablation_results:
        m = row["metrics"]
        lines.append(
            f"| `{row['variant']}` | {row['hidden_dim']} | {row['curriculum']} | "
            f"{m['defence_score']*100:.1f}% | {m['leak_rate']*100:.1f}% | "
            f"{m['interceptor_cost_total']:.1f} | {m['composite_reward']:.1f} |"
        )

    md_path = Path(output_md)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
