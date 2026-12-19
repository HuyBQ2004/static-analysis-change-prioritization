# Static analysis warnings and file prioritization

Replication materials for *When Do Static Analysis Warnings Help File Prioritization? An Outcome- and Effort-Aware Empirical Study*.

[Release v4.0.0](https://github.com/HuyBQ2004/static-analysis-change-prioritization/releases/tag/v4.0.0) · [Download the study archive](https://github.com/HuyBQ2004/static-analysis-change-prioritization/releases/download/v4.0.0/pmd-file-prioritization-v4.0.0.zip) · [SHA-256](https://github.com/HuyBQ2004/static-analysis-change-prioritization/releases/download/v4.0.0/SHA256SUMS.txt)

The study asks whether PMD warnings help maintainers decide which Java files to inspect under a limited budget. It covers **17 repositories, 201 project-quarters and 49,323 file snapshots** from 2023 through 2025. Each snapshot has a 90-day follow-up. Training excludes the target project and uses only outcomes whose follow-up ended before the prediction date.

The complete [study-v4](study-v4/) directory is also available in this repository. From a Git checkout, run `cd study-v4` and then `python verify.py`.

**Contributor** [@HuyBQ2004](https://github.com/HuyBQ2004)

## Earlier study

The scripts on the original main branch support *The Baseline-Dependent Value of Static Analysis Warnings for File Change Prioritization*. See the [original guide](https://github.com/HuyBQ2004/static-analysis-change-prioritization/blob/cd2d99556cab4dd4fe3c41d9022925ccd5519c85/README.md) for its frozen release and instructions. For the 17-project study, use the named asset linked above.

## Main comparison

The table reports project-macro recall with logistic regression and a budget of 10% of source bytes. Both models rank files by predicted probability per byte. M2 uses change history and file size. M3 adds warning count, severity and density. All rows use the same 102 project-quarters from 16 projects.

| Outcome | M2 | M3 | Difference in percentage points |
| --- | ---: | ---: | ---: |
| A · Any file touch | 17.38% | 18.32% | +0.94 |
| B · Token change or file disappearance | 16.08% | 16.81% | +0.73 |
| C · Edit at or near a warning | 16.62% | 16.51% | −0.11 |
| D · C with a lower file-level count for the corresponding rule | 18.62% | 15.30% | −3.32 |

All four approximate bootstrap intervals include zero after a post hoc Bonferroni adjustment. Outcome D has 737 positives in this comparison. A decrease in a rule count cannot establish which warning disappeared, why it disappeared or whether a defect was fixed. The package uses automated checks only.

## Verify the results

Download the named ZIP and SHA256SUMS.txt from **Assets**. GitHub's automatic source archives contain a snapshot of the repository and may omit the study data. Run these PowerShell commands in the download directory with Python 3.13 available as `python`.

```powershell
$zip = 'pmd-file-prioritization-v4.0.0.zip'
$expected = ((Get-Content .\SHA256SUMS.txt -TotalCount 1) -split '\s+')[0]
if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $expected) { throw 'Archive checksum mismatch' }
Expand-Archive -LiteralPath $zip -DestinationPath .\pmd-v4
Set-Location .\pmd-v4
python verify.py
```

Already extracted the archive? Run `python verify.py` from the directory containing this script. It uses the Python standard library to check file hashes, count panel observations and recompute the four contrasts from quarter-level scores. Expect one PASS line per outcome. This check requires no network access, Java installation or model training.

## Reproduce the analysis tables

Use a fresh extraction. The following commands create an isolated environment on Windows.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe replay.py
```

The replay runs in a temporary directory. It uses archived scores and prediction arrays, refits logistic models for the project omission and training-source analyses, and compares 13 regenerated CSVs with the archived tables. It checks numeric values with relative tolerance 1e-8 and absolute tolerance 1e-9. The remaining table, `markers.csv`, requires upstream Git objects. Small numerical differences can arise across platforms.

## Where to find the evidence

| Path inside the study ZIP | Contents |
| --- | --- |
| `phase3/heads.json`, `results/phase3/` | Pinned revisions, screening decisions and baseline PMD reports |
| `results/quarterly/` | Quarterly scans, file panels, coverage and scan failures |
| `results/learners/scores.csv` | Per-quarter scores for logistic regression, random forest and histogram gradient boosting |
| `phase4/` | Budget comparisons, model fitting and aggregation scripts |
| `revision2/` | Alternative reduction definitions and crossed training and evaluation outcomes |
| `frozen-fits/` | Prediction arrays and row indices for 167 eligible quarters, including 65 with no D events |
| `revision4/tables/aggregation.csv` | Six simple baselines and model rankings under three weighting schemes |
| `revision4/tables/multiplicity.csv` | Paired project bootstrap contrasts and adjusted intervals |
| `revision4/tables/refit.csv`, `source-folds.csv` | Project omission and training-source diagnostics |
| `revision4/tables/calibration.csv`, `sensitivity.csv`, `rank-moves.csv` | Probability calibration, model settings and file rank changes |

In `aggregation.csv`, filter on `scope=common`, `metric=EA`, `learner=LR` and methods `M2` and `M3` to obtain the table above. The macro column averages quarters within projects and then projects equally. The within column weights quarters by positive counts before averaging projects equally. Micro pools positive events. All three columns are percentages. The underlying score files use fractions. FC denotes file-count budgets and EA denotes byte budgets.

## Refit models and rebuild inputs

Use a separate working copy for these optional steps because scripts write results in place. Run each command from the extracted root with the environment above activated. The frozen arrays reside outside the model cache. A fresh run of `fit_d.py` trains four workers and writes new arrays to `data/v4fits/`. Repeated runs reuse that cache.

```powershell
python revision4/base.py
python revision4/fit_d.py
python revision4/diagnose.py
python revision4/refit.py
python revision4/source.py
```

To regenerate the earlier score files from the archived panels, run the following scripts in order before the commands above.

```powershell
python phase3/evaluate.py
python phase3/contrasts.py
python phase4/budgets.py
python phase4/paired.py
python phase4/learners.py
python phase4/aggregate.py
python phase4/sparse.py
python revision2/checks.py
python revision2/cross.py
```

For the suppression and deletion markers, install Git and run `python phase3/fetch.py` with network access, then `python revision4/markers.py`. The fetch step downloads bare repositories and can require substantial disk space. Upstream histories and executable dependencies are external to this archive.

For a full rescan, start in a separate copy with a fresh results directory. The Windows extraction scripts expect PMD 7.21.0 under `data/modern/pmd-bin-7.21.0` and a Java 21 runtime under `data/modern/jdk-21.0.13.1+2-jre`. See `phase3/screen.py` to adjust these paths. Run fetch, screen, finalize, quarterly and panel in that order from `phase3/`, followed by `revision2/endpoints.py`. Copy the regenerated `revision2/endpoint-check.csv` to `revision4/endpoint-check.csv` before computing markers. The original screening protocol in `phase3/protocol.md` is in Vietnamese. Temporary machine paths in PMD error records were replaced with `<TEMP>`.

## Interpretation and attribution

The alternative D1 definition requires a single baseline occurrence of the relevant rule, an edit overlapping its location without the two-line buffer, and disappearance of that rule from the file. D1, learner settings, training-source diagnostics and multiplicity checks are exploratory. No independent human labels were collected.

When referencing this artifact, include the study title, version `v4.0.0` and the [versioned release URL](https://github.com/HuyBQ2004/static-analysis-change-prioritization/releases/tag/v4.0.0). Upstream projects retain their respective licenses.
