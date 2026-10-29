param(
    [ValidateSet('Prepare', 'Smoke', 'Run')]
    [string]$Stage = 'Prepare',
    [string]$Repo = ''
)

$ErrorActionPreference = 'Stop'
if (-not $Repo) { $Repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path }
$Repo = (Resolve-Path $Repo).Path
$exp = Join-Path $Repo 'experiments\PREDICTION-SERVICECURVE-CALIBRATION-20261001'
$frozen = Join-Path $exp 'frozen-inputs'
$raw = Join-Path $exp 'raw'
$bin = Join-Path $exp 'bin'
$manifestPath = Join-Path $exp 'pre-run-freeze.json'
$go = if ($env:MAAS_GATEWAY_GO_BIN) { $env:MAAS_GATEWAY_GO_BIN } else { 'go' }
$schedule = @(
    @{backend='diag-a'; load='low'; repeat=1}, @{backend='diag-a'; load='low'; repeat=2},
    @{backend='diag-a'; load='near-knee'; repeat=1}, @{backend='diag-a'; load='near-knee'; repeat=2},
    @{backend='diag-a'; load='above-knee'; repeat=1}, @{backend='diag-a'; load='above-knee'; repeat=2},
    @{backend='diag-b'; load='low'; repeat=1}, @{backend='diag-b'; load='low'; repeat=2},
    @{backend='diag-b'; load='near-knee'; repeat=1}, @{backend='diag-b'; load='near-knee'; repeat=2},
    @{backend='diag-b'; load='above-knee'; repeat=1}, @{backend='diag-b'; load='above-knee'; repeat=2}
)
$backendSpec = @{
    'diag-a' = @{port=19001; base=120; tpot=8; rates=@{low=4; 'near-knee'=20; 'above-knee'=34}}
    'diag-b' = @{port=19002; base=260; tpot=14; rates=@{low=4; 'near-knee'=14; 'above-knee'=26}}
}
$processes = [System.Collections.Generic.List[System.Diagnostics.Process]]::new()

