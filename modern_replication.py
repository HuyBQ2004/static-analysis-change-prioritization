"""Extract a PMD/Git replication panel from pinned Java project histories."""

import argparse
from collections import defaultdict
from datetime import date, datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from experiment import HORIZON, BUDGETS, score_at_budgets
from statistics import mean

RULESET = "rulesets/java/quickstart.xml"
SOURCE = "src/main/java/"
MARKER = "\x1e"
METHODS = {
    "warningCount": lambda row: row["debtCount"],
    "severity": lambda row: row["severity"],
    "recentChanges": lambda row: row["pastChanges"],
}


def git(repo, *args):
    return subprocess.run(["git", "--git-dir", str(repo), *args], check=True,
                          stdout=subprocess.PIPE).stdout


def load_history(repo, head):
    output = git(repo, "log", "--first-parent", "--diff-merges=first-parent",
                 "--no-renames", "--no-color", "--name-only", "-z",
                 "--format=%x1e%H%x00%ct", head, "--").decode("utf-8")
    commits, events = [], defaultdict(list)
    for record in output.split(MARKER)[1:]:
        commit, when, *paths = record.split("\0")
        stamp = int(when.strip())
        commits.append((stamp, commit))
        java = {p.lstrip("\n") for p in paths if p.lstrip("\n").startswith(SOURCE) and p.endswith(".java")}
        for path in java:
            events[path].append(stamp)
    if not commits:
        raise ValueError(f"No commits in {repo}")
    return commits, events


def scan(repo, commit, pmd):
    archive = git(repo, "archive", "--format=zip", commit, SOURCE.rstrip("/"))
    with TemporaryDirectory(prefix="pmd-") as tmp:
        root = Path(tmp).resolve()
        with ZipFile(BytesIO(archive)) as bundle:
            sources = [item for item in bundle.namelist() if item.endswith(".java")]
            for name in sources:
                relative = PurePosixPath(name)
                if not name.startswith(SOURCE) or ".." in relative.parts or "\\" in name or ":" in name:
                    raise ValueError(f"Unexpected archive filename: {name}")
                destination = root.joinpath(*relative.parts)
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(bundle.read(name))
        if not sources:
            raise ValueError(f"No Java files at {commit}")
        report = root / "pmd.json"
        result = subprocess.run(
            [str(pmd), "check", "--dir", str(root / SOURCE), "--rulesets", RULESET,
             "--format", "json", "--report-file", str(report), "--no-cache", "--threads", "1"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
        )
        if result.returncode not in (0, 4) or not report.is_file():
            raise RuntimeError(f"PMD error {result.returncode} at {commit}: {result.stderr}")
        data = json.loads(report.read_bytes())
        if any(data.get(field) for field in ("processingErrors", "configurationErrors", "errors", "configErrors")):
            raise RuntimeError(f"PMD reported errors at {commit}: {data.get('processingErrors', data.get('errors'))}")
        warnings = {}
        for item in data["files"]:
            path = Path(item["filename"]).resolve().relative_to(root).as_posix()
            if path not in sources or path in warnings:
                raise ValueError(f"Unexpected or duplicate PMD output path: {path}")
            violations = item["violations"]
            if violations:
                warnings[path] = (len(violations), max(6 - int(v["priority"]) for v in violations))
        return len(sources), warnings


def timestamp(day):
    return int(datetime.combine(day, datetime.min.time(), timezone.utc).timestamp())


def extract(manifest, pmd):
    panel, coverage = [], []
    for project, spec in manifest["projects"].items():
        repo = Path(spec["repo"])
        head = spec["head"]
        commits, events = load_history(repo, head)
        scans = {}
        for iso_date in manifest["cutoffs"]:
            cutoff = date.fromisoformat(iso_date)
            end = timestamp(cutoff + HORIZON)
            if commits[0][0] < end:
                coverage.append({"project": project, "date": iso_date,
                                 "excluded": "incomplete follow-up at pinned head"})
                print(f"{project} {iso_date}: excluded for incomplete follow-up", flush=True)
                continue
            at = timestamp(cutoff)
            past = timestamp(cutoff - HORIZON)
            # The whole selected first-parent prefix must precede the cutoff.
            future_indices = [idx for idx, (stamp, _) in enumerate(commits) if stamp > at]
            index = max(future_indices, default=-1) + 1
            if index == len(commits):
                raise ValueError(f"No eligible snapshot for {project} at {cutoff}")
            commit = commits[index][1]
            if commit not in scans:
                scans[commit] = scan(repo, commit, pmd)
            scanned, warnings = scans[commit]
            for path, (count, severity) in sorted(warnings.items()):
                times = events[path]
                panel.append({
                    "project": project, "date": iso_date, "path": path,
                    "debtCount": count, "severity": severity,
                    "pastChanges": sum(past < stamp <= at for stamp in times),
                    "futureChanges": sum(at < stamp <= end for stamp in times),
                })
            coverage.append({"project": project, "date": iso_date, "commit": commit,
                             "scanned": scanned, "candidates": len(warnings)})
            print(f"{project} {iso_date}: {len(warnings)}/{scanned} candidate files", flush=True)
    return panel, coverage


def evaluate(panel):
    groups = defaultdict(list)
    for row in panel:
        groups[row["project"], row["date"]].append(row)
    records = [
        dict(project=project, date=cutoff, method=name, **metric)
        for (project, cutoff), rows in sorted(groups.items())
        for name, score in METHODS.items()
        for metric in score_at_budgets(rows, score)
    ]
    summary = []
    for project in sorted({row["project"] for row in records}):
        for name in METHODS:
            kept = [row for row in records if row["project"] == project and row["method"] == name
                    and row["fraction"] == 0.10 and row["recall"] is not None]
            summary.append({"project": project, "method": name, "snapshots": len(kept),
                            "recall": mean(row["recall"] for row in kept) if kept else None})
    grouped = defaultdict(dict)
    for row in records:
        if row["recall"] is not None:
            grouped[row["project"], row["fraction"], row["date"]][row["method"]] = row["recall"]
    differences = defaultdict(list)
    for (project, fraction, _), scores in grouped.items():
        for method in ("warningCount", "severity"):
            differences[project, fraction, method].append(scores[method] - scores["recentChanges"])
    comparisons = []
    for (project, fraction, method), values in sorted(differences.items()):
        wins = sum(value > 1e-12 for value in values)
        losses = sum(value < -1e-12 for value in values)
        comparisons.append(dict(project=project, fraction=fraction, method=method,
                                baseline="recentChanges", snapshots=len(values), delta=mean(values),
                                wins=wins, ties=len(values) - wins - losses, losses=losses))
    return records, summary, comparisons


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=Path("modern-projects.json"))
    parser.add_argument("--pmd", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("results/modern"))
    args = parser.parse_args()
    payload = args.manifest.read_bytes()
    manifest = json.loads(payload)
    pmd = args.pmd.resolve(strict=True)
    version = subprocess.run([str(pmd), "--version"], check=True, capture_output=True, text=True).stdout.strip()
    if manifest["pmd_version"] not in version:
        parser.error(f"Expected PMD {manifest['pmd_version']}, found {version}")
    panel, coverage = extract(manifest, pmd)
    records, summary, comparisons = evaluate(panel)
    args.output.mkdir(parents=True, exist_ok=True)
    results = {"manifest_sha256": sha256(payload).hexdigest(), "pmd": version, "ruleset": RULESET,
               "budgets": BUDGETS, "coverage": coverage, "summary": summary,
               "comparisons": comparisons, "records": records}
    for name, value in (("panel", panel), ("evaluation", results)):
        (args.output / f"{name}.json").write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
