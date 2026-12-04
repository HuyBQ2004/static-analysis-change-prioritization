THE BASELINE-DEPENDENT VALUE OF STATIC ANALYSIS WARNINGS FOR FILE CHANGE PRIORITIZATION

Artifact layout
- tables/review-*.csv contains unrounded paired estimates, candidate
  counts, fitted coefficients, random reference values, and patch coding.
- supplementary/historical-extension contains the six additional
  holdouts, extraction coverage, and original-specification scores.
- supplementary/pmd-quarterly contains the four-project scans and scores.
- supplementary/pmd-quarterly-manifest.json records pinned PMD inputs.
- supplementary/historical-extension-refs.json records the extra Git refs.
- research_audit retains provenance for the original analysis.

Workspace setup
Extract Revision_Package.zip at the root alongside Research_Workspace.zip
contents. The overlay uses the original results, SQLite release 2.0.1,
and Git objects from that workspace. The overlay includes frozen Git bundles for the six added
repositories. The rebuild script restores them as needed. The underlying dataset is cited in the paper.

The post-review scripts ran with Python 3.14.7, NumPy 2.5.4, Node.js
26.13.0 with node:sqlite, Git 2.56, Java 21 and PMD 7.21.0. For a
standard Python install, run:
  python -m pip install -r submission/revision/requirements-review.txt

Rebuild the post-review evidence in PowerShell from the workspace root:
  .\submission\revision\analysis\rebuild-review.ps1
This uses the bundled post-review panels and raw Git/SQLite inputs.
To repeat extraction and rescan the original Git trees, install
PMD 7.21.0 and Java 21, set JAVA_HOME, add its bin directory to PATH,
and run:
  .\submission\revision\analysis\rebuild-review.ps1 -Reextract -Pmd <path-to-pmd.bat>

The historical extension and quarterly PMD analysis are post hoc.
The cutoff-tree analysis uses exact paths on the pinned first-parent
history. It can exclude genuine observations from other branches.
Stored issue severity is not available as a cutoff-time history.
The historical patch annotations record eight illustrative cases.
