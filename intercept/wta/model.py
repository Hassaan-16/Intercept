"""PyTorch actor-critic neural network for Weapon-Target Assignment (WTA).

Uses a sequential discrete action space over ``(launcher_idx, threat_idx)``
pairs plus a ``HOLD`` (no-launch) token at the final index. Invalid pairs
are masked out using the ``StateEncoder`` boolean action mask.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
import torch
import torch.nn as nn
from torch.distributions import Categorical

from intercept.simulation.world import WorldState
from intercept.wta.state_encoder import StateEncoder


class WTAPolicyValueNet(nn.Module):
    """MLP actor-critic network with masked discrete assignment logits."""

    def __init__(
        self,
        input_dim: int,
        max_launchers: int,
        max_threats: int,
        hidden_dim: int = 128,
    ) -> None:
        super().__init__()
        self.input_dim = input_dim
        self.max_launchers = max_launchers
        self.max_threats = max_threats
        self.num_pair_actions = max_launchers * max_threats
        self.num_actions = self.num_pair_actions + 1  # +1 for HOLD / no-op
        self.hidden_dim = hidden_dim

        self.backbone = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.Tanh(),
            nn.Linear(hidden_dim, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.Tanh(),
        )
        self.policy_head = nn.Linear(hidden_dim, self.num_actions)
        self.value_head = nn.Linear(hidden_dim, 1)

        # Orthogonal initialization for stable PPO training
        for module in self.modules():
            if isinstance(module, nn.Linear):
                nn.init.orthogonal_(module.weight, gain=np.sqrt(2.0))
                nn.init.zeros_(module.bias)
        nn.init.orthogonal_(self.policy_head.weight, gain=0.01)
        nn.init.orthogonal_(self.value_head.weight, gain=1.0)

    def forward(
        self,
        obs: torch.Tensor,
        action_mask: Optional[torch.Tensor] = None,
    ) -> Tuple[torch.Tensor, torch.Tensor]:
        """Compute masked action logits and scalar state value.

        Args:
            obs: Float tensor of shape ``(B, input_dim)``.
            action_mask: Optional bool tensor of shape ``(B, num_actions)`` or
                ``(B, max_launchers, max_threats)``. The HOLD action is always
                enabled.

        Returns:
            ``(logits, value)`` with shapes ``(B, num_actions)`` and ``(B,)``.
        """
        features = self.backbone(obs)
        logits = self.policy_head(features)
        value = self.value_head(features).squeeze(-1)

        if action_mask is not None:
            if action_mask.dim() == 3:
                flat_mask = action_mask.reshape(action_mask.size(0), -1)
                hold_valid = torch.ones(
                    (action_mask.size(0), 1), dtype=torch.bool, device=action_mask.device
                )
                full_mask = torch.cat([flat_mask, hold_valid], dim=1)
            else:
                full_mask = action_mask
            logits = logits.masked_fill(~full_mask, -1e9)

        return logits, value

    def act(
        self,
        obs: torch.Tensor,
        action_mask: torch.Tensor,
        deterministic: bool = False,
    ) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        """Sample (or argmax) an action given observation and mask.

        Returns:
            ``(action, log_prob, entropy, value)`` tensors.
        """
        logits, value = self.forward(obs, action_mask)
        dist = Categorical(logits=logits)
        action = logits.argmax(dim=-1) if deterministic else dist.sample()
        return action, dist.log_prob(action), dist.entropy(), value

    def save(self, filepath: str | Path, metadata: Optional[dict] = None) -> None:
        """Save model weights, architecture dimensions, and optional metadata."""
        path = Path(filepath)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "state_dict": self.state_dict(),
            "config": {
                "input_dim": self.input_dim,
                "max_launchers": self.max_launchers,
                "max_threats": self.max_threats,
                "hidden_dim": self.hidden_dim,
            },
            "metadata": metadata or {},
        }
        torch.save(payload, path)

    @classmethod
    def load(
        cls,
        filepath: str | Path,
        device: str | torch.device = "cpu",
    ) -> Tuple["WTAPolicyValueNet", dict]:
        """Load a saved ``WTAPolicyValueNet`` checkpoint and its metadata."""
        payload = torch.load(Path(filepath), map_location=device, weights_only=False)
        cfg = payload["config"]
        model = cls(
            input_dim=cfg["input_dim"],
            max_launchers=cfg["max_launchers"],
            max_threats=cfg["max_threats"],
            hidden_dim=cfg["hidden_dim"],
        ).to(device)
        model.load_state_dict(payload["state_dict"])
        model.eval()
        return model, payload.get("metadata", {})


def decode_action(
    action_idx: int,
    launcher_ids: List[str],
    threat_ids: List[str],
    max_threats: int,
) -> Optional[Tuple[str, str]]:
    """Decode a discrete action index into ``(launcher_id, threat_id)`` or ``None`` (HOLD)."""
    num_pairs = len(launcher_ids) * max_threats
    if action_idx < 0 or action_idx >= num_pairs:
        return None
    l_idx = action_idx // max_threats
    t_idx = action_idx % max_threats
    if l_idx >= len(launcher_ids) or t_idx >= len(threat_ids):
        return None
    return (launcher_ids[l_idx], threat_ids[t_idx])


class LearnedWTAPolicy:
    """Wraps a trained ``WTAPolicyValueNet`` as a callable ``WTAPolicy``."""

    def __init__(
        self,
        model: WTAPolicyValueNet,
        encoder: Optional[StateEncoder] = None,
        deterministic: bool = True,
        device: str | torch.device = "cpu",
    ) -> None:
        self.model = model.to(device)
        self.model.eval()
        self.encoder = encoder or StateEncoder(
            max_threats=model.max_threats,
            max_launchers=model.max_launchers,
        )
        self.deterministic = deterministic
        self.device = torch.device(device)

    @torch.no_grad()
    def __call__(self, world: WorldState) -> List[Tuple[str, str]]:
        """Choose up to one ``(launcher_id, threat_id)`` assignment per ready step."""
        encoded = self.encoder.encode(world)
        if not encoded.action_mask.any():
            return []

        obs = torch.from_numpy(encoded.flatten()).unsqueeze(0).to(self.device)
        mask = torch.from_numpy(encoded.action_mask).unsqueeze(0).to(self.device)
        action, _logp, _ent, _val = self.model.act(obs, mask, deterministic=self.deterministic)

        pair = decode_action(
            int(action.item()),
            encoded.launcher_ids,
            encoded.threat_ids,
            self.encoder.max_threats,
        )
        return [pair] if pair is not None else []
