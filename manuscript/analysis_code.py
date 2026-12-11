"""Verify saved results and export figures, tables, and their numeric provenance."""

import argparse
from collections import Counter
from datetime import date, timedelta
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "submission"
ART = ROOT / "manuscript"
METHODS = {
    "history": "Recent changes (logistic)", "historyAge": "History + warning age",
    "debtCount": "Warning count", "severity": "Maximum severity",
    "sonarOnly": "Warning-only logistic", "all": "Combined logistic",
}
NAMES = {"archiva": "Archiva", "codec": "Commons Codec", "httpcore": "HttpComponents Core",
         "zookeeper": "ZooKeeper", "jfreechart": "JFreeChart", "jsoup": "jsoup"}
SOURCES = {"org.apache:dbutils", "org.apache:commons-fileupload", "org.apache:commons-exec"}
INPUTS = ("results/holdout/codec.json", "results/external-cohort/evaluation.json")


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8-sig"))


def digest(path):
    with (ROOT / path).open("rb") as source:
        return sha256_file(source)


def sha256_file(source):
    digestor = sha256()
    for chunk in iter(lambda: source.read(1024 * 1024), b""):
        digestor.update(chunk)
    return digestor.hexdigest()


def label(project):
    return NAMES.get(project.split(":")[-1], project)


def verify():
    pilot = load("results/panel.json")
    assert len(pilot) == 2828 and {r["project"] for r in pilot} == SOURCES
    cohort = []
    for path, panel_path in zip(INPUTS, ("results/holdout/panel.json", "results/external-cohort/panel.json")):
        result = load(path)
        assert result["panel_sha256"] == digest(panel_path)
        panel = load(panel_path)
        assert [r for r in panel if r["project"] in SOURCES] == pilot
        for r in result["records"]:
            cutoff = date.fromisoformat(r["date"]) - timedelta(days=90)
            pool = [p for p in pilot if date.fromisoformat(p["date"]) < cutoff]
            assert r["project"] not in SOURCES
            assert set(r["trainingProjects"]) == {p["project"] for p in pool}
            assert len(pool) == r["trainRows"] and max(p["date"] for p in pool) == r["lastTrainingDate"]
            assert {p["futureChanges"] > 0 for p in pool} == {False, True}
        cohort.extend(result["records"])
    assert len({(r["project"], r["date"]) for r in cohort}) == len(cohort) == 112
    paired = load("results/external-cohort/paired-recall.json")
    for path, recorded_hash in paired["input_sha256"].items():
        assert digest(path) == recorded_hash
    modern = load("results/modern/evaluation.json")
    modern_panel = load("results/modern/panel.json")
    assert modern["manifest_sha256"] == digest("modern-projects.json")
    assert len(modern_panel) == 3334
    sys.path.insert(0, str(ROOT))
    from modern_replication import evaluate
    rows, summary, contrasts = evaluate(modern_panel)
    assert rows == modern["records"] and summary == modern["summary"] and contrasts == modern["comparisons"]
    extra = ROOT / "data/paper-tools"
    checks = {}
    if (extra / "reproduced-paired.json").exists():
        checks["bootstrap_full_recompute"] = paired == load(extra / "reproduced-paired.json")
        assert checks["bootstrap_full_recompute"]
    if (extra / "reextract/panel.json").exists():
        extracted = load(extra / "reextract/panel.json")
        by_key = lambda rows: {(r["project"], r["date"], r["path"]): r for r in rows}
        for path in ("results/holdout/panel.json", "results/external-cohort/panel.json"):
            reference = load(path)
            ids = {r["project"] for r in reference}
            assert by_key(reference) == by_key(r for r in extracted if r["project"] in ids)
        checks["sqlite_git_reextraction"] = True
    reproduction = extra / "reproduced-holdouts.json"
    if reproduction.exists():
        expected = {(r["project"], r["date"]): r for r in cohort}
        rerun = load(reproduction)["records"]
        assert len(rerun) == len(expected)
        for row in rerun:
            saved = expected[(row["project"], row["date"])]
            assert all(row[key] == saved[key] for key in ("trainingProjects", "trainRows", "lastTrainingDate"))
            assert all(isclose(score, saved["recall"][method], abs_tol=1e-12)
                       for method, score in row["recall"].items())
        checks["historical_models_full_recompute"] = True
    actual = digest("data/td_V2.db")
    assert actual.upper() == (ROOT / "results/dataset.sha256").read_text().strip()
    for contrast in paired["block_results"]["3"]:
        for project in contrast["projects"]:
            differences = [r["recall"][contrast["model"]] - r["recall"][contrast["baseline"]]
                           for r in cohort if r["project"] == project["project"]]
            assert len(differences) == project["snapshots"]
            assert isclose(sum(differences) / len(differences), project["delta"], abs_tol=1e-12)
    return cohort, paired, modern, {"dataset_sha256": actual, "historical_snapshots": dict(
        Counter(r["project"] for r in cohort)), "modern_rows": len(modern_panel),
        "modern_scanned_snapshots": sum("excluded" not in r for r in modern["coverage"]), **checks}


