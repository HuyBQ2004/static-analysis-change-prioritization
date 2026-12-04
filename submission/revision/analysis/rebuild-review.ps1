param(
    [string]$Python = 'python',
    [string]$Pmd = 'data/modern/pmd-bin-7.21.0/bin/pmd.bat',
    [switch]$Reextract
)
$ErrorActionPreference = 'Stop'
Set-Location (Resolve-Path (Join-Path $PSScriptRoot '../../..'))
$revisionDir = 'submission/revision'
$historicalDir = "$revisionDir/supplementary/historical-extension"
$quarterlyDir = "$revisionDir/supplementary/pmd-quarterly"
$sourceProjects = @('org.apache:dbutils', 'org.apache:commons-fileupload', 'org.apache:commons-exec')
$additionalProjects = [ordered]@{
    'org.apache:commons-io' = 'commons-io'
    'org.apache:net' = 'commons-net'
    'org.apache:commons-cli' = 'commons-cli'
    'org.apache:commons-jexl' = 'commons-jexl'
    'org.apache:collections' = 'commons-collections'
    'org.apache:bcel' = 'commons-bcel'
}

function Confirm-Exit([string]$step) {
    if ($LASTEXITCODE -ne 0) { throw "$step failed with exit code $LASTEXITCODE" }
}

$references = Get-Content "$revisionDir/supplementary/historical-extension-refs.json" -Raw | ConvertFrom-Json
foreach ($repo in $additionalProjects.Values) {
    $repoPath = "data/repos/$repo"
    if (-not (Test-Path "$repoPath/HEAD")) {
        $bundle = "data/review-git-bundles/$repo.bundle"
        $inputRepo = if (Test-Path $bundle) { (Resolve-Path $bundle).Path }
                     else { "https://github.com/apache/$repo.git" }
        git clone --quiet --bare $inputRepo $repoPath
        Confirm-Exit "Clone $repo"
    }
    if ($Reextract) {
        $objects = @($references.$repo | ForEach-Object { $_.object })
        $checks = $objects | git -C $repoPath cat-file --batch-check
        Confirm-Exit "Verify $repo"
        if ($checks -match ' missing$') { throw "Pinned objects missing from $repo" }
    }
}

if ($Reextract) {
    $allProjects = $sourceProjects + @($additionalProjects.Keys)
    node panel.mjs data/td_V2.db $historicalDir $allProjects.Count @allProjects
    Confirm-Exit 'Historical extraction'
    $fitArgs = @()
    foreach ($p in $additionalProjects.Keys) { $fitArgs += @('--held-out', $p) }
    foreach ($p in $sourceProjects) { $fitArgs += @('--train-project', $p) }
    & $Python "$revisionDir/analysis/review_holdouts.py" --panel "$historicalDir/panel.json" --output "$historicalDir/evaluation.json" @fitArgs
    Confirm-Exit 'Historical holdout evaluation'
    & $Python modern_replication.py --manifest "$revisionDir/supplementary/pmd-quarterly-manifest.json" --pmd $Pmd --output $quarterlyDir
    Confirm-Exit 'Quarterly PMD extraction'
}
& $Python "$revisionDir/analysis/review.py"
Confirm-Exit 'History and cutoff-tree sensitivity'
& $Python "$revisionDir/analysis/review.py" --extended
Confirm-Exit 'Rich baselines on additional historical holdouts'
& $Python "$revisionDir/analysis/review_patch_sample.py"
Confirm-Exit 'Historical case sampling'
& $Python "$revisionDir/analysis/review_pmd.py"
Confirm-Exit 'Quarterly PMD logistic evaluation'
& $Python "$revisionDir/analysis/review_tables.py"
Confirm-Exit 'Table generation'
& $Python "$revisionDir/analysis/verify_review.py"
Confirm-Exit 'Post-review verification'
