#!/usr/bin/env python3
"""Seed de-identified synthetic feedback events for MVP demos and testing."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import uuid


def bounded(value: float) -> float:
    return max(0.0, min(100.0, value))


def generate_event(index: int) -> dict:
    predicted = random.uniform(35.0, 80.0)
    fatigue = random.uniform(20.0, 85.0)
    pain = random.uniform(10.0, 75.0)
    emotion = random.uniform(15.0, 90.0)

    symptom_penalty = 0.06 * (fatigue - 50.0) + 0.05 * (pain - 50.0) + 0.04 * (emotion - 50.0)
    noise = random.gauss(0.0, 5.0)
    observed = bounded(predicted - symptom_penalty + noise)

    return {
        "prediction_id": str(uuid.uuid4()),
        "interface_mode": "patient" if index % 3 else "clinician",
        "observed_qol": round(observed, 2),
        "follow_up_months": random.choice([3, 6, 12]),
        "fatigue_impact": round(fatigue, 2),
        "pain_impact": round(pain, 2),
        "emotional_distress": round(emotion, 2),
        "predicted_median": round(predicted, 2),
        "model_version": "cppo-hybrid-v2-mvp",
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "contains_pii": False,
        "synthetic": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed synthetic feedback events for calibration demos")
    parser.add_argument("--count", type=int, default=60, help="Number of events to append")
    parser.add_argument("--output", default="data/feedback_events.jsonl", help="JSONL file path")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for deterministic generation")
    args = parser.parse_args()

    if args.count <= 0:
        print("Count must be a positive integer.")
        return 1

    random.seed(args.seed)
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("a", encoding="utf-8") as handle:
        for i in range(args.count):
            handle.write(json.dumps(generate_event(i)) + "\n")

    print(f"Seeded {args.count} synthetic feedback events into {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
