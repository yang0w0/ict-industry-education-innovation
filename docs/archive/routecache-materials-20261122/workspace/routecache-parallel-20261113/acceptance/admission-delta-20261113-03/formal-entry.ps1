param([string]$Python='python')
$ErrorActionPreference='Stop'
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONIOENCODING='utf-8'
& $Python -B (Join-Path $PSScriptRoot 'delta_admission.py')
if ($LASTEXITCODE -ne 0) { throw 'Frozen881 admission preparation failed; retain the new delta directory.' }
Write-Output 'NO_GO: preparation completed. No admitted live controller exists for this version; no traffic was sent.'
