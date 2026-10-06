"""Offline evaluation against a private, manually checked manifest."""
import argparse
import json
import math
from pathlib import Path
from .config import Settings
from .contracts import Options, PipelineError
from .masks import FIELDS

def compare(expected, actual):
    metrics = {}
    for field, truth in expected.items():
        if field not in FIELDS:
            raise ValueError("Unknown expected field: " + field)
        value = actual.get(field)
        metrics[field] = {
            "labelled": 1,
            "accepted": int(value is not None),
            "correct_accepted": int(value is not None and value == truth),
            "wrong_accepted": int(value is not None and value != truth),
            "missed_present": int(truth is not None and value is None),
            "filled_absent": int(truth is None and value is not None),
        }
    return metrics

def main():
    parser = argparse.ArgumentParser(description="Evaluate on a private labelled manifest; print aggregate metrics only")
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    records = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
    pipeline = Settings.from_environment().build_pipeline()
    totals, durations, outcomes, errors = {}, [], {}, 0
    for record in records:
        expected = record["expected"]
        unknown = set(expected) - set(FIELDS)
        if unknown:
            raise ValueError("Unknown expected fields")
        path = args.manifest.parent / record["file"]
        try:
            response = pipeline.run(path.read_bytes(), Options(required_fields=record.get("required_fields", [])))
        except PipelineError:
            errors += 1
            continue
        outcomes[response.status] = outcomes.get(response.status, 0) + 1
        durations.append(response.duration_ms)
        for field, counts in compare(expected, response.vehicle.model_dump()).items():
            bucket = totals.setdefault(field, {k: 0 for k in counts})
            for key, value in counts.items(): bucket[key] += value
    for bucket in totals.values():
        bucket["accepted_precision"] = bucket["correct_accepted"] / bucket["accepted"] if bucket["accepted"] else None
    durations.sort()
    def percentile(fraction):
        return durations[min(len(durations) - 1, max(0, math.ceil(len(durations) * fraction) - 1))] if durations else None
    print(json.dumps({"documents": len(records), "errors": errors, "outcomes": outcomes,
        "fields": totals, "duration_ms_p50": percentile(.5), "duration_ms_p95": percentile(.95)}, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
