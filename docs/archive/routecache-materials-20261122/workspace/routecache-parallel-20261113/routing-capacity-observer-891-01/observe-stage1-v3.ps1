param([Parameter(Mandatory=$true)][string]$GrantPath)
$ErrorActionPreference = 'Stop'
$taskRoot = $PSScriptRoot
$planPath = Join-Path $taskRoot 'GO-COMMANDS-03.json'
$requestPath = Join-Path $taskRoot 'WINDOW-REQUEST-03.json'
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
$observerDeadline = [Math]::Min([double]$grant.expires_unix - 5, $epoch + [double]$plan.budget_seconds - 5)
$stdout = Join-Path $taskRoot ('stage1-observer-' + $grant.ticket_id + '.stdout.log')
$stderr = Join-Path $taskRoot ('stage1-observer-' + $grant.ticket_id + '.stderr.log')
if ((Test-Path -LiteralPath $stdout) -or (Test-Path -LiteralPath $stderr)) { throw 'Ticket already observed' }
$quotedDriver = '"' + $request.driver + '"'
$quotedGrant = '"' + (Resolve-Path -LiteralPath $GrantPath).Path + '"'
$proc = Start-Process -FilePath $request.python_exe -ArgumentList @('-B',$quotedDriver,'--grant',$quotedGrant) -WorkingDirectory $taskRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr
$retainedHandle = $proc.Handle
$created = $proc.StartTime.ToUniversalTime().ToFileTimeUtc()
$forced = $false
while (-not $proc.WaitForExit(200)) {
    $now = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0
    if ($now -ge $observerDeadline) { $forced = $true; $proc.Kill(); break }
}
if (-not $proc.WaitForExit(3000)) { throw 'Original Python exit UNKNOWN; do not release' }
$exitCode = $proc.ExitCode
$evidence = Join-Path (Join-Path $taskRoot 'stage1-evidence-03') $grant.ticket_id
if (-not (Test-Path -LiteralPath $evidence)) { New-Item -ItemType Directory -Path $evidence -Force | Out-Null }
$preparedPath = Join-Path $evidence 'PREPARED-RETURN.json'
$prepared = $null
if (Test-Path -LiteralPath $preparedPath) { $prepared = Get-Content -LiteralPath $preparedPath -Raw -Encoding UTF8 | ConvertFrom-Json }
$verdict = 'STOPPED_NOT_PASS'
if (-not $forced -and $exitCode -eq 0 -and $null -ne $prepared -and $prepared.status -eq 'PASS_SCOPED_CHECKS_ONLY' -and $prepared.owned_job_active_after -eq 0 -and -not $prepared.forced_termination) { $verdict = 'PASS_SCOPED_ONLY_AWAIT_COORDINATOR_CONSUMPTION' }
$receipt = [ordered]@{state=$verdict; ticket_id=$grant.ticket_id; original_python_pid=$proc.Id; original_python_creation_filetime_100ns=$created; retained_handle_observed_exited=$proc.HasExited; original_python_exit_code=$exitCode; original_python_forced=$forced; owned_job_active_after=if($prepared){$prepared.owned_job_active_after}else{'UNKNOWN'}; prepared_status=if($prepared){$prepared.status}else{'MISSING'}; return_unix=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()/1000.0; native='NOT_RUN'; lease_consumption='Coordinator only; no owner self-release'}
$receipt | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath (Join-Path $evidence 'WINDOW-RETURN.json') -Encoding UTF8
$proc.Dispose()
$receipt | ConvertTo-Json -Compress
if ($verdict -ne 'PASS_SCOPED_ONLY_AWAIT_COORDINATOR_CONSUMPTION') { exit 1 }
exit 0
