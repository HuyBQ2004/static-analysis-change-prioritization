"""Compare Sonar feature subsets under the fixed 10% review budget."""

import argparse
from collections import defaultdict
from datetime import date
from hashlib import sha256
from functools import partial
import json
from pathlib import Path
from statistics import mean

from experiment import HORIZON, SPLITS, combined, fit, has_both_classes, score_at_budgets

MODELS = {
    "history": (0,), "historyCount": (0, 1), "historySeverity": (0, 2),
    "historyAge": (0, 3), "sonarOnly": (1, 2, 3), "all": (0, 1, 2, 3),
}


def recall(test, score):
    return next(row["recall"] for row in score_at_budgets(test, score) if row["fraction"] == 0.1)


def select_features(row, indices):
    values = combined(row)
    return tuple(values[index] for index in indices)


def evaluate(rows, held_out=None, sources=None):
    groups = defaultdict(list)
    for row in rows:
        groups[row["project"], date.fromisoformat(row["date"])].append(row)
    records = []
    fitted = {}
    for (project, cutoff), test in sorted(groups.items()):
        if held_out is not None and project not in held_out:
            continue
        if not any(row["futureChanges"] > 0 for row in test):
            continue
        pools = ([], [])
        for (source, when), training in groups.items():
            if when < cutoff - HORIZON and (sources is None or source in sources):
                pools[int(source != project)].extend(training)
        splits = tuple(zip(SPLITS, pools))
        if held_out is not None:
            splits = splits[1:]
        if not all(has_both_classes(train) for _, train in splits):
            continue
        count_recall = recall(test, lambda row: row["debtCount"])
        for split, train in splits:
            training_projects = tuple(sorted({row["project"] for row in train}))
            last_training_date = max(row["date"] for row in train)
            cache_key = (training_projects, last_training_date)
            if cache_key not in fitted:
                fitted[cache_key] = {name: fit(train, partial(select_features, indices=indices))
                                     for name, indices in MODELS.items()}
            scores = {"debtCount": count_recall}
            if held_out is not None:
                scores["recentChanges"] = recall(test, lambda row: row["pastChanges"])
                scores["severity"] = recall(test, lambda row: row["severity"])
            for name, score in fitted[cache_key].items():
                scores[name] = recall(test, score)
            records.append({"project": project, "date": cutoff.isoformat(), "split": split,
                            "trainRows": len(train),
                            "trainingProjects": training_projects,
                            "lastTrainingDate": last_training_date,
                            "recall": scores})
    return records


def summarize(records):
    groups = defaultdict(list)
    for row in records:
        groups[row["project"], row["split"]].append(row["recall"])
    return [
        {"project": project, "split": split, "snapshots": len(scores),
         "meanRecall": {name: mean(row[name] for row in scores) for name in scores[0]},
         "meanDeltaFromCount": {name: mean(row[name] - row["debtCount"] for row in scores)
                                for name in MODELS}}
        for (project, split), scores in sorted(groups.items())
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", type=Path, default=Path("results/panel.json"))
    parser.add_argument("--output", type=Path, default=Path("results/python/feature-ablation.json"))
    parser.add_argument("--held-out", action="append", help="evaluate this project; repeat for multiple test projects")
    parser.add_argument("--train-project", action="append", help="allow this training project; repeat to add sources")
    args = parser.parse_args()
    payload = args.panel.read_bytes()
    rows = json.loads(payload)
    projects = {row["project"] for row in rows}
    held_out = set(args.held_out) if args.held_out else None
    if held_out is not None and held_out - projects:
        parser.error("--held-out project is absent from the panel")
    sources = set(args.train_project) if args.train_project else None
    if sources is not None and (held_out is None or held_out & sources or sources - projects):
        parser.error("--train-project requires a held-out project and valid, distinct training projects")
    if held_out is not None and len(held_out) > 1 and sources is None:
        parser.error("multiple held-out projects require an explicit --train-project list")
    records = evaluate(rows, held_out, sources)
    if not records:
        parser.error("no eligible test snapshots with positive outcomes and both training classes")
    summary = summarize(records)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({
        "panel_sha256": sha256(payload).hexdigest(), "budget": 0.1,
        "held_out": args.held_out[0] if args.held_out and len(args.held_out) == 1 else args.held_out,
        "training_project_allowlist": sorted(sources) if sources is not None else None,
        "summary": summary, "records": records,
    }, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
