param([Parameter(Mandatory=$true)][string]$GrantPath)
$observerWatch = [System.Diagnostics.Stopwatch]::StartNew()
$observerStartUnix = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0
$ErrorActionPreference = 'Stop'
$taskRoot = $PSScriptRoot
$planPath = Join-Path $taskRoot 'POLICY-UNIT-COMMANDS-04.json'
$requestPath = Join-Path $taskRoot 'POLICY-UNIT-WINDOW-REQUEST-04.json'
$plan = Get-Content -LiteralPath $planPath -Raw -Encoding UTF8 | ConvertFrom-Json
$request = Get-Content -LiteralPath $requestPath -Raw -Encoding UTF8 | ConvertFrom-Json
$grant = Get-Content -LiteralPath $GrantPath -Raw -Encoding UTF8 | ConvertFrom-Json
if ($grant.state -ne 'GRANTED' -or $grant.owner_thread -ne $plan.owner_thread -or $grant.coordinator_thread -ne '01a1d26f-bfb4-7330-a17d-5cbcddcda329') { throw 'Fresh grant identity mismatch' }
if ($grant.ticket_id -notmatch '^[A-Za-z0-9_-]{1,100}$') { throw 'Unsafe ticket id' }
if ((Get-FileHash -LiteralPath $planPath -Algorithm SHA256).Hash.ToLower() -ne $grant.plan_sha256) { throw 'Plan hash mismatch' }
if ((Get-FileHash -LiteralPath $request.driver -Algorithm SHA256).Hash.ToLower() -ne $request.driver_sha256) { throw 'Driver hash mismatch' }
if ((Get-FileHash -LiteralPath $request.python_exe -Algorithm SHA256).Hash.ToLower() -ne $request.python_exe_sha256) { throw 'Python hash mismatch' }
$epoch = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0
if ($epoch -lt $grant.not_before_unix -or $epoch -ge $grant.expires_unix) { throw 'Outside grant window' }
$effectiveDeadlineUnix = [Math]::Min([double]$grant.expires_unix, $observerStartUnix + [double]$plan.budget_seconds)
$effectiveBudgetSeconds = [Math]::Min([double]$plan.budget_seconds, [double]$grant.expires_unix - $observerStartUnix)
$observerDeadline = $effectiveDeadlineUnix - 5
function Test-EffectiveDeadline {
    $wall = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0
    return ($wall -lt $effectiveDeadlineUnix -and $observerWatch.Elapsed.TotalSeconds -lt $effectiveBudgetSeconds)
}
function Get-OwnDirectoryBytes([string]$path) {
    if (-not (Test-Path -LiteralPath $path)) { return [long]0 }
    $measure = Get-ChildItem -LiteralPath $path -File -Force -Recurse -ErrorAction Stop | Measure-Object -Property Length -Sum
    return [long]$measure.Sum
}
$stdout = Join-Path $taskRoot ('stage1-observer-' + $grant.ticket_id + '.stdout.log')
$stderr = Join-Path $taskRoot ('stage1-observer-' + $grant.ticket_id + '.stderr.log')
if ((Test-Path -LiteralPath $stdout) -or (Test-Path -LiteralPath $stderr)) { throw 'Ticket already observed' }
$quotedDriver = '"' + $request.driver + '"'
$quotedGrant = '"' + (Resolve-Path -LiteralPath $GrantPath).Path + '"'
if (-not (Test-EffectiveDeadline)) { throw 'Effective deadline reached before Python startup' }
$proc = Start-Process -FilePath $request.python_exe -ArgumentList @('-B',$quotedDriver,'--grant',$quotedGrant) -WorkingDirectory $taskRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr
$retainedHandle = $proc.Handle
$created = $proc.StartTime.ToUniversalTime().ToFileTimeUtc()
$forced = $false
while (-not $proc.WaitForExit(200)) {
    $now = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0
    if ($now -ge $observerDeadline -or $observerWatch.Elapsed.TotalSeconds -ge ($effectiveBudgetSeconds - 5)) { $forced = $true; $proc.Kill(); break }
}
if (-not $proc.WaitForExit(3000)) { throw 'Original Python exit UNKNOWN; do not release' }
$exitCode = $proc.ExitCode
$originalPid = $proc.Id
$originalExited = $proc.HasExited
$observerHandleCleanup = 'CLOSED'
try { $proc.Dispose() } catch { $observerHandleCleanup = 'UNKNOWN: ' + $_.Exception.Message }
$evidence = Join-Path (Join-Path $taskRoot 'policy-unit-evidence-04') $grant.ticket_id
if (-not (Test-Path -LiteralPath $evidence)) { New-Item -ItemType Directory -Path $evidence -Force | Out-Null }
$preparedPath = Join-Path $evidence 'PREPARED-RETURN.json'
$prepared = $null
$withinBeforeRead = Test-EffectiveDeadline
if ($withinBeforeRead -and (Test-Path -LiteralPath $preparedPath)) { $prepared = Get-Content -LiteralPath $preparedPath -Raw -Encoding UTF8 | ConvertFrom-Json }
$finalResources = [ordered]@{valid=$false; state='UNKNOWN'}
try {
    if (-not (Test-EffectiveDeadline)) { throw 'Effective deadline reached before final resource review' }
    $logSizes = [ordered]@{}
    $logFiles = @(Get-ChildItem -LiteralPath $evidence -Filter '*.log' -File -ErrorAction Stop)
    $logFiles += @(Get-Item -LiteralPath $stdout,$stderr -ErrorAction Stop)
    foreach ($file in $logFiles) { $logSizes[$file.FullName] = $file.Length }
    $cacheBytes = Get-OwnDirectoryBytes (Join-Path $taskRoot 'go-cache')
    $tmpBytes = (Get-OwnDirectoryBytes (Join-Path $taskRoot 'go-tmp')) + (Get-OwnDirectoryBytes (Join-Path $taskRoot 'tmp'))
    $logsWithin = @($logSizes.Values | Where-Object {$_ -gt $plan.resource_limits.per_log_bytes}).Count -eq 0
    $finalResources = [ordered]@{valid=($logsWithin -and $cacheBytes -le $plan.resource_limits.go_cache_growth_bytes -and $tmpBytes -le $plan.resource_limits.go_tmp_bytes); state='MEASURED_AFTER_ORIGINAL_PYTHON_EXIT'; log_bytes=$logSizes; go_cache_bytes=$cacheBytes; go_tmp_plus_tmp_bytes=$tmpBytes}
} catch { $finalResources.state = 'UNKNOWN: ' + $_.Exception.Message }
$verdict = 'STOPPED_NOT_PASS'
if (-not $forced -and $exitCode -eq 0 -and $observerHandleCleanup -eq 'CLOSED' -and $null -ne $prepared -and $prepared.status -eq 'PASS_SCOPED_CHECKS_ONLY' -and $prepared.owned_job_active_after -eq 0 -and -not $prepared.forced_termination -and $prepared.job_handle_closed -eq $true -and $prepared.within_effective_deadline -eq $true -and $prepared.final_resources.valid -eq $true -and $finalResources.valid -eq $true -and (Test-EffectiveDeadline)) { $verdict = 'PASS_SCOPED_ONLY_AWAIT_COORDINATOR_CONSUMPTION' }
if (-not (Test-EffectiveDeadline)) { $verdict = 'RETURN_AFTER_EFFECTIVE_DEADLINE_NOT_PASS' }
$receipt = [ordered]@{state=$verdict; ticket_id=$grant.ticket_id; original_python_pid=$originalPid; original_python_creation_filetime_100ns=$created; retained_handle_observed_exited=$originalExited; original_python_exit_code=$exitCode; original_python_forced=$forced; observer_handle_cleanup=$observerHandleCleanup; owned_job_active_after=if($prepared){$prepared.owned_job_active_after}else{'UNKNOWN'}; prepared_status=if($prepared){$prepared.status}else{'MISSING_OR_READ_SKIPPED_AFTER_DEADLINE'}; within_before_prepared_read=$withinBeforeRead; effective_deadline_unix=$effectiveDeadlineUnix; elapsed_seconds=$observerWatch.Elapsed.TotalSeconds; within_effective_deadline=(Test-EffectiveDeadline); final_resources=$finalResources; return_unix=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()/1000.0; native='NOT_RUN'; lease_consumption='Coordinator only; no owner self-release'}
if (-not (Test-EffectiveDeadline)) { $verdict = 'RETURN_AFTER_EFFECTIVE_DEADLINE_NOT_PASS'; $receipt.state = $verdict; $receipt.within_effective_deadline = $false }
$receipt | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath (Join-Path $evidence 'WINDOW-RETURN.json') -Encoding UTF8
if (-not (Test-EffectiveDeadline)) {
    $verdict = 'RETURN_AFTER_EFFECTIVE_DEADLINE_NOT_PASS'; $receipt.state = $verdict; $receipt.within_effective_deadline = $false
    $receipt.elapsed_seconds = $observerWatch.Elapsed.TotalSeconds
    $receipt.return_unix = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()/1000.0
    $receipt | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath (Join-Path $evidence 'WINDOW-RETURN.json') -Encoding UTF8
}
$receipt | ConvertTo-Json -Compress
if ($verdict -ne 'PASS_SCOPED_ONLY_AWAIT_COORDINATOR_CONSUMPTION') { exit 1 }
exit 0
