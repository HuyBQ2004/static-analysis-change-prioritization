param([string]$Python = 'python')

$ErrorActionPreference = 'Stop'
$source = @('org.apache:dbutils', 'org.apache:commons-fileupload', 'org.apache:commons-exec')
$targets = [ordered]@{
    'org.apache:archiva' = 'archiva'
    'org.apache:batik' = 'batik'
    'org.apache:httpcore' = 'httpcomponents-core'
    'org.apache:zookeeper' = 'zookeeper'
}
$directory = 'results/external-cohort'
New-Item -ItemType Directory -Force data/repos | Out-Null
foreach ($repo in $targets.Values) {
    $path = "data/repos/$repo"
    if (-not (Test-Path -LiteralPath $path)) {
        git clone --quiet --bare "https://github.com/apache/$repo.git" $path
        if ($LASTEXITCODE -ne 0) { throw "Git clone failed for $repo" }
    }
    $refs = git --git-dir=$path rev-list --count --all
    if ($LASTEXITCODE -ne 0 -or [int]$refs -eq 0) {
        throw "Git history is inaccessible or clone is incomplete for $repo"
    }
}

$projects = $source + @($targets.Keys)
node panel.mjs data/td_V2.db $directory $projects.Count @projects
if ($LASTEXITCODE -ne 0) { throw 'External panel extraction failed.' }

$coverage = Get-Content "$directory/coverage.json" -Raw | ConvertFrom-Json
$selected = @($coverage | Where-Object selected | ForEach-Object project)
foreach ($project in $source) {
    if ($project -notin $selected) { throw "Pilot training project missing: $project" }
}
$testArgs = @()
foreach ($project in $targets.Keys) {
    if ($project -in $selected) { $testArgs += @('--held-out', $project) }
    else { Write-Host "Excluded by data coverage: $project" }
}
if (-not $testArgs.Count) { throw 'No eligible external project.' }

$trainArgs = @()
foreach ($project in $source) { $trainArgs += @('--train-project', $project) }
& $Python -B feature_ablation.py --panel "$directory/panel.json" --output "$directory/evaluation.json" @testArgs @trainArgs
if ($LASTEXITCODE -ne 0) { throw 'External Python evaluation failed.' }
