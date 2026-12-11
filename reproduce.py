"""Regenerate the original cohorts and revised analyses from the release inputs."""
from pathlib import Path
from subprocess import run
import argparse
import os
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pmd", required=True, type=Path, help="Path to PMD 7.21.0 pmd.bat")
    args = parser.parse_args()
    pmd = str(args.pmd.resolve(strict=True))
    root = Path(__file__).resolve().parent
    os.chdir(root)
    analysis = Path("submission/revision/analysis")
    retained = "submission/revision/supplementary/retained"
    sources = ["org.apache:" + name for name in ("dbutils", "commons-fileupload", "commons-exec")]
    targets = ["org.apache:" + name for name in ("codec", "archiva", "httpcore", "zookeeper")]
    source_args = [arg for project in sources for arg in ("--train-project", project)]
    target_args = [arg for project in targets for arg in ("--held-out", project)]
    ps = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"]
    py = [sys.executable, "-B"]

    def step(*args, env=None):
        print("Running", *args, flush=True)
        run(args, check=True, env=env)

    step(*ps, "run-pilot.ps1")
    step("node", "panel.mjs", "data/td_V2.db", "results/holdout", "4")
    step(*py, "feature_ablation.py", "--panel", "results/holdout/panel.json",
         "--held-out", targets[0], "--output", "results/holdout/codec.json")
    step(*ps, "run-external.ps1", "-Python", sys.executable)
    step(*py, "paired_recall.py")
    step(*py, "experiment.py")
    step(*py, "feature_ablation.py")
    step(*py, "stratified_transfer.py")
    step(*py, "stratified_transfer.py", "--block-days", "365", "--output", "results/python/stratified-transfer-365.json")
    step(*py, "stratified_transfer.py", "--separate", "--output", "results/python/transfer-components.json")
    step("node", analysis / "panel-sensitivity.mjs", "data/td_V2.db", retained, "7",
         *sources, *targets, env=dict(os.environ, TD_UNRESOLVED_CLOSE="retain"))
    step(*py, "feature_ablation.py", "--panel", retained + "/panel.json", *target_args, *source_args,
         "--output", retained + "/scores.json")
    step(*py, "modern_replication.py", "--pmd", pmd)
    step(*py, analysis / "budgets.py")
    step(*py, analysis / "audit.py")
    step(*ps, analysis / "rebuild-review.ps1", "-Reextract", "-Python", sys.executable, "-Pmd", pmd)
    step(*py, analysis / "figures.py")


if __name__ == "__main__":
    main()
