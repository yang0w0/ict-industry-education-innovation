param(
    [ValidateSet('Prepare', 'Run')]
    [string]$Stage = 'Prepare',
    [string]$Repo = '',
    [string]$ExperimentDirectoryName = 'PREDICTION-SERVICECURVE-TPOT-CONTRACT-20261001',
    [int]$TraceSeed = 20261002
)

$ErrorActionPreference = 'Stop'
if (-not $Repo) { $Repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path }
$Repo = (Resolve-Path $Repo).Path
$exp = Join-Path (Join-Path $Repo 'experiments') $ExperimentDirectoryName
$frozen = Join-Path $exp 'frozen-inputs'
$raw = Join-Path $exp 'raw'
$bin = Join-Path $exp 'bin'
$manifestPath = Join-Path $exp 'pre-run-freeze.json'
$go = if ($env:MAAS_GATEWAY_GO_BIN) { $env:MAAS_GATEWAY_GO_BIN } else { 'go' }
$portGateway = 18180
$ports = @(18180, 19101, 19102)
$schedule = @(
    @{backend='diag-a'; load='low'; repeat=1}, @{backend='diag-a'; load='low'; repeat=2},
    @{backend='diag-a'; load='near-knee'; repeat=1}, @{backend='diag-a'; load='near-knee'; repeat=2},
    @{backend='diag-b'; load='low'; repeat=1}, @{backend='diag-b'; load='low'; repeat=2},
    @{backend='diag-b'; load='near-knee'; repeat=1}, @{backend='diag-b'; load='near-knee'; repeat=2}
)
$backendSpec = @{
    'diag-a' = @{port=19101; base=120; tpot=8; rates=@{low=4; 'near-knee'=20}}
    'diag-b' = @{port=19102; base=260; tpot=14; rates=@{low=4; 'near-knee'=14}}
}
$owned = [System.Collections.Generic.List[System.Diagnostics.Process]]::new()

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
function Get-LagQuantile([object[]]$Rows, [double]$Probability) {
    $values = @($Rows | ForEach-Object { [double]$_.dispatch_lag_ms } | Sort-Object)
    if ($values.Count -eq 0) { return [double]::PositiveInfinity }
    $position = ($values.Count - 1) * $Probability
    $lower = [int][Math]::Floor($position); $upper = [int][Math]::Ceiling($position)
    if ($lower -eq $upper) { return $values[$lower] }
    return $values[$lower] + ($values[$upper] - $values[$lower]) * ($position - $lower)
}
function Assert-NoPortsInUse {
    $listeners = Get-NetTCPConnection -State Listen -LocalPort $ports -ErrorAction SilentlyContinue
    if ($listeners) { throw "Diagnostic port occupied: $($listeners.LocalPort -join ',')" }
}

