"""Reproduce the JavaScript baseline and compare equal-size training samples."""

import argparse
from collections import Counter, defaultdict
from datetime import date, timedelta
from hashlib import sha256
import json
from math import exp, log1p
from pathlib import Path
from random import Random
from statistics import mean

HORIZON = timedelta(days=90)
BUDGETS = (0.05, 0.10, 0.20)
SPLITS = ("temporal", "cross-project-temporal")


def history(row):
    return log1p(row["pastChanges"])


def combined(row):
    return (history(row), log1p(row["debtCount"]), row["severity"] / 5,
            log1p(row.get("oldestDebtDays", 0)) / 5)


def fit(rows, features):
    # Group identical feature/label vectors to avoid recalculating the gradient.
    examples = Counter(((1, *features(row)), int(row["futureChanges"] > 0)) for row in rows)
    weights = [0.0] * len(next(iter(examples))[0])

    def logit(vector):
        return sum(value * weight for value, weight in zip(vector, weights))

    for _ in range(250):
        gradient = [0.0] * len(weights)
        for (vector, label), count in examples.items():
            error = (1 / (1 + exp(-logit(vector))) - label) * count
            for index, value in enumerate(vector):
                gradient[index] += error * value
        for index, weight in enumerate(weights):
            weights[index] -= 0.08 * (gradient[index] / len(rows) + (0.01 * weight if index else 0))

    return lambda row: logit((1, *features(row)))


def score_at_budgets(group, score):
    items = sorted(((score(row), row["futureChanges"]) for row in group), reverse=True)
    positives = sum(changes > 0 for _, changes in items)
    touches = sum(changes for _, changes in items)
    for fraction in BUDGETS:
        budget = int(len(items) * fraction)
        captured = captured_touches = 0.0
        if budget:
            cutoff = items[budget - 1][0]
            above = [changes for value, changes in items if value > cutoff]
            tied = [changes for value, changes in items if value == cutoff]
            weight = (budget - len(above)) / len(tied)
            captured = sum(changes > 0 for changes in above) + weight * sum(changes > 0 for changes in tied)
            captured_touches = sum(above) + weight * sum(tied)
        yield {
            "fraction": fraction, "budget": budget, "candidates": len(items),
            "positives": positives, "touches": touches, "captured": captured,
            "capturedTouches": captured_touches,
            "recall": captured / positives if positives else None,
            "precision": captured / budget if budget else None,
            "touchShare": captured_touches / touches if touches else None,
            "expectedRandomRecall": budget / len(items) if positives else None,
        }


def has_both_classes(rows):
    return len({row["futureChanges"] > 0 for row in rows}) == 2


def evaluate(rows, seeds):
    groups = defaultdict(list)
    for row in rows:
        groups[row["project"], date.fromisoformat(row["date"])].append(row)
    baseline, paired = [], []
    for (project, cutoff), group in sorted(groups.items()):
        # Apply the same strict embargo as the existing JavaScript pilot.
        last_training_date = cutoff - HORIZON
        pools = {split: [] for split in SPLITS}
        for (other_project, when), observations in groups.items():
            if when < last_training_date:
                split = SPLITS[0] if other_project == project else SPLITS[1]
                pools[split].extend(observations)
        key = {"project": project, "date": cutoff.isoformat()}
        full = {}
        for split, train in pools.items():
            if not has_both_classes(train):
                continue
            methods = {
                "severity": lambda row: row["severity"],
                "debtCount": lambda row: row["debtCount"],
                "history": history,
                "historyModel": fit(train, lambda row: (history(row),)),
                "combined": fit(train, combined),
            }
            for method, score in methods.items():
                records = list(score_at_budgets(group, score))
                baseline.extend(dict(key, validation=split, method=method, trainRows=len(train), **record)
                                for record in records)
                if method == "combined":
                    full[split] = records
        if len(full) < 2 or not full[SPLITS[0]][0]["positives"]:
            continue

        size = min(map(len, pools.values()))
        for seed in range(seeds):
            scores = {}
            for split, train in pools.items():
                rng = Random(f"{project}/{cutoff}/{split}/{seed}")
                sample = rng.sample(train, size) if size < len(train) else train
                if has_both_classes(sample):
                    score = fit(sample, combined) if sample is not train else None
                    scores[split] = list(score_at_budgets(group, score)) if score else full[split]
            for index, fraction in enumerate(BUDGETS):
                matched = [scores[split][index]["recall"] if split in scores else None for split in SPLITS]
                unpaired = [full[split][index]["recall"] for split in SPLITS]
                paired.append(dict(key, seed=seed, fraction=fraction, matchedTrainRows=size,
                                   withinTrainRows=len(pools[SPLITS[0]]),
                                   crossTrainRows=len(pools[SPLITS[1]]),
                                   withinRecall=matched[0], crossRecall=matched[1],
                                   matchedDelta=matched[1] - matched[0] if None not in matched else None,
                                   fullDelta=unpaired[1] - unpaired[0]))
    return baseline, paired


def summarize(paired):
    groups = defaultdict(list)
    for row in paired:
        groups[row["project"], row["fraction"], row["date"]].append(row)
    per_project = defaultdict(list)
    for (project, fraction, _), records in groups.items():
        valid = [row for row in records if row["matchedDelta"] is not None]
        if valid:
            per_project[project, fraction].append({
                "matched": mean(row["matchedDelta"] for row in valid),
                "full": valid[0]["fullDelta"],
                "size": valid[0]["matchedTrainRows"],
                "replicates": len(valid),
            })
    return [
        {"project": project, "fraction": fraction, "snapshots": len(records),
         "validReplicates": sum(row["replicates"] for row in records),
         "meanMatchedDelta": mean(row["matched"] for row in records),
         "meanFullDelta": mean(row["full"] for row in records),
         "meanMatchedTrainRows": mean(row["size"] for row in records)}
        for (project, fraction), records in sorted(per_project.items())
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", type=Path, default=Path("results/panel.json"))
    parser.add_argument("--output", type=Path, default=Path("results/python"))
    parser.add_argument("--seeds", type=int, default=10, help="number of reproducible subsamples per test snapshot")
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
    payload = args.panel.read_bytes()
    rows = json.loads(payload)
    baseline, paired = evaluate(rows, args.seeds)
    if not baseline:
        parser.error("no held-out groups with both training classes")
    summary = summarize(paired)
    args.output.mkdir(parents=True, exist_ok=True)
    outputs = {
        "baseline": baseline,
        "matched-transfer": {
            "panel_sha256": sha256(payload).hexdigest(), "seeds": args.seeds,
            "summary": summary, "pairs": paired,
        },
    }
    for name, value in outputs.items():
        (args.output / f"{name}.json").write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"baselineRows": len(baseline), "matchedRows": len(paired),
                      "at10Percent": [row for row in summary if row["fraction"] == 0.1]}, indent=2))


if __name__ == "__main__":
    main()
