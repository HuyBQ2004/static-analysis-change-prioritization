"""Compare transfer after matching training rows by age and outcome."""

import argparse
from collections import defaultdict
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from random import Random
from statistics import mean

from experiment import HORIZON, combined, fit, has_both_classes, score_at_budgets


def strata(rows, cutoff, block_days):
    groups = defaultdict(list)
    for row in rows:
        age = (cutoff - date.fromisoformat(row["date"])).days
        key = (age // block_days, row["futureChanges"] > 0)
        groups[key].append(row)
    return groups


def recall_at_ten(train, test):
    if not has_both_classes(train):
        return None
    score = fit(train, combined)
    return next(row["recall"] for row in score_at_budgets(test, score) if row["fraction"] == 0.1)


def sample_by_margin(groups, counts, axis, rng):
    buckets = defaultdict(list)
    quotas = defaultdict(int)
    for key, rows in groups.items():
        buckets[key[axis]].extend(rows)
    for key, count in counts.items():
        quotas[key[axis]] += count
    return [row for key, count in quotas.items() for row in rng.sample(buckets[key], count)]


def evaluate(rows, block_days, seeds, separate=False):
    snapshots = defaultdict(list)
    for row in rows:
        snapshots[row["project"], date.fromisoformat(row["date"])].append(row)
    coverage, records = [], []
    for (project, cutoff), test in sorted(snapshots.items()):
        if not any(row["futureChanges"] > 0 for row in test):
            continue
        pools = ([], [])
        for (source, when), training in snapshots.items():
            if when < cutoff - HORIZON:
                pools[int(source != project)].extend(training)
        if not all(map(has_both_classes, pools)):
            continue
        within, cross = (strata(pool, cutoff, block_days) for pool in pools)
        counts = {key: min(len(within[key]), len(cross[key])) for key in sorted(within.keys() & cross.keys())}
        size = sum(counts.values())
        positives = sum(n for (_, positive), n in counts.items() if positive)
        key = {"project": project, "date": cutoff.isoformat(), "matchedRows": size,
               "matchedPositives": positives, "withinPool": len(pools[0]), "crossPool": len(pools[1])}
        coverage.append(dict(key, strata=[{"ageBlock": age, "positive": label, "rows": n}
                                          for (age, label), n in counts.items()]))
        if not 0 < positives < size:
            continue
        for seed in range(seeds):
            result = dict(key, seed=seed)
            for side, (pool, groups) in enumerate(zip(pools, (within, cross))):
                rng = Random(f"{project}/{cutoff}/{side}/{seed}")
                name = ("within", "cross")[side]
                # Both arms use the same N. Only the stratified arm constrains stratum counts.
                plain = rng.sample(pool, size)
                matched = [row for stratum, n in counts.items() for row in rng.sample(groups[stratum], n)]
                result[name + "SizeOnly"] = recall_at_ten(plain, test)
                result[name + "Stratified"] = recall_at_ten(matched, test)
                if separate:
                    for axis, arm in enumerate(("TimeOnly", "ClassOnly")):
                        margin_rng = Random(f"{project}/{cutoff}/{side}/{seed}/{arm}")
                        sample = sample_by_margin(groups, counts, axis, margin_rng)
                        result[name + arm] = recall_at_ten(sample, test)
            records.append(result)
    return coverage, records


def summarize(coverage, records, separate=False):
    arms = ("SizeOnly", "TimeOnly", "ClassOnly", "Stratified") if separate else ("SizeOnly", "Stratified")
    metrics = {}
    for arm in arms:
        key = arm[0].lower() + arm[1:]
        metrics[key] = lambda row, arm=arm: row["cross" + arm] - row["within" + arm]
        if separate:
            for side in ("within", "cross"):
                field = side + arm
                metrics[field] = lambda row, field=field: row[field]
    by_project = defaultdict(list)
    by_date = defaultdict(list)
    for row in records:
        if all(row[side + arm] is not None for side in ("within", "cross") for arm in arms):
            by_date[row["project"], row["date"]].append(row)
    for (project, _), rows in by_date.items():
        by_project[project].append({
            **{key: mean(score(row) for row in rows) for key, score in metrics.items()},
            "matchedRows": rows[0]["matchedRows"], "replicates": len(rows),
        })
    summary = []
    for project in sorted({row["project"] for row in coverage}):
        groups = by_project[project]
        summary.append({
            "project": project, "eligibleSnapshots": sum(row["project"] == project for row in coverage),
            "comparedSnapshots": len(groups),
            "validReplicates": sum(row["replicates"] for row in groups),
            **{field: mean(row[field] for row in groups) if groups else None
               for field in (*metrics, "matchedRows")},
        })
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", type=Path, default=Path("results/panel.json"))
    parser.add_argument("--output", type=Path, default=Path("results/python/stratified-transfer.json"))
    parser.add_argument("--block-days", type=int, default=730)
    parser.add_argument("--seeds", type=int, default=5)
    parser.add_argument("--separate", action="store_true", help="also test time-only and class-only matching")
    args = parser.parse_args()
    if min(args.seeds, args.block_days) < 1:
        parser.error("--block-days and --seeds must be positive")
    payload = args.panel.read_bytes()
    coverage, records = evaluate(json.loads(payload), args.block_days, args.seeds, args.separate)
    summary = summarize(coverage, records, args.separate)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({
        "panel_sha256": sha256(payload).hexdigest(), "block_days": args.block_days, "seeds": args.seeds,
        "budget": 0.1, "separate": args.separate, "summary": summary, "coverage": coverage, "replicates": records,
    }, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