try {
    if ($Stage -eq 'Prepare') {
        New-Item -ItemType Directory -Force -Path $frozen, $raw, $bin | Out-Null
        $builds = @(
            @{name='gateway'; package='./cmd/gateway'; out=(Join-Path $bin 'gateway.exe')},
            @{name='mock-backend'; package='./services/mock-backend'; out=(Join-Path $bin 'mock-backend.exe')},
            @{name='loadgen'; package='./tools/loadgen'; out=(Join-Path $bin 'loadgen.exe')}
        )
        foreach ($item in $builds) {
            & $go build -o $item.out $item.package
            if ($LASTEXITCODE -ne 0) { throw "Build failed: $($item.package)" }
        }
        foreach ($id in @('diag-a','diag-b')) {
            $spec = $backendSpec[$id]
            $config = @"
server:
  listen: "127.0.0.1:$portGateway"
auth:
  api_keys: ["sk-prediction-diagnostic-local-only"]
models:
  - name: "prediction-diagnostic"
    backend_model: "mock"
    cache_revision: "prediction-tpot-contract-v1"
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
        $profiles = @(
            @{backend='diag-a'; load='low'; rps=4}, @{backend='diag-a'; load='near-knee'; rps=20},
            @{backend='diag-b'; load='low'; rps=4}, @{backend='diag-b'; load='near-knee'; rps=14}
        )
        foreach ($profile in $profiles) {
            $trace = Join-Path $frozen ("trace-{0}-{1}.jsonl" -f $profile.backend,$profile.load)
            & (Join-Path $bin 'loadgen.exe') -trace-out $trace -trace-count 120 -rps $profile.rps -duration 30s -warmup 10s -max-tokens 64 -length-mix 'short:0.5:16,medium:0.5:64' -length-order balanced -trace-seed $TraceSeed -system-prompt-repeats 40 -prefix-pool 1 -out-dir $frozen -quiet
            if ($LASTEXITCODE -ne 0) { throw "Trace creation failed: $($profile.backend) $($profile.load)" }
        }
        Assert-NoPortsInUse
        $statusPath = Join-Path $frozen 'pre-run-git-status.txt'
        & git -C $Repo status --short | Set-Content -LiteralPath $statusPath -Encoding utf8
        $inputs = [ordered]@{}
        foreach ($file in (Get-ChildItem -LiteralPath $frozen -File | Where-Object Name -ne 'pre-run-git-status.txt')) { $inputs[$file.Name] = Get-Sha256 $file.FullName }
        $binaryHashes = [ordered]@{}
        foreach ($item in $builds) { $binaryHashes[$item.name] = Get-Sha256 $item.out }
        $sourceFiles = @(
            'internal/api/server.go','internal/api/decode_observation.go','internal/api/servicecurve_tpot_contract_test.go',
            'internal/api/cache_handler.go','internal/api/timings_anchor_test.go','internal/api/servicecurve_http_contract_test.go',
            'internal/routing/servicecurve.go','services/mock-backend/main.go','tools/loadgen/main.go','tools/loadgen/trace.go',
            'tools/prediction-diagnostic/run-tpot-contract.ps1','tools/prediction-diagnostic/analyze_tpot_contract.py',
            'docs/interfaces/api.md','docs/interfaces/routing.md','docs/interfaces/registry.md','docs/interfaces/metrics.md'
        )
        $sourceHashes = [ordered]@{}
        foreach ($relative in $sourceFiles) { $sourceHashes[$relative] = Get-Sha256 (Join-Path $Repo $relative) }
        $manifest = [ordered]@{
            experiment='prediction_servicecurve_tpot_contract_diagnostic_v1'
            frozen_at_utc=[DateTimeOffset]::UtcNow.ToString('o')
            repository_head=(& git -C $Repo rev-parse HEAD).Trim()
            git_status_sha256=(Get-Sha256 $statusPath)
            toolchain=(& $go version)
            binaries=$binaryHashes
            source_sha256=$sourceHashes
            frozen_input_sha256=$inputs
            design=[ordered]@{
                backend=@(@{id='diag-a';base_latency_ms=120;tpot_ms=8},@{id='diag-b';base_latency_ms=260;tpot_ms=14})
                runs=8; measured_requests_per_run=120; warmup_seconds=10; repetitions=2
                rates_rps=@{'diag-a'=@{low=4;near_knee=20};'diag-b'=@{low=4;near_knee=14}}
                output_lengths_mock_work_units=@(16,64); length_mix='50% each, balanced frozen traces'; trace_seed=$TraceSeed
                loadgen_concurrency=64; estimated_near_knee_concurrency=@{'diag-a'=22;'diag-b'=31}
                dispatch_gate_ms=[ordered]@{p95=25;p99=50}
                dispatch_gate_basis='At 20 requests/s the shortest inter-arrival is 50ms; frozen P95 gate is half an interval and P99 is one interval. Prior frozen low/near runs at 64 workers had dispatch P95 0.77-1.11ms and P99 1.00-1.28ms.'
                mock=[ordered]@{queue_threshold=16;queue_slope_ms=40;max_queue_delay_ms=1500;max_inflight=200;batching_profile='none';prefix_cache_capacity=0}
                response_cache='disabled'; l3='disabled'; prefix_affinity='disabled'; prediction_guard='disabled'
                rules=@('Exactly 120 measured rows per run; keep all failures and invalid runs.', 'Every measured request must be complete HTTP 200, cache DISABLED, and fixed-backend routed.', 'One-to-one request ID join across CSV, Gateway access log, and Mock stage log.', 'Mock output_work_units must reconcile with usage completion_tokens and requested max_tokens.', 'Gateway service_curve_tpot_valid must be true with response.mock_diagnostic.decode_wall_ms and ms/mock_output_work_unit for every completed measured response.', 'Dispatch P95 > 25ms or P99 > 50ms marks the run INVALID; do not lower rate or change gates after collection.', 'Mock stage logs are offline truth only; no Mock profile/config values enter online training or selection.')
            }
            schedule=$schedule
        }
        $manifest | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $manifestPath -Encoding utf8
        Write-Host "Frozen 8-run TPOT contract diagnostic: $manifestPath"
        return
    }

    if (-not (Test-Path -LiteralPath $manifestPath)) { throw "Frozen manifest missing: $manifestPath" }
    $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    foreach ($entry in $manifest.frozen_input_sha256.PSObject.Properties) {
        if ((Get-Sha256 (Join-Path $frozen $entry.Name)) -ne $entry.Value) { throw "Frozen input changed: $($entry.Name)" }
    }
    foreach ($entry in $manifest.binaries.PSObject.Properties) {
        if ((Get-Sha256 (Join-Path $bin ("{0}.exe" -f $entry.Name))) -ne $entry.Value) { throw "Frozen binary changed: $($entry.Name)" }
    }
    foreach ($entry in $manifest.source_sha256.PSObject.Properties) {
        if ((Get-Sha256 (Join-Path $Repo $entry.Name)) -ne $entry.Value) { throw "Source changed after freeze: $($entry.Name)" }
    }
    if ((Get-Sha256 (Join-Path $frozen 'pre-run-git-status.txt')) -ne $manifest.git_status_sha256) { throw 'Pre-run status snapshot changed.' }
    Assert-NoPortsInUse

    $results = [System.Collections.Generic.List[object]]::new()
    foreach ($job in $manifest.schedule) {
        $name = "{0}-{1}-rep{2}" -f $job.backend,$job.load,$job.repeat
        $runDir = Join-Path $raw $name
        New-Item -ItemType Directory -Force -Path $runDir | Out-Null
        $priorValidityPath = Join-Path $runDir 'run-validity.json'
        if (Test-Path -LiteralPath $priorValidityPath) {
            $priorValidity = Get-Content -LiteralPath $priorValidityPath -Raw | ConvertFrom-Json
            if ($priorValidity.valid -and $priorValidity.adjudicated_after_runner_error) {
                $results.Add($priorValidity)
                Write-Host "[$name] REUSED after recorded post-collection runner error; no requests replayed"
                continue
            }
            throw "Existing run directory is not an explicitly adjudicated completed run: $runDir"
        }
        $spec = $backendSpec[$job.backend]
        $runOwned = [System.Collections.Generic.List[System.Diagnostics.Process]]::new()
        $reasons = [System.Collections.Generic.List[string]]::new()
        try {
            $mockOut = Join-Path $runDir 'mock.stdout.log'; $mockErr = Join-Path $runDir 'mock.stderr.log'
            $gwOut = Join-Path $runDir 'gateway.stdout.jsonl'; $gwErr = Join-Path $runDir 'gateway.stderr.log'
            $loadOut = Join-Path $runDir 'loadgen.stdout.log'; $loadErr = Join-Path $runDir 'loadgen.stderr.log'
            $csv = Join-Path $runDir 'requests.csv'
            $mockArgs = @('-addr',("127.0.0.1:{0}" -f $spec.port),'-node-id',$job.backend,'-model-name','mock','-base-latency-ms',[string]$spec.base,'-tpot-ms',[string]$spec.tpot,'-tokens-min','64','-tokens-max','64','-queue-threshold','16','-queue-slope-ms','40','-max-queue-delay-ms','1500','-max-inflight','200','-tpot-batch-profile','none','-prefix-cache-capacity','0','-diagnostic-timings')
            $mock = Start-Process -FilePath (Join-Path $bin 'mock-backend.exe') -ArgumentList $mockArgs -PassThru -WindowStyle Hidden -RedirectStandardOutput $mockOut -RedirectStandardError $mockErr
            $runOwned.Add($mock); $owned.Add($mock)
            Wait-Http ("http://127.0.0.1:{0}/health" -f $spec.port)
            $null = Invoke-RestMethod -Method Post -Uri ("http://127.0.0.1:{0}/admin/reset" -f $spec.port) -TimeoutSec 5
            $gw = Start-Process -FilePath (Join-Path $bin 'gateway.exe') -ArgumentList @('-config',(Join-Path $frozen "$($job.backend).yaml")) -PassThru -WindowStyle Hidden -RedirectStandardOutput $gwOut -RedirectStandardError $gwErr
            $runOwned.Add($gw); $owned.Add($gw)
            Wait-Http ("http://127.0.0.1:{0}/readyz" -f $portGateway)
            $trace = Join-Path $frozen ("trace-{0}-{1}.jsonl" -f $job.backend,$job.load)
            $loadArgs = @('-url',("http://127.0.0.1:{0}" -f $portGateway),'-key','sk-prediction-diagnostic-local-only','-model','prediction-diagnostic','-concurrency','64','-trace',$trace,'-trace-timeout','20m','-out-dir',$runDir,'-csv',$csv,'-label',$name,'-quiet')
            $load = Start-Process -FilePath (Join-Path $bin 'loadgen.exe') -ArgumentList $loadArgs -PassThru -WindowStyle Hidden -RedirectStandardOutput $loadOut -RedirectStandardError $loadErr
            $owned.Add($load)
            while (-not $load.HasExited) { Start-Sleep -Milliseconds 250; $load.Refresh() }
            $load.WaitForExit()
            if ($load.ExitCode -ne 0) { $reasons.Add("loadgen_exit_$($load.ExitCode)") }
            Start-Sleep -Milliseconds 250
            $rows = @(Import-Csv -LiteralPath $csv)
            $measured = @($rows | Where-Object { $_.warmup -ne 'true' })
            $gateway = @(Read-JsonLog $gwOut | Where-Object { $_.msg -eq 'request' })
            $stages = @(Read-JsonLog $mockErr | Where-Object { $_.event -eq 'mock_request_stages' })
            if ($measured.Count -ne 120) { $reasons.Add('measured_rows_not_120') }
            if ($gateway.Count -ne $rows.Count) { $reasons.Add('gateway_csv_count_mismatch') }
            if ($stages.Count -ne $rows.Count) { $reasons.Add('mock_csv_count_mismatch') }
            $bad = @($measured | Where-Object { $_.status_code -ne '200' -or $_.error -or $_.in_flight -eq 'true' -or $_.backend_id -ne $job.backend -or $_.cache_status -ne 'DISABLED' })
            if ($bad.Count) { $reasons.Add('measured_request_error_or_route_cache_mismatch') }
            $csvMap=@{}; foreach($row in $rows){ if($row.request_id){$csvMap[$row.request_id]=$row} }
            $gatewayMap=@{}; foreach($gatewayRow in $gateway){ if($gatewayRow.request_id){$gatewayMap[$gatewayRow.request_id]=$gatewayRow} }
            $stageMap=@{}; foreach($stageRow in $stages){ if($stageRow.request_id){$stageMap[$stageRow.request_id]=$stageRow} }
            $joinErrors=0; $outputErrors=0; $routeErrors=0; $trainingErrors=0
            foreach($row in $rows){
                if(-not $row.request_id -or -not $stageMap.ContainsKey($row.request_id) -or -not $gatewayMap.ContainsKey($row.request_id)){ $joinErrors++; continue }
                $stageRow=$stageMap[$row.request_id]
                if($stageRow.status -ne 'completed' -or [int]$stageRow.output_work_units -ne [int]$row.completion_tokens -or [int]$stageRow.output_work_units -ne [int]$row.max_tokens){$outputErrors++}
                if($row.warmup -ne 'true') { $gatewayRow=$gatewayMap[$row.request_id]; if(-not $gatewayRow.service_curve_tpot_valid -or $gatewayRow.service_curve_tpot_source -ne 'response.mock_diagnostic.decode_wall_ms' -or $gatewayRow.service_curve_tpot_unit -ne 'ms/mock_output_work_unit'){ $trainingErrors++ } }
            }
            foreach($entry in $gateway){if($entry.backend_id -ne $job.backend -or -not $stageMap.ContainsKey($entry.request_id)){$routeErrors++}}
            if($joinErrors){$reasons.Add("request_id_join_errors_$joinErrors")}
            if($outputErrors){$reasons.Add("output_reconciliation_errors_$outputErrors")}
            if($routeErrors){$reasons.Add("fixed_backend_route_errors_$routeErrors")}
            if($trainingErrors){$reasons.Add("training_contract_invalid_$trainingErrors")}
            $p95=Get-LagQuantile $measured 0.95; $p99=Get-LagQuantile $measured 0.99
            if($p95 -gt 25){$reasons.Add('dispatch_p95_over_25ms')}
            if($p99 -gt 50){$reasons.Add('dispatch_p99_over_50ms')}
            $result=[ordered]@{run=$name;valid=($reasons.Count -eq 0);invalid_reasons=@($reasons);rows=$rows.Count;warmup=($rows.Count-$measured.Count);measured=$measured.Count;gateway_rows=$gateway.Count;mock_stage_rows=$stages.Count;id_join_errors=$joinErrors;output_reconcile_errors=$outputErrors;route_errors=$routeErrors;training_contract_errors=$trainingErrors;dispatch_lag_p95_ms=$p95;dispatch_lag_p99_ms=$p99;backend=$job.backend;load=$job.load;repeat=$job.repeat;target_rps=$spec.rates[$job.load];csv='requests.csv';gateway_log='gateway.stdout.jsonl';mock_log='mock.stderr.log'}
            $result | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $runDir 'run-validity.json') -Encoding utf8
            $results.Add($result)
            Write-Host ("[{0}] {1} measured={2} dispatch p95/p99={3:N2}/{4:N2}ms" -f $name,$(if($result.valid){'VALID'}else{'INVALID'}),$measured.Count,$p95,$p99)
        }
        catch {
            $result=[ordered]@{run=$name;valid=$false;invalid_reasons=@("runner_error: $($_.Exception.Message)");backend=$job.backend;load=$job.load;repeat=$job.repeat}
            $result | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $runDir 'run-validity.json') -Encoding utf8
            $results.Add($result)
            Write-Host "[$name] INVALID: $($_.Exception.Message)"
        }
        finally { for($i=$runOwned.Count-1;$i -ge 0;$i--){Stop-Owned $runOwned[$i]} }
    }
    $results | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath (Join-Path $exp 'run-validity.json') -Encoding utf8
    Write-Host "Finished scheduled 8 runs; invalid runs and raw evidence are retained under $raw"
}
finally { for($i=$owned.Count-1;$i -ge 0;$i--){Stop-Owned $owned[$i]} }
