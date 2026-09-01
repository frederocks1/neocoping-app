#!/usr/bin/env python3
"""Run a scheduled/manual calibration update from de-identified feedback events."""

from __future__ import annotations

import argparse
from pathlib import Path

from python.recalibration import (
    fit_calibration_state,
    read_feedback_events,
    save_calibration_state,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Fit calibration state from feedback events.")
    parser.add_argument("--feedback", default="data/feedback_events.jsonl", help="Path to feedback JSONL")
    parser.add_argument("--state", default="data/calibration_state.json", help="Output calibration state JSON")
    parser.add_argument("--min-events", type=int, default=30, help="Minimum required valid events")
    args = parser.parse_args()

    feedback_path = Path(args.feedback)
    state_path = Path(args.state)

    events = read_feedback_events(feedback_path)
    result = fit_calibration_state(events, min_events=args.min_events)

    if not result.ok or result.state is None:
        print(f"Calibration not updated: {result.message}")
        return 1

    save_calibration_state(result.state, state_path)
    print(f"Calibration updated: {state_path}")
    print(f"Events used: {result.state['n_events']}")
    metrics = result.state.get("metrics", {})
    print(f"MAE before: {metrics.get('pre_mae'):.3f}")
    print(f"MAE after:  {metrics.get('post_mae'):.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
