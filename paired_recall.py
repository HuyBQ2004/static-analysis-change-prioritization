"""Summarize paired recall differences on explicitly held-out projects."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
from random import Random
from statistics import mean, quantiles

CONTRASTS = (
    ("historyAge", "history"),
    ("historyAge", "debtCount"),
    ("historyAge", "severity"),
    ("sonarOnly", "history"),
    ("sonarOnly", "debtCount"),
    ("sonarOnly", "severity"),
    ("all", "history"),
)


def block_mean(values, block, rng):
    size = len(values)
    count = 0
    total = 0.0
    while count < size:
        start = rng.randrange(size)
        width = min(block, size - count)
        total += sum(values[(start + offset) % size] for offset in range(width))
        count += width
    return total / size


def interval(draws):
    cutoffs = quantiles(draws, n=40, method="inclusive")
    return [cutoffs[0], cutoffs[-1]]


def summarize(projects, block, draws, seed):
    results = []
    for model, baseline in CONTRASTS:
        values = {
            project: [row["recall"][model] - row["recall"][baseline] for row in rows]
            for project, rows in projects.items()
        }
        rng = Random(seed)
        samples = {
            project: [block_mean(series, block, rng) for _ in range(draws)]
            for project, series in values.items()
        }
        rows = []
        for project, series in values.items():
            wins = sum(value > 1e-12 for value in series)
            losses = sum(value < -1e-12 for value in series)
            rows.append({
                "project": project, "snapshots": len(series),
                "delta": mean(series), "interval": interval(samples[project]),
                "wins": wins, "ties": len(series) - wins - losses, "losses": losses,
            })
        results.append({
            "model": model, "baseline": baseline, "projects": rows,
            "macroDelta": mean(row["delta"] for row in rows),
            "macroInterval": interval([mean(draw) for draw in zip(*samples.values())]),
            "leaveOneProjectOut": {
                project: mean(row["delta"] for row in rows if row["project"] != project)
                for project in values if len(rows) > 1
            },
        })
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, nargs="*", default=[
        Path("results/holdout/codec.json"), Path("results/external-cohort/evaluation.json"),
    ])
    parser.add_argument("--output", type=Path, default=Path("results/external-cohort/paired-recall.json"))
    parser.add_argument("--draws", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=20261129)
    args = parser.parse_args()
    if args.draws < 2:
        parser.error("--draws must be at least 2")
    projects = defaultdict(list)
    seen = set()
    provenance = {}
    for path in args.inputs:
        payload = path.read_bytes()
        data = json.loads(payload)
        held_out = data["held_out"]
        expected = {held_out} if isinstance(held_out, str) else set(held_out or [])
        if data["budget"] != 0.1 or not expected:
            parser.error(f"{path} must contain a held-out evaluation at 10%")
        provenance[str(path)] = sha256(payload).hexdigest()
        for row in data["records"]:
            project = row["project"]
            key = project, row["date"]
            if (project not in expected or row["split"] != "cross-project-temporal"
                    or set(row["trainingProjects"]) & expected or key in seen):
                parser.error(f"invalid or repeated held-out snapshot: {key}")
            seen.add(key)
            projects[project].append(row)
    if not projects:
        parser.error("no held-out snapshots found")
    ordered = {project: sorted(rows, key=lambda row: row["date"])
               for project, rows in sorted(projects.items())}
    results = {block: summarize(ordered, block, args.draws, args.seed) for block in (1, 3, 6)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({
        "budget": 0.1, "input_sha256": provenance, "draws": args.draws, "seed": args.seed,
        "primary_block": 3, "block_results": results,
    }, indent=2) + "\n", encoding="utf-8")
    for item in results[3]:
        print(item["model"], item["baseline"], round(item["macroDelta"] * 100, 2),
              [round(value * 100, 2) for value in item["macroInterval"]])


if __name__ == "__main__":
    main()
