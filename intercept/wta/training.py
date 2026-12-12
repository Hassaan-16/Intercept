"""PPO training loop with curriculum learning and TensorBoard logging."""

from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import torch
import torch.nn as nn

from intercept.simulation.scenario import generate_random_scenario
from intercept.simulation.world import Simulation, WorldState
from intercept.wta.cost_functions import ObjectiveWeights, composite_reward, step_reward
from intercept.wta.model import WTAPolicyValueNet, decode_action
from intercept.wta.state_encoder import StateEncoder

try:
    from torch.utils.tensorboard import SummaryWriter  # type: ignore
except Exception:  # pragma: no cover - optional when tensorboard is missing
    SummaryWriter = None


@dataclass
class PPOConfig:
    """Hyperparameters for PPO training of the WTA policy."""
    episodes: int = 120
    batch_episodes: int = 8
    ppo_epochs: int = 4
    gamma: float = 0.99
    gae_lambda: float = 0.95
    clip_ratio: float = 0.2
    lr: float = 3e-4
    value_coef: float = 0.5
    entropy_coef: float = 0.01
    max_grad_norm: float = 0.5
    hidden_dim: int = 128
    max_threats: int = 20
    max_launchers: int = 5
    dt: float = 0.25
    decision_interval: float = 2.0
    curriculum: bool = True
    seed: int = 42
    log_dir: str = "logs/tensorboard"
    device: str = "cpu"


@dataclass
class TrainingMetrics:
    """History collected across training iterations."""
    episode_rewards: List[float] = field(default_factory=list)
    episode_defence_scores: List[float] = field(default_factory=list)
    episode_leak_rates: List[float] = field(default_factory=list)
    episode_costs: List[float] = field(default_factory=list)
    policy_losses: List[float] = field(default_factory=list)
    value_losses: List[float] = field(default_factory=list)
    entropies: List[float] = field(default_factory=list)

    def save_json(self, filepath: str | Path) -> None:
        path = Path(filepath)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2)


def _curriculum_difficulty(episode_idx: int, total_episodes: int, enabled: bool) -> str:
    """Select scenario difficulty based on training progress."""
    if not enabled or total_episodes <= 0:
        return "medium"
    progress = episode_idx / total_episodes
    if progress < 0.35:
        return "easy"
    if progress < 0.75:
        return "medium"
    return "hard"


