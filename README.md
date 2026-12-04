# The Baseline-Dependent Value of Static Analysis Warnings for File Change Prioritization

This repository accompanies a study of flagged Java files across three historical development projects and ten historical holdouts. The historical evaluation includes 112 original and 228 additional snapshots. The PMD comparison uses a separate set of scans.

[Project-level results](submission/revision/tables/review-project-models.tex) | [Timestamp audit query](submission/revision/research_audit/analysis-dates.sql)

## Verify the published scores

From the repository root, using Python 3.14, run

```sh
python -m pip install -r submission/revision/requirements-review.txt
python submission/revision/analysis/verify_review.py
git diff --exit-code -- submission/revision/research_audit/review-verification.json
```

The verifier checks project separation, temporal label maturity, score counts, paired recall and the PMD panels. The final command compares the regenerated evidence hashes with the committed manifest. This check runs directly on the processed data in the repository.

## Rebuild inputs and models

The original panels are under `results/`. The additional historical and PMD inputs are under `submission/revision/supplementary/`. The CSV files under `submission/revision/tables/` contain unrounded scores. Raw-data re-extraction requires the [Technical Debt Dataset 2.0.1](https://github.com/clowee/The-Technical-Debt-Dataset/releases/tag/2.0.1), the corresponding Git histories and [PMD 7.21.0](https://github.com/pmd/pmd/releases/tag/pmd_releases/7.21.0). The [rebuild notes](submission/revision/README.txt) describe the separate frozen-workspace archive workflow and the required tool versions.
