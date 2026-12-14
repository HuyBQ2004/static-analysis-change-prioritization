# Replication package

**The Baseline-Dependent Value of Static Analysis Warnings for File Change Prioritization: A Cross-Project Empirical Study**

The [replication release](https://github.com/HuyBQ2004/static-analysis-change-prioritization/releases/tag/untagged-22901c7eac09f000380d) freezes the analysis code, processed data, results and Git histories. The original historical SQLite database is available from its authors. Run the commands below from the repository root in Windows PowerShell.

## Verify the published results

Install Git and Python 3.14. For a fresh checkout, run these commands from a directory where the destination folder does not yet exist. If you already have the repository, open PowerShell in the folder containing `reproduce.py` and start with the pip command.

```powershell
git clone --branch untagged-22901c7eac09f000380d --depth 1 https://github.com/HuyBQ2004/static-analysis-change-prioritization.git
cd static-analysis-change-prioritization
python -m pip install -r submission/revision/requirements-review.txt
python submission/revision/analysis/verify_review.py
git diff --exit-code -- submission/revision/research_audit/review-verification.json
```

The expected counts are 112 original and 228 additional historical snapshots, 61 quarterly PMD scans, 38 PMD model dates and 3,334 reproduced original PMD file observations. In a Git checkout, the final command prints nothing and exits with code 0 when the recorded hashes match. If you downloaded the source ZIP, skip the Git commands and compare the regenerated manifest with the original copy in the ZIP.

Use [this guide on main](https://github.com/HuyBQ2004/static-analysis-change-prioritization/blob/main/README.md) throughout. The release snapshot contains an earlier guide with obsolete download links.

## Obtain the raw inputs

The release asset contains the bare Git repositories for the original cohorts and PMD projects, and the six Git bundles for the additional historical projects. Extract it in a fresh checkout. Download the unchanged SQLite file from [Technical Debt Dataset release 2.0.1](https://github.com/clowee/The-Technical-Debt-Dataset/releases/tag/2.0.1). Allow several GB of free space.

```powershell
curl.exe -fL --retry 3 -o Frozen_Git_Inputs.zip https://github.com/HuyBQ2004/static-analysis-change-prioritization/releases/download/untagged-22901c7eac09f000380d/Frozen_Git_Inputs.zip
if ($LASTEXITCODE -ne 0 -or (Get-FileHash Frozen_Git_Inputs.zip).Hash -ne '017AB839FB8D56F8CA8A1B50DAF83091ED25707AFE48410CB908748A8DFE6815') { throw 'Git archive download or checksum failed' }
python -m zipfile -e Frozen_Git_Inputs.zip .
curl.exe -fL --retry 3 -o data/td_V2.db https://github.com/clowee/The-Technical-Debt-Dataset/releases/download/2.0.1/td_V2.db
if ($LASTEXITCODE -ne 0 -or (Get-FileHash data/td_V2.db).Hash -ne (Get-Content results/dataset.sha256 -First 1)) { throw 'SQLite download or checksum failed' }
```

## Refit models or re-extract observations

Use Python 3.14 with the pinned NumPy version, Git and PowerShell. To refit the revised analyses from published panels and frozen Git/SQLite inputs:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File submission/revision/analysis/rebuild-review.ps1 -Python (Get-Command python).Source
git diff --exit-code -- submission/revision/research_audit/review-verification.json
```

To regenerate historical panels, original model scores, bootstrap comparisons, retained-closure sensitivity, both PMD series, revised models and result figures, install Node.js with node:sqlite (study version 26.13.0), Java 21 and [PMD 7.21.0](https://github.com/pmd/pmd/releases/tag/pmd_releases%2F7.21.0). Set JAVA_HOME to the Java installation and add its bin directory to PATH. Git 2.56 was used for the study. In a separate fresh checkout, complete the input setup above, then run:

```powershell
python -m pip install -r submission/revision/requirements-review.txt matplotlib==3.11.2
python reproduce.py --pmd C:/tools/pmd-bin-7.21.0/bin/pmd.bat
git diff -- submission/revision/research_audit/review-verification.json
```

Replace the PMD path with the installed executable. The rebuild writes into the checkout. The manuscript's patch annotations are human-coded inputs in review-patch-annotations.csv. The script regenerates the sampled cases. Numerical audit checks and the file hashes provide distinct comparisons when software or output serialization differs.

## Locate the results

| Analysis | Entry point | Evidence |
| --- | --- | --- |
| Original historical cohorts and paired recall | panel.mjs, feature_ablation.py, paired_recall.py | results/holdout and results/external-cohort |
| Auxiliary transfer experiments | experiment.py, stratified_transfer.py | results/python |
| Cutoff-tree models and six additional holdouts | review.py, review_holdouts.py | review-rich-*.csv and review-extension-*.csv |
| Historical patch examples | review_patch_sample.py | review-patch-sample.csv and review-patch-annotations.csv |
| PMD comparisons and outcome sensitivity | modern_replication.py, review_pmd.py | results/modern, supplementary/pmd-quarterly and review-pmd-*.csv |
| Formatted tables and figures | review_tables.py, figures.py | submission/revision/tables and submission/revision/figures |

The review scripts live in submission/revision/analysis. The historical timestamp query is in submission/revision/research_audit/analysis-dates.sql. The six additional historical holdouts and quarterly PMD analyses are post hoc. The original database and the upstream projects retain their respective licenses.
