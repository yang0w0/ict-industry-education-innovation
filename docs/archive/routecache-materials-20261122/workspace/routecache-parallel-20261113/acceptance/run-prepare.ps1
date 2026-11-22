param([string]$Python = 'python', [switch]$WithHistory)
$ErrorActionPreference = 'Stop'
$taskRoot = $PSScriptRoot
$taskOut = Join-Path $taskRoot ('prepare-' + (Get-Date -Format 'yyyyMMdd-HHmmss-ffff'))
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONDONTWRITEBYTECODE = '1'
$taskTestLog = Join-Path $taskRoot ('offline-tests-' + (Get-Date -Format 'yyyyMMdd-HHmmss-ffff') + '.log')
Push-Location -LiteralPath $taskRoot
try {
    & $Python -B -m unittest -v test_independent_metrics *> $taskTestLog
    if ($LASTEXITCODE -ne 0) { throw "Offline tests failed; retained at $taskTestLog" }
    $taskArgs = @('-B', (Join-Path $taskRoot 'prepare_acceptance.py'), '--out', $taskOut)
    if ($WithHistory) { $taskArgs += '--with-history' }
    & $Python @taskArgs
    if ($LASTEXITCODE -ne 0) { throw "Preparation failed; retain $taskOut and $taskTestLog" }
    Copy-Item -LiteralPath $taskTestLog -Destination (Join-Path $taskOut 'OFFLINE-TESTS.log')
    Write-Output "PREPARED_NO_GO $taskOut"
} finally {
    Pop-Location
}