function Get-Sha256([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function Stop-Owned([System.Diagnostics.Process]$Process) {
    if ($null -ne $Process -and -not $Process.HasExited) {
        Stop-Process -Id $Process.Id -Force -ErrorAction SilentlyContinue
        $Process.WaitForExit()
    }
}
function Wait-Http([string]$Url, [int]$TimeoutSeconds = 30) {
    $until = [DateTimeOffset]::UtcNow.AddSeconds($TimeoutSeconds)
    while ([DateTimeOffset]::UtcNow -lt $until) {
        try { $null = Invoke-RestMethod -Uri $Url -TimeoutSec 2; return } catch { Start-Sleep -Milliseconds 200 }
    }
    throw "Health endpoint timed out: $Url"
}
function Read-JsonLog([string]$Path) {
    $items = [System.Collections.Generic.List[object]]::new()
    foreach ($line in (Get-Content -LiteralPath $Path -ErrorAction SilentlyContinue)) {
        $start = $line.IndexOf('{')
        if ($start -lt 0) { continue }
        try { $items.Add(($line.Substring($start) | ConvertFrom-Json)) } catch { }
    }
    return @($items)
}
function New-Args([string[]]$Values) { return ,$Values }

try {
    if ($Stage -eq 'Prepare') {
        New-Item -ItemType Directory -Force -Path $frozen, $raw, $bin | Out-Null
        $builds = @(
            @{name='gateway'; package='./cmd/gateway'; out=(Join-Path $bin 'gateway.exe')},
            @{name='mock-backend'; package='./services/mock-backend'; out=(Join-Path $bin 'mock-backend.exe')},
            @{name='loadgen'; package='./tools/loadgen'; out=(Join-Path $bin 'loadgen.exe')}
        )
        foreach ($b in $builds) {
            & $go build -o $b.out $b.package
            if ($LASTEXITCODE -ne 0) { throw "Build failed: $($b.package)" }
        }

        foreach ($id in @('diag-a','diag-b')) {
            $spec = $backendSpec[$id]
            $config = @"
server:
  listen: "127.0.0.1:18080"
auth:
  api_keys: ["sk-prediction-diagnostic-local-only"]
models:
  - name: "prediction-diagnostic"
    backend_model: "mock"
    cache_revision: "prediction-diagnostic-v1"
    max_context: 8192
    endpoints:
      - id: "$id"
        url: "http://127.0.0.1:$($spec.port)"
        weight: 1
logging:
  level: "info"
  access_log: true
routing:
  strategy: "service_curve"
  log_decisions: true
  service_curve:
    window_samples: 64
    window_ttl_ms: 60000
    min_samples: 8
    baseline_warmup_samples: 16
  prediction_guard:
    enabled: false
    mode: "shadow"
    window_samples: 128
    window_ttl_ms: 60000
    min_samples: 8
collector:
  health_interval_ms: 250
  metrics_interval_ms: 250
  metrics_label_filters: ["model_name=mock"]
prefix:
  enabled: false
cache:
  enabled: false
  l3:
    enabled: false
metrics:
  enabled: true
"@
            Set-Content -LiteralPath (Join-Path $frozen "$id.yaml") -Value $config -Encoding utf8
        }

        $loadProfiles = @(
            @{backend='diag-a'; load='low'; rps=4}, @{backend='diag-a'; load='near-knee'; rps=20}, @{backend='diag-a'; load='above-knee'; rps=34},
            @{backend='diag-b'; load='low'; rps=4}, @{backend='diag-b'; load='near-knee'; rps=14}, @{backend='diag-b'; load='above-knee'; rps=26}
        )
        foreach ($p in $loadProfiles) {
            $trace = Join-Path $frozen ("trace-{0}-{1}.jsonl" -f $p.backend,$p.load)
            & (Join-Path $bin 'loadgen.exe') -trace-out $trace -trace-count 120 -rps $p.rps -duration 30s -warmup 10s -max-tokens 64 -length-mix 'short:0.5:16,medium:0.5:64' -length-order balanced -trace-seed 20261001 -system-prompt-repeats 40 -prefix-pool 1 -out-dir $frozen -quiet
            if ($LASTEXITCODE -ne 0) { throw "Trace creation failed: $($p.backend) $($p.load)" }
        }

        $listener = Get-NetTCPConnection -State Listen -LocalPort 18080,19001,19002 -ErrorAction SilentlyContinue
        if ($listener) { throw 'Diagnostic ports 18080, 19001 or 19002 are occupied; preserve ownership and free them before retrying.' }
        $statusPath = Join-Path $frozen 'pre-run-git-status.txt'
        & git -C $Repo status --short | Set-Content -LiteralPath $statusPath -Encoding utf8
        $inputs = [ordered]@{}
        foreach ($path in (Get-ChildItem -LiteralPath $frozen -File | Where-Object Name -ne 'pre-run-git-status.txt')) {
            $inputs[$path.Name] = Get-Sha256 $path.FullName
        }
        $binaryHashes = [ordered]@{}
        foreach ($b in $builds) { $binaryHashes[$b.name] = Get-Sha256 $b.out }
        $sourceFiles = @(
            'services/mock-backend/main.go','internal/api/server.go','internal/routing/scheduler.go',
            'internal/routing/servicecurve.go','tools/loadgen/main.go','tools/loadgen/trace.go',
            'tools/prediction-diagnostic/run.ps1','tools/prediction-diagnostic/analyze.py',
            'docs/interfaces/mock-backend.md','docs/interfaces/api.md','docs/interfaces/tooling.md'
        )
        $sourceHashes = [ordered]@{}
        foreach ($relative in $sourceFiles) { $sourceHashes[$relative] = Get-Sha256 (Join-Path $Repo $relative) }
        $manifest = [ordered]@{
            experiment='prediction_servicecurve_fixed_backend_diagnostic'
            frozen_at_utc=[DateTimeOffset]::UtcNow.ToString('o')
            repository_head=(& git -C $Repo rev-parse HEAD).Trim()
            git_status_sha256=(Get-Sha256 $statusPath)
            toolchain=(& $go version)
            binaries=$binaryHashes
            source_sha256=$sourceHashes
            frozen_input_sha256=$inputs
            design=[ordered]@{
                backends=@(
                    @{id='diag-a';base_latency_ms=120;tpot_ms=8},
                    @{id='diag-b';base_latency_ms=260;tpot_ms=14}
                )
                load_rates_rps=@{'diag-a'=@{low=4;near_knee=20;above_knee=34};'diag-b'=@{low=4;near_knee=14;above_knee=26}}
                queue_threshold=16;queue_slope_ms=40;max_queue_delay_ms=1500;max_inflight=200
                batching_profile='none';mock_prefix_cache_capacity=0
                measured_requests_per_run=120;warmup_seconds=10;repetitions=2
                output_lengths_mock_work_units=@(16,64);length_mix='50% each, balanced trace order'
                response_cache='disabled';l3='disabled';prefix_affinity='disabled';prediction_guard='disabled'
                tool_concurrency=64;trace_seed=20261001
                rate_rationale='Low 4 rps remains well under the 16-inflight queue knee from nominal configured service work. Near-knee rates target about 16 nominal in-flight requests per backend using fixed prompt and mean output-work; above-knee rates target clear >16 occupancy while staying far below hard max-inflight=200. The queue law and settings are fixed before observing calibration output.'
                validity_gate=@(
                    'Exactly 120 measured CSV rows per run; warmup count reconciles to frozen 10s trace rate.',
                    'Every measured request is HTTP 200, complete, cache DISABLED, and served by the fixed backend.',
                    'All gateway request IDs reconcile one-to-one with Mock stage log request IDs and trace rows.',
                    'Mock output_work_units equals reported completion_tokens and requested max_tokens for completed responses.',
                    'Gateway route log count and Mock completion/error/cancel totals reconcile to CSV including warmup.',
                    'Stage elapsed values are checked only within their source process; client/gateway/backend clocks are not subtracted.'
                )
            }
            schedule=$schedule
        }
        $manifest | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $manifestPath -Encoding utf8
        Write-Host "Frozen 12-run diagnostic inputs: $manifestPath"
        return
    }

    if (-not (Test-Path -LiteralPath $manifestPath)) { throw "Frozen manifest missing: $manifestPath" }
    $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    if ($Stage -eq 'Smoke') {
        foreach ($entry in $manifest.binaries.PSObject.Properties) {
            $path = Join-Path $bin ("{0}.exe" -f $entry.Name)
            if ((Get-Sha256 $path) -ne $entry.Value) { throw "Frozen binary hash changed: $($entry.Name)" }
        }
        $spec = $backendSpec['diag-a']
        $mockOut = Join-Path $exp 'preflight-mock.stdout.log'; $mockErr = Join-Path $exp 'preflight-mock.stderr.log'
        $gwOut = Join-Path $exp 'preflight-gateway.stdout.jsonl'; $gwErr = Join-Path $exp 'preflight-gateway.stderr.log'
        $mock = Start-Process -FilePath (Join-Path $bin 'mock-backend.exe') -ArgumentList @('-addr','127.0.0.1:19001','-node-id','diag-a','-model-name','mock','-base-latency-ms','120','-tpot-ms','8','-tokens-min','64','-tokens-max','64','-queue-threshold','16','-queue-slope-ms','40','-max-queue-delay-ms','1500','-max-inflight','200','-tpot-batch-profile','none','-prefix-cache-capacity','0') -PassThru -WindowStyle Hidden -RedirectStandardOutput $mockOut -RedirectStandardError $mockErr
        $processes.Add($mock)
        Wait-Http 'http://127.0.0.1:19001/health'
        $gw = Start-Process -FilePath (Join-Path $bin 'gateway.exe') -ArgumentList @('-config',(Join-Path $frozen 'diag-a.yaml')) -PassThru -WindowStyle Hidden -RedirectStandardOutput $gwOut -RedirectStandardError $gwErr
        $processes.Add($gw)
        Wait-Http 'http://127.0.0.1:18080/readyz'
        $request = @{model='prediction-diagnostic';messages=@(@{role='user';content='stage smoke check'});stream=$true;max_tokens=16;stream_options=@{include_usage=$true}} | ConvertTo-Json -Depth 5 -Compress
        $response = Invoke-WebRequest -Method Post -Uri 'http://127.0.0.1:18080/v1/chat/completions' -Headers @{Authorization='Bearer sk-prediction-diagnostic-local-only'} -ContentType 'application/json' -Body $request -TimeoutSec 30
        $requestID = $response.Headers['X-Request-Id']
        if ($response.StatusCode -ne 200 -or $response.Content -notmatch 'data: \[DONE\]' -or -not $requestID) { throw 'Minimal SSE correctness check failed.' }
        Start-Sleep -Milliseconds 100
        $stageRecord = Read-JsonLog $mockErr | Where-Object { $_.event -eq 'mock_request_stages' -and $_.request_id -eq $requestID } | Select-Object -First 1
        $gwRecord = Read-JsonLog $gwOut | Where-Object { $_.msg -eq 'request' -and $_.request_id -eq $requestID } | Select-Object -First 1
        if (-not $stageRecord -or -not $gwRecord -or $stageRecord.output_work_units -ne 16 -or $stageRecord.output_unit -ne 'mock_output_work_unit' -or $stageRecord.status -ne 'completed') { throw 'Request ID, Mock stage log, output count, and Gateway access log did not reconcile.' }
        Write-Host "Minimal correctness check passed: request_id=$requestID; SSE complete; Mock work units=$($stageRecord.output_work_units); gateway/backend logs joined."
        return
    }

    foreach ($entry in $manifest.frozen_input_sha256.PSObject.Properties) {
        if ((Get-Sha256 (Join-Path $frozen $entry.Name)) -ne $entry.Value) { throw "Frozen input changed: $($entry.Name)" }
    }
    foreach ($entry in $manifest.binaries.PSObject.Properties) {
        $path = Join-Path $bin ("{0}.exe" -f $entry.Name)
        if ((Get-Sha256 $path) -ne $entry.Value) { throw "Frozen binary changed: $($entry.Name)" }
    }
    foreach ($entry in $manifest.source_sha256.PSObject.Properties) {
        if ((Get-Sha256 (Join-Path $Repo $entry.Name)) -ne $entry.Value) { throw "Source changed after freeze: $($entry.Name)" }
    }
    if ((Get-Sha256 (Join-Path $frozen 'pre-run-git-status.txt')) -ne $manifest.git_status_sha256) { throw 'Pre-run git status snapshot changed.' }
    if (Get-NetTCPConnection -State Listen -LocalPort 18080,19001,19002 -ErrorAction SilentlyContinue) { throw 'A diagnostic port is occupied.' }

    $runResults = [System.Collections.Generic.List[object]]::new()
    foreach ($job in $manifest.schedule) {
        $name = "{0}-{1}-rep{2}" -f $job.backend,$job.load,$job.repeat
        $runDir = Join-Path $raw $name
        New-Item -ItemType Directory -Force -Path $runDir | Out-Null
        $spec = $backendSpec[$job.backend]
        $mockOut = Join-Path $runDir 'mock.stdout.log'; $mockErr = Join-Path $runDir 'mock.stderr.log'
        $gwOut = Join-Path $runDir 'gateway.stdout.jsonl'; $gwErr = Join-Path $runDir 'gateway.stderr.log'
        $loadOut = Join-Path $runDir 'loadgen.stdout.log'; $loadErr = Join-Path $runDir 'loadgen.stderr.log'
        $csv = Join-Path $runDir 'requests.csv'
        $trace = Join-Path $frozen ("trace-{0}-{1}.jsonl" -f $job.backend,$job.load)
        $runProcesses = [System.Collections.Generic.List[System.Diagnostics.Process]]::new()
        try {
            $mockArgs = @('-addr',("127.0.0.1:{0}" -f $spec.port),'-node-id',$job.backend,'-model-name','mock','-base-latency-ms',[string]$spec.base,'-tpot-ms',[string]$spec.tpot,'-tokens-min','64','-tokens-max','64','-queue-threshold','16','-queue-slope-ms','40','-max-queue-delay-ms','1500','-max-inflight','200','-tpot-batch-profile','none','-prefix-cache-capacity','0')
            $mock = Start-Process -FilePath (Join-Path $bin 'mock-backend.exe') -ArgumentList $mockArgs -PassThru -WindowStyle Hidden -RedirectStandardOutput $mockOut -RedirectStandardError $mockErr
            $runProcesses.Add($mock); $processes.Add($mock)
            Wait-Http ("http://127.0.0.1:{0}/health" -f $spec.port)
            $null = Invoke-RestMethod -Method Post -Uri ("http://127.0.0.1:{0}/admin/reset" -f $spec.port) -TimeoutSec 5
            $gw = Start-Process -FilePath (Join-Path $bin 'gateway.exe') -ArgumentList @('-config',(Join-Path $frozen "$($job.backend).yaml")) -PassThru -WindowStyle Hidden -RedirectStandardOutput $gwOut -RedirectStandardError $gwErr
            $runProcesses.Add($gw); $processes.Add($gw)
            Wait-Http 'http://127.0.0.1:18080/readyz'
            $loadArgs = @('-url','http://127.0.0.1:18080','-key','sk-prediction-diagnostic-local-only','-model','prediction-diagnostic','-concurrency','64','-trace',$trace,'-trace-timeout','20m','-out-dir',$runDir,'-csv',$csv,'-label',$name,'-quiet')
            $load = Start-Process -FilePath (Join-Path $bin 'loadgen.exe') -ArgumentList $loadArgs -PassThru -WindowStyle Hidden -RedirectStandardOutput $loadOut -RedirectStandardError $loadErr
            while (-not $load.HasExited) { Start-Sleep -Milliseconds 250; $load.Refresh() }
            $load.WaitForExit()
            if ($load.ExitCode -ne 0) { throw "loadgen failed ($($load.ExitCode))" }
            Start-Sleep -Milliseconds 250
            $rows = @(Import-Csv -LiteralPath $csv)
            $measured = @($rows | Where-Object { $_.warmup -ne 'true' })
            $gateway = Read-JsonLog $gwOut | Where-Object { $_.msg -eq 'request' }
            $mockStages = Read-JsonLog $mockErr | Where-Object { $_.event -eq 'mock_request_stages' }
            $gwIds = @($gateway | ForEach-Object request_id | Where-Object { $_ })
            $mockIds = @($mockStages | ForEach-Object request_id | Where-Object { $_ })
            $csvIds = @($rows | ForEach-Object request_id | Where-Object { $_ })
            $csvMap = @{}; foreach ($row in $rows) { if ($row.request_id) { $csvMap[$row.request_id] = $row } }
            $stageMap = @{}; foreach ($mockStage in $mockStages) { if ($mockStage.request_id) { $stageMap[$mockStage.request_id] = $mockStage } }
            $badRows = @($measured | Where-Object { $_.status_code -ne '200' -or $_.error -or $_.in_flight -eq 'true' -or $_.backend_id -ne $job.backend -or $_.cache_status -ne 'DISABLED' })
            $joinErrors = 0; $outputErrors = 0; $routeErrors = 0
            foreach ($row in $rows) {
                if (-not $row.request_id -or -not $stageMap.ContainsKey($row.request_id) -or -not $csvMap.ContainsKey($row.request_id)) { $joinErrors++; continue }
                $mockStage = $stageMap[$row.request_id]
                if ($mockStage.status -ne 'completed' -or [int]$mockStage.output_work_units -ne [int]$row.completion_tokens) { $outputErrors++ }
            }
            foreach ($g in $gateway) { if ($g.backend_id -ne $job.backend -or -not $stageMap.ContainsKey($g.request_id)) { $routeErrors++ } }
            $warmCount = @($rows | Where-Object { $_.warmup -eq 'true' }).Count
            $valid = ($measured.Count -eq 120 -and $badRows.Count -eq 0 -and $rows.Count -eq 120 + $warmCount -and $gateway.Count -eq $rows.Count -and $mockStages.Count -eq $rows.Count -and $joinErrors -eq 0 -and $outputErrors -eq 0 -and $routeErrors -eq 0)
            $result = [ordered]@{run=$name;valid=$valid;rows=$rows.Count;warmup=$warmCount;measured=$measured.Count;gateway_rows=$gateway.Count;mock_stage_rows=$mockStages.Count;invalid_measured=$badRows.Count;id_join_errors=$joinErrors;output_reconcile_errors=$outputErrors;route_errors=$routeErrors;backend=$job.backend;load=$job.load;repeat=$job.repeat;target_rps=$spec.rates[$job.load];csv='requests.csv';gateway_log='gateway.stdout.jsonl';mock_log='mock.stderr.log'}
            $result | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $runDir 'run-validity.json') -Encoding utf8
            $runResults.Add($result)
            Write-Host ("[{0}] {1} measured={2} warmup={3} joined={4}" -f $name,$(if($valid){'VALID'}else{'INVALID'}),$measured.Count,$warmCount,$(if($joinErrors -eq 0){'yes'}else{'no'}))
        }
        catch {
            $failure = [ordered]@{run=$name;valid=$false;error=$_.Exception.Message;backend=$job.backend;load=$job.load;repeat=$job.repeat}
            $failure | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $runDir 'run-validity.json') -Encoding utf8
            $runResults.Add($failure)
            Write-Host "[$name] INVALID: $($_.Exception.Message)"
        }
        finally {
            for ($i=$runProcesses.Count-1; $i -ge 0; $i--) { Stop-Owned $runProcesses[$i] }
        }
    }
    $runResults | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath (Join-Path $exp 'run-validity.json') -Encoding utf8
    Write-Host "Completed scheduled diagnostic matrix; invalid runs and raw data were retained under $raw"
}
finally {
    for ($i=$processes.Count-1; $i -ge 0; $i--) { Stop-Owned $processes[$i] }
}
