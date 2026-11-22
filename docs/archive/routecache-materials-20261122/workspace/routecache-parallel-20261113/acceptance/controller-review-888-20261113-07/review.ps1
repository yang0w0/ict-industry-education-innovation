param(
    [ValidateSet('inspect','simulate')][string]$Action='inspect',
    [string]$Scenario='pass',
    [string]$Python='python'
)
$ErrorActionPreference='Stop'
$taskBundle=Join-Path $PSScriptRoot 'review-1794571421138540600'
$taskOutput=Join-Path $PSScriptRoot ('manual-'+$Action+'-'+(Get-Date -Format 'yyyyMMdd-HHmmss-ffff')+'.json')
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONIOENCODING='utf-8'
& $Python -B (Join-Path $PSScriptRoot 'review_controller.py') $Action --bundle $taskBundle --scenario $Scenario --out $taskOutput
if ($LASTEXITCODE -ne 0) { throw 'Review check failed; retain the receipt.' }
Write-Output 'REVIEW_ONLY; no approved runtime activation or formal performance is established.'