def render(paired, modern):
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages

    plt.rcParams.update({"font.size": 9, "pdf.fonttype": 42, "axes.spines.top": False,
                         "axes.spines.right": False, "figure.facecolor": "white"})
    contrasts = [r for r in paired["block_results"]["3"]
                 if (r["model"], r["baseline"]) in {("historyAge", "history"), ("sonarOnly", "debtCount")}]
    fig, axes = plt.subplots(1, 2, sharey=True, sharex=True, figsize=(7.0, 2.75), layout="constrained")
    for axis, contrast, title in zip(axes, contrasts, ("History + age vs history", "Warning model vs count")):
        rows = contrast["projects"]
        for i, row in enumerate(rows):
            mu = 100 * row["delta"]
            lo, hi = (100 * x for x in row["interval"])
            axis.hlines(i, lo, hi, color="#315a72", lw=1.15)
            axis.plot(mu, i, marker="o", ms=4.5, color="#172938")
        axis.set_yticks(range(len(rows)), [label(r["project"]) for r in rows])
        axis.axvline(0, color="0.35", lw=0.8, ls="--")
        axis.set_title(title, loc="left", fontsize=9)
        axis.set_xlabel("Paired recall difference (pp)")
    axes[0].invert_yaxis()
    fig.savefig(ART / "figures" / "historical-contrasts.pdf")
    second, ax = plt.subplots(figsize=(5.5, 2.5), layout="constrained")
    for project, marker, style in (("jsoup", "o", "-"), ("jfreechart", "s", "--")):
        points = [r for r in modern["comparisons"] if r["project"] == project and r["method"] == "warningCount"]
        ax.plot([100 * r["fraction"] for r in points], [100 * r["delta"] for r in points],
                marker=marker, linestyle=style, color="#233848" if marker == "o" else "#52786b",
                label=f"{label(project)} (n={points[0]['snapshots']} snapshots)")
    ax.axhline(0, color="0.35", lw=0.8, ls=":")
    ax.set_xticks([5, 10, 20])
    ax.set_xlabel("Inspection budget (% of flagged files)")
    ax.set_ylabel("Warning count minus Git\nrecall (pp)")
    ax.legend(frameon=False)
    second.savefig(ART / "figures" / "pmd-budgets.pdf")
    png = ROOT / "data/paper-tools/word-figures"
    png.mkdir(parents=True, exist_ok=True)
    fig.savefig(png / "historical-contrasts.png", dpi=300)
    second.savefig(png / "pmd-budgets.png", dpi=300)
    with PdfPages(OUT / "Figures.pdf") as pages:
        pages.savefig(fig)
        pages.savefig(second)
    plt.close("all")


