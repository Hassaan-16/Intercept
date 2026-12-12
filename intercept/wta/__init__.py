"""Weapon-Target Assignment (WTA) heuristics, state encoder, ML model, and evaluation."""

from intercept.wta.cost_functions import (
    OBJECTIVE_PRESETS,
    ObjectiveWeights,
    composite_loss,
    composite_reward,
    step_reward,
)
from intercept.wta.evaluation import (
    PolicySummary,
    evaluate_baselines,
    evaluate_policy,
    format_comparison_table,
    save_evaluation_json,
)
from intercept.wta.heuristics import (
    HEURISTICS,
    do_nothing,
    greedy_cost_effective,
    highest_damage_first,
    highest_value_first,
    most_urgent_first,
    nearest_threat_first,
)
from intercept.wta.model import LearnedWTAPolicy, WTAPolicyValueNet, decode_action
from intercept.wta.state_encoder import (
    GLOBAL_FEATURE_DIM,
    LAUNCHER_FEATURE_DIM,
    PAIRWISE_FEATURE_DIM,
    THREAT_FEATURE_DIM,
    EncodedState,
    StateEncoder,
)
from intercept.wta.training import PPOConfig, TrainingMetrics, train_wta_ppo

__all__ = [
    "ObjectiveWeights",
    "OBJECTIVE_PRESETS",
    "composite_reward",
    "composite_loss",
    "step_reward",
    "HEURISTICS",
    "do_nothing",
    "nearest_threat_first",
    "highest_value_first",
    "highest_damage_first",
    "most_urgent_first",
    "greedy_cost_effective",
    "EncodedState",
    "StateEncoder",
    "THREAT_FEATURE_DIM",
    "LAUNCHER_FEATURE_DIM",
    "PAIRWISE_FEATURE_DIM",
    "GLOBAL_FEATURE_DIM",
    "WTAPolicyValueNet",
    "LearnedWTAPolicy",
    "decode_action",
    "PPOConfig",
    "TrainingMetrics",
    "train_wta_ppo",
    "PolicySummary",
    "evaluate_policy",
    "evaluate_baselines",
    "format_comparison_table",
    "save_evaluation_json",
]
