"""Unit tests for the PyTorch WTA model and PPO training pipeline."""

import numpy as np
import torch

from intercept.wta.cost_functions import OBJECTIVE_PRESETS, step_reward
from intercept.wta.model import LearnedWTAPolicy, WTAPolicyValueNet, decode_action
from intercept.wta.state_encoder import StateEncoder
from intercept.wta.training import PPOConfig, train_wta_ppo


def test_model_forward_and_masking():
    encoder = StateEncoder(max_threats=6, max_launchers=2)
    model = WTAPolicyValueNet(
        input_dim=encoder.flat_dim,
        max_launchers=2,
        max_threats=6,
        hidden_dim=32,
    )
    obs = torch.randn(4, encoder.flat_dim)
    mask = torch.zeros(4, 2, 6, dtype=torch.bool)
    mask[:, 0, 1] = True  # Only action index 1 (and HOLD) valid

    logits, value = model(obs, mask)
    assert logits.shape == (4, 13)
    assert value.shape == (4,)
    assert torch.all(logits[:, 0] < -1e8)
    assert torch.all(logits[:, 1] > -1e8)
    assert torch.all(logits[:, 12] > -1e8)


def test_decode_action():
    assert decode_action(0, ["L1", "L2"], ["T0", "T1"], max_threats=4) == ("L1", "T0")
    assert decode_action(5, ["L1", "L2"], ["T0", "T1"], max_threats=4) == ("L2", "T1")
    assert decode_action(8, ["L1", "L2"], ["T0", "T1"], max_threats=4) is None


def test_step_reward():
    w = OBJECTIVE_PRESETS["balanced"]
    r = step_reward(delta_damage=100.0, delta_cost=2.0, delta_value_destroyed=50.0, weights=w, scale=1.0)
    assert np.isclose(r, -60.0 - 0.6 + 5.0)


def test_save_and_load_checkpoint(tmp_path):
    encoder = StateEncoder(max_threats=4, max_launchers=2)
    model = WTAPolicyValueNet(input_dim=encoder.flat_dim, max_launchers=2, max_threats=4, hidden_dim=32)
    ckpt = tmp_path / "wta_test.pt"
    model.save(ckpt, metadata={"tag": "unit-test"})

    loaded, meta = WTAPolicyValueNet.load(ckpt)
    assert meta["tag"] == "unit-test"
    obs = torch.randn(1, encoder.flat_dim)
    with torch.no_grad():
        l1, v1 = model(obs)
        l2, v2 = loaded(obs)
    assert torch.allclose(l1, l2)
    assert torch.allclose(v1, v2)


def test_short_ppo_training_run(tmp_path):
    ckpt = tmp_path / "wta_short.pt"
    cfg = PPOConfig(
        episodes=4,
        batch_episodes=2,
        ppo_epochs=2,
        hidden_dim=32,
        dt=0.5,
        log_dir="",
        seed=7,
    )
    model, metrics = train_wta_ppo(
        weights=OBJECTIVE_PRESETS["balanced"],
        cfg=cfg,
        run_name="test_short",
        save_path=ckpt,
        verbose=False,
    )
    assert ckpt.exists()
    assert len(metrics.episode_rewards) == 4
    assert len(metrics.policy_losses) >= 1
    assert isinstance(LearnedWTAPolicy(model), LearnedWTAPolicy)