def _compute_gae(
    rewards: List[float],
    values: List[float],
    gamma: float,
    gae_lambda: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """Compute Generalized Advantage Estimation (GAE) for a single episode."""
    n = len(rewards)
    advantages = np.zeros(n, dtype=np.float32)
    last_gae = 0.0
    for t in reversed(range(n)):
        next_val = values[t + 1] if t + 1 < n else 0.0
        delta = rewards[t] + gamma * next_val - values[t]
        last_gae = delta + gamma * gae_lambda * last_gae
        advantages[t] = last_gae
    returns = advantages + np.asarray(values, dtype=np.float32)
    return advantages, returns


def _run_episode(
    model: WTAPolicyValueNet,
    encoder: StateEncoder,
    weights: ObjectiveWeights,
    cfg: PPOConfig,
    difficulty: str,
    episode_seed: int,
    device: torch.device,
) -> Tuple[dict, dict]:
    """Roll out one headless episode collecting PPO transitions."""
    random.seed(episode_seed)
    np.random.seed(episode_seed)
    scenario = generate_random_scenario(difficulty=difficulty, seed=episode_seed)

    obs_buf: List[np.ndarray] = []
    mask_buf: List[np.ndarray] = []
    act_buf: List[int] = []
    logp_buf: List[float] = []
    val_buf: List[float] = []
    rew_buf: List[float] = []

    prev_metrics = {"dmg": 0.0, "cost": 0.0, "val": 0.0}

    def policy(world: WorldState) -> List[Tuple[str, str]]:
        # Assign dense reward accumulated since previous decision step
        sb = world.scoreboard
        if rew_buf:
            r = step_reward(
                delta_damage=sb.damage_incurred - prev_metrics["dmg"],
                delta_cost=sb.interceptor_cost_total - prev_metrics["cost"],
                delta_value_destroyed=sb.attacker_value_destroyed - prev_metrics["val"],
                weights=weights,
            )
            rew_buf[-1] += r
        prev_metrics["dmg"] = sb.damage_incurred
        prev_metrics["cost"] = sb.interceptor_cost_total
        prev_metrics["val"] = sb.attacker_value_destroyed

        encoded = encoder.encode(world)
        obs_np = encoded.flatten()
        full_mask = np.concatenate([
            encoded.action_mask.ravel(),
            np.array([True], dtype=bool),
        ])

        obs_t = torch.from_numpy(obs_np).unsqueeze(0).to(device)
        mask_t = torch.from_numpy(full_mask).unsqueeze(0).to(device)

        with torch.no_grad():
            action, logp, _ent, val = model.act(obs_t, mask_t, deterministic=False)

        act_idx = int(action.item())
        obs_buf.append(obs_np)
        mask_buf.append(full_mask)
        act_buf.append(act_idx)
        logp_buf.append(float(logp.item()))
        val_buf.append(float(val.item()))
        rew_buf.append(0.0)

        pair = decode_action(act_idx, encoded.launcher_ids, encoded.threat_ids, encoder.max_threats)
        return [pair] if pair is not None else []

    sim = Simulation(
        scenario=scenario,
        wta_policy=policy,
        dt=cfg.dt,
        decision_interval=cfg.decision_interval,
    )
    sb = sim.run_headless()

    # Flush final step reward delta
    if rew_buf:
        rew_buf[-1] += step_reward(
            delta_damage=sb.damage_incurred - prev_metrics["dmg"],
            delta_cost=sb.interceptor_cost_total - prev_metrics["cost"],
            delta_value_destroyed=sb.attacker_value_destroyed - prev_metrics["val"],
            weights=weights,
        )

    adv, ret = _compute_gae(rew_buf, val_buf, cfg.gamma, cfg.gae_lambda) if rew_buf else (
        np.zeros(0, dtype=np.float32),
        np.zeros(0, dtype=np.float32),
    )

    rollout = {
        "obs": obs_buf,
        "mask": mask_buf,
        "act": act_buf,
        "logp": logp_buf,
        "adv": adv,
        "ret": ret,
    }
    stats = {
        "reward": composite_reward(sb, weights),
        "defence_score": sb.defence_score,
        "leak_rate": sb.leak_rate,
        "cost": sb.interceptor_cost_total,
    }
    return rollout, stats


def train_wta_ppo(
    weights: ObjectiveWeights,
    cfg: Optional[PPOConfig] = None,
    run_name: str = "wta_ppo",
    save_path: Optional[str | Path] = None,
    verbose: bool = True,
) -> Tuple[WTAPolicyValueNet, TrainingMetrics]:
    """Train a ``WTAPolicyValueNet`` using PPO across generated scenarios."""
    cfg = cfg or PPOConfig()
    torch.manual_seed(cfg.seed)
    np.random.seed(cfg.seed)
    random.seed(cfg.seed)

    device = torch.device(cfg.device)
    encoder = StateEncoder(max_threats=cfg.max_threats, max_launchers=cfg.max_launchers)
    model = WTAPolicyValueNet(
        input_dim=encoder.flat_dim,
        max_launchers=cfg.max_launchers,
        max_threats=cfg.max_threats,
        hidden_dim=cfg.hidden_dim,
    ).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=cfg.lr)
    metrics = TrainingMetrics()

    writer = None
    if SummaryWriter is not None and cfg.log_dir:
        tb_path = Path(cfg.log_dir) / run_name
        tb_path.mkdir(parents=True, exist_ok=True)
        writer = SummaryWriter(log_dir=str(tb_path))

    episode_idx = 0
    batch_idx = 0
    while episode_idx < cfg.episodes:
        batch_obs: List[np.ndarray] = []
        batch_mask: List[np.ndarray] = []
        batch_act: List[int] = []
        batch_logp: List[float] = []
        batch_adv: List[np.ndarray] = []
        batch_ret: List[np.ndarray] = []

        n_in_batch = min(cfg.batch_episodes, cfg.episodes - episode_idx)
        batch_rewards: List[float] = []
        batch_def: List[float] = []
        batch_leak: List[float] = []

        for _ in range(n_in_batch):
            diff = _curriculum_difficulty(episode_idx, cfg.episodes, cfg.curriculum)
            rollout, stats = _run_episode(
                model=model,
                encoder=encoder,
                weights=weights,
                cfg=cfg,
                difficulty=diff,
                episode_seed=cfg.seed + episode_idx,
                device=device,
            )
            episode_idx += 1

            metrics.episode_rewards.append(stats["reward"])
            metrics.episode_defence_scores.append(stats["defence_score"])
            metrics.episode_leak_rates.append(stats["leak_rate"])
            metrics.episode_costs.append(stats["cost"])
            batch_rewards.append(stats["reward"])
            batch_def.append(stats["defence_score"])
            batch_leak.append(stats["leak_rate"])

            if rollout["obs"]:
                batch_obs.extend(rollout["obs"])
                batch_mask.extend(rollout["mask"])
                batch_act.extend(rollout["act"])
                batch_logp.extend(rollout["logp"])
                batch_adv.append(rollout["adv"])
                batch_ret.append(rollout["ret"])

        if not batch_obs:
            continue

        obs_t = torch.from_numpy(np.asarray(batch_obs, dtype=np.float32)).to(device)
        mask_t = torch.from_numpy(np.asarray(batch_mask, dtype=bool)).to(device)
        act_t = torch.tensor(batch_act, dtype=torch.long, device=device)
        old_logp_t = torch.tensor(batch_logp, dtype=torch.float32, device=device)
        adv_np = np.concatenate(batch_adv)
        ret_np = np.concatenate(batch_ret)
        adv_t = torch.from_numpy(adv_np).to(device)
        ret_t = torch.from_numpy(ret_np).to(device)

        if adv_t.numel() > 1:
            adv_t = (adv_t - adv_t.mean()) / (adv_t.std() + 1e-8)

        total_p_loss = 0.0
        total_v_loss = 0.0
        total_ent = 0.0

        for _ in range(cfg.ppo_epochs):
            logits, values = model(obs_t, mask_t)
            dist = torch.distributions.Categorical(logits=logits)
            new_logp = dist.log_prob(act_t)
            entropy = dist.entropy().mean()

            ratio = torch.exp(new_logp - old_logp_t)
            surr1 = ratio * adv_t
            surr2 = torch.clamp(ratio, 1.0 - cfg.clip_ratio, 1.0 + cfg.clip_ratio) * adv_t
            policy_loss = -torch.min(surr1, surr2).mean()
            value_loss = nn.functional.mse_loss(values, ret_t)
            loss = policy_loss + cfg.value_coef * value_loss - cfg.entropy_coef * entropy

            optimizer.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), cfg.max_grad_norm)
            optimizer.step()

            total_p_loss += float(policy_loss.item())
            total_v_loss += float(value_loss.item())
            total_ent += float(entropy.item())

        mean_p = total_p_loss / cfg.ppo_epochs
        mean_v = total_v_loss / cfg.ppo_epochs
        mean_e = total_ent / cfg.ppo_epochs
        metrics.policy_losses.append(mean_p)
        metrics.value_losses.append(mean_v)
        metrics.entropies.append(mean_e)

        if writer is not None:
            writer.add_scalar("train/reward", float(np.mean(batch_rewards)), episode_idx)
            writer.add_scalar("train/defence_score", float(np.mean(batch_def)), episode_idx)
            writer.add_scalar("train/leak_rate", float(np.mean(batch_leak)), episode_idx)
            writer.add_scalar("loss/policy", mean_p, batch_idx)
            writer.add_scalar("loss/value", mean_v, batch_idx)
            writer.add_scalar("loss/entropy", mean_e, batch_idx)

        if verbose:
            print(
                f"[{run_name}] ep {episode_idx:>4}/{cfg.episodes} | "
                f"rew {np.mean(batch_rewards):>8.1f} | "
                f"def {np.mean(batch_def)*100:>5.1f}% | "
                f"leak {np.mean(batch_leak)*100:>5.1f}% | "
                f"pi_loss {mean_p:>7.4f} | v_loss {mean_v:>7.4f}"
            )
        batch_idx += 1

    if writer is not None:
        writer.close()

    if save_path is not None:
        model.save(
            save_path,
            metadata={
                "run_name": run_name,
                "weights": asdict(weights),
                "ppo_config": asdict(cfg),
            },
        )

    return model, metrics
