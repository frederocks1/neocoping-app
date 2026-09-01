"""Utilities for scheduled and manual QoL calibration updates.

This module fits a lightweight linear calibration layer from de-identified
feedback events and persists calibration state for use at prediction time.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import numpy as np


@dataclass
class CalibrationResult:
    ok: bool
    state: dict[str, Any] | None
    message: str


def _bounded(value: float) -> float:
    return float(max(0.0, min(100.0, value)))


def _as_float(value: Any, default: float = 50.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _feature_row(record: dict[str, Any]) -> list[float]:
    pred = _as_float(record.get("predicted_median"), default=np.nan)
    fatigue = _as_float(record.get("fatigue_impact"), default=50.0) - 50.0
    pain = _as_float(record.get("pain_impact"), default=50.0) - 50.0
    emotion = _as_float(record.get("emotional_distress"), default=50.0) - 50.0
    return [1.0, pred, fatigue, pain, emotion]


def read_feedback_events(path: str | Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    p = Path(path)
    if not p.exists():
        return events
    with p.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("predicted_median") is None or rec.get("observed_qol") is None:
                continue
            events.append(rec)
    return events


def fit_calibration_state(events: list[dict[str, Any]], min_events: int = 30) -> CalibrationResult:
    if len(events) < min_events:
        return CalibrationResult(
            ok=False,
            state=None,
            message=f"Need at least {min_events} feedback events with observed_qol and predicted_median.",
        )

    x_rows: list[list[float]] = []
    y_vals: list[float] = []
    for rec in events:
        row = _feature_row(rec)
        if not np.isfinite(row[1]):
            continue
        obs = _as_float(rec.get("observed_qol"), default=np.nan)
        if not np.isfinite(obs):
            continue
        x_rows.append(row)
        y_vals.append(obs)

    if len(y_vals) < min_events:
        return CalibrationResult(
            ok=False,
            state=None,
            message=f"Only {len(y_vals)} valid events after filtering; need at least {min_events}.",
        )

    x = np.asarray(x_rows, dtype=float)
    y = np.asarray(y_vals, dtype=float)

    ridge_lambda = 1e-3
    reg = np.eye(x.shape[1]) * ridge_lambda
    reg[0, 0] = 0.0
    coeff = np.linalg.solve(x.T @ x + reg, x.T @ y)

    raw_pred = x[:, 1]
    cal_pred = x @ coeff

    raw_err = y - raw_pred
    cal_err = y - cal_pred

    state = {
        "enabled": True,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "n_events": int(len(y_vals)),
        "min_events": int(min_events),
        "coefficients": {
            "intercept": float(coeff[0]),
            "predicted_median": float(coeff[1]),
            "fatigue_centered": float(coeff[2]),
            "pain_centered": float(coeff[3]),
            "emotional_centered": float(coeff[4]),
        },
        "metrics": {
            "pre_mae": float(np.mean(np.abs(raw_err))),
            "post_mae": float(np.mean(np.abs(cal_err))),
            "pre_bias": float(np.mean(raw_err)),
            "post_bias": float(np.mean(cal_err)),
        },
    }

    return CalibrationResult(ok=True, state=state, message="Calibration model updated.")


def save_calibration_state(state: dict[str, Any], path: str | Path) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8") as handle:
        json.dump(state, handle, indent=2)


def load_calibration_state(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        return {"enabled": False, "message": "No calibration model available yet."}
    with p.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def apply_calibration(state: dict[str, Any], predicted_median: float, fatigue: float | None, pain: float | None, emotion: float | None) -> dict[str, float | bool]:
    if not state.get("enabled"):
        return {
            "applied": False,
            "calibrated_median": _bounded(predicted_median),
            "delta": 0.0,
        }

    coeff = state.get("coefficients", {})
    fatigue_c = _as_float(fatigue, default=50.0) - 50.0
    pain_c = _as_float(pain, default=50.0) - 50.0
    emotion_c = _as_float(emotion, default=50.0) - 50.0

    calibrated = (
        float(coeff.get("intercept", 0.0))
        + float(coeff.get("predicted_median", 1.0)) * float(predicted_median)
        + float(coeff.get("fatigue_centered", 0.0)) * fatigue_c
        + float(coeff.get("pain_centered", 0.0)) * pain_c
        + float(coeff.get("emotional_centered", 0.0)) * emotion_c
    )
    calibrated = _bounded(calibrated)
    return {
        "applied": True,
        "calibrated_median": calibrated,
        "delta": float(calibrated - predicted_median),
    }
