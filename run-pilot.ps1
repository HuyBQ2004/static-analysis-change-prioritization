param(
    [string]$Dataset = 'data/td_V2.db'
)

$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force results | Out-Null
$audit = node audit.mjs $Dataset
if ($LASTEXITCODE -ne 0) { throw 'Dataset audit failed.' }
$audit | Set-Content -Encoding utf8 results/schema.json
(Get-FileHash -Algorithm SHA256 -LiteralPath $Dataset).Hash |
    Set-Content -Encoding ascii results/dataset.sha256

node panel.mjs $Dataset
if ($LASTEXITCODE -ne 0) { throw 'Panel extraction failed.' }

node baseline.mjs
if ($LASTEXITCODE -ne 0) { throw 'Baseline evaluation failed.' }

node transfer.mjs
if ($LASTEXITCODE -ne 0) { throw 'Transfer diagnosis failed.' }
