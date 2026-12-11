# Git and PMD replication protocol

## Research question

At an inspection budget of 10% of candidate files, does ranking files by their static analysis warning count recover more files that subsequently change than ranking them by their recent commit count? We also compare a baseline that ranks files by their highest-priority PMD warning. We repeat the comparison at 5% and 20% budgets to assess sensitivity. PMD findings serve as a proxy for source code issues and may include warnings outside the scope of technical debt.

## Projects and observation windows

We use a convenience sample of two public Java projects, jsoup and JFreeChart. Both are outside the Technical Debt Dataset and have production code under `src/main/java`. The manifest pins a Git revision for each project and specifies eight UTC cutoffs, January 1 and July 1 of each year from 2022 through 2025.

Follow the default branch along its first-parent history. For a merge commit, measure changes against its first parent. At each cutoff, run PMD 7.21.0 with the Java quickstart ruleset on the latest eligible commit. Record the number of files scanned, the number with warnings, and any analysis errors.

For each Java file path at the cutoff, count the commits that touch that path in the preceding 90 days and in the following 90 days. Tracking by path can miss changes when a file is renamed or moved. A cutoff is eligible only if the available Git history covers the entire follow-up window.

## Analysis

A candidate is a production file with at least one PMD warning. Rank candidates by warning count, highest PMD warning priority, or the number of commits that touched the file before the cutoff. A file is positive if its path changes at least once during follow-up. Round the inspection budget down to a whole number of files and use expected recall over ties at the selection boundary.

For each project, report mean recall over cutoffs with at least one positive file. Compare rankings at the same cutoffs and report paired recall differences and the number of wins, ties, and losses. Retain cutoffs with no positives in the detailed JSON output.

This analysis repeats the baseline comparison with a different dataset and analyzer. Replicating the logistic models and the Sonar warning-age analysis would require compatible measurements. The results are descriptive because the sample comprises two projects observed repeatedly over time.

## Provenance

The workspace contains the manifest and analysis code. Record the manifest's SHA-256 digest, the PMD version, the commit scanned at each cutoff, the number of files scanned, and the results at each budget. Raw data and runtime downloads are stored under `data/`. Generated results are written to `results/modern/`.

Record each cutoff excluded for insufficient follow-up in the coverage output, even when other cutoffs in the same project are eligible. If two cutoffs select the same commit, scan it once per run and compute the Git outcome window separately for each cutoff.

The Windows run used Temurin 21.0.13.1+2. The downloaded archives had the following SHA-256 digests.

| Archive | SHA-256 |
| --- | --- |
| PMD ZIP | `195671615a1d1b54496da14e7369a856b38dff5db8a84b7708dd19b25af455ed` |
| JRE ZIP | `e15ee1e54a5a3b38027a09cedfa87bc3348d7dd3ce50866dd3d9671d7fffc6c1` |
