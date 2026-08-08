"""Pure prediction functions for the fitted CPPO ordinal QoL model."""

from __future__ import annotations

from typing import Mapping, Sequence

import numpy as np


DEFAULT_LEVELS = np.array(
    [0.0, 8.33, 16.67, 25.0, 33.33, 41.67, 50.0, 58.33, 66.67, 75.0, 83.33, 91.67, 100.0]
)


def threshold_scores(
    draws: Mapping[str, np.ndarray],
    *,
    age: float,
    baseline_ghs: float,
    perceived_recurrence_risk: float,
    chemo_idx: int,
    surgery_mast: int,
    tnm_stage: int,
    axillary_full: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Return posterior common and threshold-specific patient scores.

    The returned arrays have shapes ``(draws,)`` and ``(draws, cutpoints)``.
    Higher scores shift probability toward higher QoL categories.
    """
    if chemo_idx not in (1, 2, 3):
        raise ValueError("chemo_idx must be 1, 2, or 3")
    if surgery_mast not in (0, 1) or axillary_full not in (0, 1):
        raise ValueError("surgery_mast and axillary_full must be binary")
    if tnm_stage not in (1, 2, 3, 4):
        raise ValueError("tnm_stage must be between 1 and 4")

    common_score = (
        draws["beta_baseline"] * float(baseline_ghs)
        + draws["beta_perceived"] * float(perceived_recurrence_risk)
        + draws["beta_tnm"] * float(tnm_stage)
        + draws["beta_chemo"][:, chemo_idx - 1]
        + draws["beta_axillary"] * float(axillary_full)
        + draws["beta_surgery_common"] * float(surgery_mast)
        + draws["beta_age_common"] * float(age)
    )
    threshold_slope = (
        float(surgery_mast) * draws["gamma_surgery_slope"]
        + float(age) * draws["gamma_age_slope"]
    )
    scores = common_score[:, None] + threshold_slope[:, None] * draws["jj_centered"][None, :]
    return common_score, scores


def predict_qol(
    draws: Mapping[str, np.ndarray],
    *,
    age: float,
    baseline_ghs: float,
    perceived_recurrence_risk: float,
    chemo_idx: int,
    surgery_mast: int,
    tnm_stage: int,
    axillary_full: int,
    levels: Sequence[float] = DEFAULT_LEVELS,
) -> dict[str, np.ndarray | float]:
    """Apply the ordinal-logit link and summarize posterior QoL predictions."""
    level_values = np.asarray(levels, dtype=float)
    cutpoints = np.asarray(draws["c"], dtype=float)
    if level_values.size != cutpoints.shape[1] + 1:
        raise ValueError("levels must contain exactly one more value than the model cutpoints")

    common_score, scores = threshold_scores(
        draws,
        age=age,
        baseline_ghs=baseline_ghs,
        perceived_recurrence_risk=perceived_recurrence_risk,
        chemo_idx=chemo_idx,
        surgery_mast=surgery_mast,
        tnm_stage=tnm_stage,
        axillary_full=axillary_full,
    )
    cumulative = 1.0 / (1.0 + np.exp(np.clip(scores - cutpoints, -700, 700)))
    probabilities = np.empty((cutpoints.shape[0], level_values.size))
    probabilities[:, 0] = cumulative[:, 0]
    probabilities[:, 1:-1] = np.diff(cumulative, axis=1)
    probabilities[:, -1] = 1.0 - cumulative[:, -1]
    probabilities = np.clip(probabilities, 0.0, 1.0)
    probabilities /= probabilities.sum(axis=1, keepdims=True)

    expected_qol = probabilities @ level_values
    interval = np.quantile(expected_qol, [0.025, 0.975])
    return {
        "common_score": common_score,
        "threshold_scores": scores,
        "qol_distribution": probabilities.mean(axis=0),
        "expected_qol_draws": expected_qol,
        "median": float(np.median(expected_qol)),
        "credible_interval": interval,
    }