def workbook(cohort, paired, modern):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    book = Workbook()
    book.remove(book.active)
    blocks = (("Historical snapshots", cohort, list(cohort[0]["recall"])),)
    for name, rows, methods in blocks:
        sheet = book.create_sheet(name)
        sheet.append(["Project", "Date UTC", "Training rows", *methods, "Source JSON"])
        for row in rows:
            source = INPUTS[0] if row["project"].endswith(":codec") else INPUTS[1]
            sheet.append([label(row["project"]), row["date"], row["trainRows"],
                          *(row["recall"][method] for method in methods), source])
        for cells in sheet.iter_rows(min_row=2, min_col=4, max_col=3 + len(methods)):
            for cell in cells:
                cell.number_format = "0.00%"
    sheet = book.create_sheet("Historical publication table")
    keys = ("debtCount", "severity", "history", "historyAge", "sonarOnly", "all")
    sheet.append(["Project", "Snapshots", *(METHODS[key] for key in keys)])
    for project in sorted({row["project"] for row in cohort}):
        records = [row["recall"] for row in cohort if row["project"] == project]
        sheet.append([label(project), len(records), *(sum(r[key] for r in records) / len(records) for key in keys)])
        for col in range(3, sheet.max_column + 1):
            sheet.cell(sheet.max_row, col).number_format = "0.00%"
    sheet = book.create_sheet("Paired differences")
    sheet.append(["Block size", "Model", "Comparator", "Difference (pp)", "Lower (pp)", "Upper (pp)", "Source JSON"])
    for block, rows in paired["block_results"].items():
        for row in rows:
            sheet.append([int(block), METHODS[row["model"]], METHODS[row["baseline"]], row["macroDelta"] * 100,
                          *(v * 100 for v in row["macroInterval"]), "results/external-cohort/paired-recall.json"])
    for cells in sheet.iter_rows(min_row=2, min_col=4, max_col=6):
        for cell in cells:
            cell.number_format = "0.00"
    sheet = book.create_sheet("Modern results")
    sheet.append(["Project", "Method", "Positive snapshots", "Recall at 10%", "Source JSON"])
    for row in modern["summary"]:
        sheet.append([label(row["project"]), row["method"], row["snapshots"], row["recall"],
                      "results/modern/evaluation.json"])
        sheet.cell(sheet.max_row, 4).number_format = "0.00%"
    sheet = book.create_sheet("Table provenance")
    for row in [
        ("Manuscript content", "Source", "Transformation"),
        ("Variable definitions", "panel.mjs; experiment.py; modern_replication.py", "Code inspection"),
        ("Historical recall", "Codec and external cohort evaluation JSON", "Within-project mean of snapshot recalls"),
        ("Paired contrasts and Figure 1", "results/external-cohort/paired-recall.json", "Equal project weights; 3-snapshot blocks"),
        ("PMD baselines and Figure 2", "results/modern/evaluation.json", "Positive snapshots only for recall"),
    ]:
        sheet.append(row)
    for sheet in book:
        sheet.freeze_panes = "B2"
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for index, cells in enumerate(sheet.columns, 1):
            sheet.column_dimensions[get_column_letter(index)].width = min(64, max(14, max(
                len(str(c.value or "")) for c in cells) + 2))
    book.save(OUT / "Publication_Tables.xlsx")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps", type=Path, help="optional directory containing Matplotlib and openpyxl")
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    if args.deps:
        sys.path.insert(0, str(args.deps.resolve()))
    OUT.mkdir(exist_ok=True)
    cohort, paired, modern, verification = verify()
    (OUT / "verification.json").write_text(json.dumps(verification, indent=2) + "\n", encoding="utf-8")
    if not args.verify_only:
        (ART / "figures").mkdir(exist_ok=True)
        render(paired, modern)
        workbook(cohort, paired, modern)
    print(json.dumps(verification, indent=2))


if __name__ == "__main__":
    main()
