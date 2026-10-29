param(
    [ValidateSet('Prepare', 'Prediction', 'RouteAB')]
    [string]$Stage = 'Prepare',
    [string]$Repo = '',
    [string]$ExperimentDirectoryName = 'PREDICTION-DECODE-LOAD-COMPAT-20261001'
)

$ErrorActionPreference = 'Stop'
if (-not $Repo) { $Repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path }
$Repo = (Resolve-Path $Repo).Path
$Exp = Join-Path (Join-Path $Repo 'experiments') $ExperimentDirectoryName
$Frozen = Join-Path $Exp 'frozen-inputs'
$Raw = Join-Path $Exp 'raw'
$Bin = Join-Path $Exp 'bin'
$ManifestPath = Join-Path $Exp 'pre-run-freeze.json'
$Go = if ($env:MAAS_GATEWAY_GO_BIN) { $env:MAAS_GATEWAY_GO_BIN } else { 'go' }
$GatewayPort = 18180
$Ports = @(18180, 19101, 19102)
$BackendSpec = @{
    'diag-a' = @{port=19101; base=120; tpot=8; rates=@{low=4; 'near-knee'=20}}
    'diag-b' = @{port=19102; base=260; tpot=14; rates=@{low=4; 'near-knee'=14}}
}
$Owned = [System.Collections.Generic.List[System.Diagnostics.Process]]::new()

function Get-Sha256([string]$Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function Read-JsonLog([string]$Path) {
    $items = [System.Collections.Generic.List[object]]::new()
    foreach ($line in (Get-Content -LiteralPath $Path -ErrorAction SilentlyContinue)) {
        $start = $line.IndexOf('{')
        if ($start -lt 0) { continue }
        try { $items.Add(($line.Substring($start) | ConvertFrom-Json)) } catch { }
    }
    return @($items)
}
function Get-Quantile([object[]]$Rows, [string]$Field, [double]$Probability) {
    $values = @($Rows | ForEach-Object { [double]$_.$Field } | Where-Object { [double]::IsFinite($_) } | Sort-Object)
    if ($values.Count -eq 0) { return $null }
    $position = ($values.Count - 1) * $Probability
    $lower = [int][Math]::Floor($position); $upper = [int][Math]::Ceiling($position)
    if ($lower -eq $upper) { return $values[$lower] }
    return $values[$lower] + ($values[$upper] - $values[$lower]) * ($position - $lower)
}
function Assert-NoPortsInUse {
    $listeners = Get-NetTCPConnection -State Listen -LocalPort $Ports -ErrorAction SilentlyContinue
    if ($listeners) { throw "Diagnostic port occupied: $($listeners.LocalPort -join ',')" }
}
function Stop-Owned([System.Diagnostics.Process]$Process) {
    if ($null -ne $Process -and -not $Process.HasExited) {
        Stop-Process -Id $Process.Id -Force -ErrorAction SilentlyContinue
        $null = $Process.WaitForExit()
    }
}
function Wait-Http([string]$Url, [int]$TimeoutSeconds = 30) {
    $until = [DateTimeOffset]::UtcNow.AddSeconds($TimeoutSeconds)
    while ([DateTimeOffset]::UtcNow -lt $until) {
        try { $null = Invoke-RestMethod -Uri $Url -TimeoutSec 2; return } catch { Start-Sleep -Milliseconds 200 }
    }
    throw "Health endpoint timed out: $Url"
}
function Write-GatewayConfig([string]$Path, [string]$Mode, [string[]]$EndpointIds) {
    $endpoints = [System.Collections.Generic.List[string]]::new()
    foreach ($id in $EndpointIds) {
        $spec = $BackendSpec[$id]
        $endpoints.Add("      - id: `"$id`"`n        url: `"http://127.0.0.1:$($spec.port)`"`n        weight: 1")
    }
    $yaml = @"
server:
  listen: "127.0.0.1:$GatewayPort"
auth:
  api_keys: ["sk-decode-load-local-only"]
models:
  - name: "prediction-diagnostic"
    backend_model: "mock"
    cache_revision: "decode-load-unit-v1"
    max_context: 8192
    endpoints:
$($endpoints -join "`n")
logging:
  level: "info"
  access_log: true
routing:
  strategy: "service_curve"
  log_decisions: true
  service_curve:
    decode_load_mode: "$Mode"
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
    Set-Content -LiteralPath $Path -Value $yaml -Encoding utf8
}
function New-FrozenTrace([string]$Name, [double]$RPS, [int64]$Seed, [int]$ExpectedWarmupRows) {
    $path = Join-Path $Frozen $Name
    & (Join-Path $Bin 'loadgen.exe') -trace-out $path -out-dir $Exp -rps $RPS -duration '30s' -warmup '10s' -trace-count 120 -trace-seed $Seed -length-mix 'short:0.5:16,medium:0.5:64' -length-order balanced -repeat-ratio 0.5 -dataset-size 200 -quiet
    if ($LASTEXITCODE -ne 0) { throw "Trace generation failed: $Name" }
    $records = @(Get-Content -LiteralPath $path | ForEach-Object { $_ | ConvertFrom-Json })
    $warm = @($records | Where-Object { $_.warmup -eq $true }).Count
    $measured = @($records | Where-Object { $_.warmup -ne $true })
    if ($records.Count -ne (120 + $ExpectedWarmupRows) -or $warm -ne $ExpectedWarmupRows -or $measured.Count -ne 120) {
        throw "Trace boundary mismatch: $Name total=$($records.Count) warmup=$warm measured=$($measured.Count)"
    }
    $span = [double]$records[-1].at_ms - [double]$records[0].at_ms
    if ($span -le 0) { throw "Trace has no positive schedule span: $Name" }
    $actualRPS = ($records.Count - 1) * 1000.0 / $span
    if ([Math]::Abs($actualRPS - $RPS) -gt 0.01) { throw "Trace rate mismatch: $Name expected=$RPS actual=$actualRPS" }
    $tiers = @{}
    foreach ($row in $measured) { $tiers[$row.length_tier] = 1 + [int]$tiers[$row.length_tier] }
    if ([int]$tiers['short'] -ne 60 -or [int]$tiers['medium'] -ne 60) { throw "Trace output strata mismatch: $Name" }
    return [ordered]@{path=$Name;target_rps=$RPS;actual_planned_rps=$actualRPS;seed=$Seed;warmup_rows=$warm;measured_rows=$measured.Count;output_units_16=$tiers['short'];output_units_64=$tiers['medium']}
}
function Get-ActualArrivalRPS([object[]]$Rows) {
    $ticks = @($Rows | Where-Object { $_.started_at } | ForEach-Object { ([DateTimeOffset]::Parse($_.started_at)).UtcTicks } | Sort-Object)
    if ($ticks.Count -lt 2 -or $ticks[-1] -le $ticks[0]) { return 0.0 }
    return ($ticks.Count - 1) / (($ticks[-1] - $ticks[0]) / 10000000.0)
}
function Start-Mock([string]$Id, [string]$RunDir) {
    $spec = $BackendSpec[$Id]
    $out = Join-Path $RunDir "$Id.stdout.log"; $err = Join-Path $RunDir "$Id.stderr.log"
    $args = @('-addr',("127.0.0.1:{0}" -f $spec.port),'-node-id',$Id,'-model-name','mock','-base-latency-ms',[string]$spec.base,'-tpot-ms',[string]$spec.tpot,'-tokens-min','64','-tokens-max','64','-queue-threshold','16','-queue-slope-ms','40','-max-queue-delay-ms','1500','-max-inflight','200','-tpot-batch-profile','none','-prefix-cache-capacity','0','-diagnostic-timings')
    $proc = Start-Process -FilePath (Join-Path $Bin 'mock-backend.exe') -ArgumentList $args -PassThru -WindowStyle Hidden -RedirectStandardOutput $out -RedirectStandardError $err
    $Owned.Add($proc)
    Wait-Http ("http://127.0.0.1:{0}/health" -f $spec.port)
    $null = Invoke-RestMethod -Method Post -Uri ("http://127.0.0.1:{0}/admin/reset" -f $spec.port) -TimeoutSec 5
    return $proc
}
function Assert-FrozenIdentity {
    $m = Get-Content -LiteralPath $ManifestPath -Raw | ConvertFrom-Json
    foreach ($entry in $m.frozen_input_sha256.PSObject.Properties) {
        if ((Get-Sha256 (Join-Path $Frozen $entry.Name)) -ne $entry.Value) { throw "Frozen input changed: $($entry.Name)" }
    }
    foreach ($entry in $m.binaries.PSObject.Properties) {
        if ((Get-Sha256 (Join-Path $Bin ("{0}.exe" -f $entry.Name))) -ne $entry.Value) { throw "Binary changed after freeze: $($entry.Name)" }
    }
    foreach ($entry in $m.source_sha256.PSObject.Properties) {
        if ((Get-Sha256 (Join-Path $Repo $entry.Name)) -ne $entry.Value) { throw "Source changed after freeze: $($entry.Name)" }
    }
    if ((Get-Sha256 (Join-Path $Frozen 'pre-run-git-status.txt')) -ne $m.pre_run_status_sha256) { throw 'Pre-run status snapshot changed.' }
    return $m
}

try {
    if ($Stage -eq 'Prepare') {
        if (Test-Path -LiteralPath $Exp) { throw "Experiment directory already exists; refusing to overwrite: $Exp" }
        New-Item -ItemType Directory -Force -Path $Frozen,(Join-Path $Raw 'prediction'),(Join-Path $Raw 'route-ab'),$Bin | Out-Null
        Write-GatewayConfig (Join-Path $Frozen 'prediction-diag-a.yaml') 'shadow' @('diag-a')
        Write-GatewayConfig (Join-Path $Frozen 'prediction-diag-b.yaml') 'shadow' @('diag-b')
        Write-GatewayConfig (Join-Path $Frozen 'route-legacy.yaml') 'legacy' @('diag-a','diag-b')
        Write-GatewayConfig (Join-Path $Frozen 'route-output-only.yaml') 'output_only' @('diag-a','diag-b')
        $builds = @(
            @{name='gateway'; package='./cmd/gateway'; out=(Join-Path $Bin 'gateway.exe')},
            @{name='mock-backend'; package='./services/mock-backend'; out=(Join-Path $Bin 'mock-backend.exe')},
            @{name='loadgen'; package='./tools/loadgen'; out=(Join-Path $Bin 'loadgen.exe')}
        )
        foreach ($item in $builds) {
            & $Go build -o $item.out $item.package
            if ($LASTEXITCODE -ne 0) { throw "Build failed: $($item.package)" }
        }
        $traceDesign = @(
            (New-FrozenTrace 'trace-low.jsonl' 4 20261004 40),
            (New-FrozenTrace 'trace-near-knee-diag-a.jsonl' 20 20261005 200),
            (New-FrozenTrace 'trace-near-knee-diag-b.jsonl' 14 20261006 140),
            (New-FrozenTrace 'trace-route-near-knee.jsonl' 20 20261007 200)
        )
        foreach ($cfg in (Get-ChildItem -LiteralPath $Frozen -Filter '*.yaml')) {
            & (Join-Path $Bin 'gateway.exe') -config $cfg.FullName -check-config
            if ($LASTEXITCODE -ne 0) { throw "Frozen config invalid: $($cfg.Name)" }
        }
        Assert-NoPortsInUse
        $statusPath = Join-Path $Frozen 'pre-run-git-status.txt'
        & git -C $Repo status --short | Set-Content -LiteralPath $statusPath -Encoding utf8
        $inputHashes = [ordered]@{}
        foreach ($file in (Get-ChildItem -LiteralPath $Frozen -File | Where-Object Name -ne 'pre-run-git-status.txt')) { $inputHashes[$file.Name] = Get-Sha256 $file.FullName }
        $binaryHashes = [ordered]@{}
        foreach ($item in $builds) { $binaryHashes[$item.name] = Get-Sha256 $item.out }
        $sourceFiles = @(
            'internal/routing/servicecurve.go','internal/routing/decode_load_projection.go','internal/routing/decode_load_projection_test.go',
            'internal/config/config.go','internal/config/decode_load_mode_test.go','cmd/gateway/main.go','internal/api/server.go',
            'services/mock-backend/main.go','tools/loadgen/main.go','tools/loadgen/trace.go',
            'tools/loadgen/main_test.go','tools/loadgen/trace_order_test.go',
            'tools/prediction-diagnostic/run-decode-load-unit.ps1','tools/prediction-diagnostic/analyze_decode_load_unit.py',
            'docs/interfaces/config.md','docs/interfaces/routing.md','docs/interfaces/api.md','docs/interfaces/mock-backend.md',
            'docs/interfaces/tooling.md','CHANGELOG.md'
        )
        $sourceHashes = [ordered]@{}
        foreach ($relative in $sourceFiles) { $sourceHashes[$relative] = Get-Sha256 (Join-Path $Repo $relative) }
        $manifest = [ordered]@{
            experiment='prediction_decode_load_unit_compat_v2'
            frozen_at_utc=[DateTimeOffset]::UtcNow.ToString('o')
            repository_head=(& git -C $Repo rev-parse HEAD).Trim()
            pre_run_status_sha256=(Get-Sha256 $statusPath)
            toolchain=(& $Go version)
            binaries=$binaryHashes
            source_sha256=$sourceHashes
            frozen_input_sha256=$inputHashes
            design=[ordered]@{
                independent_seed=20261004
                trace_warmup_seconds=10
                traces=$traceDesign
                backend=@(@{id='diag-a';base_latency_ms=120;tpot_ms=8;rps=@{low=4;'near-knee'=20};trace_low='trace-low.jsonl';trace_near_knee='trace-near-knee-diag-a.jsonl'},@{id='diag-b';base_latency_ms=260;tpot_ms=14;rps=@{low=4;'near-knee'=14};trace_low='trace-low.jsonl';trace_near_knee='trace-near-knee-diag-b.jsonl'})
                route_load=@{low_rps=4;near_knee_rps=20;near_knee_trace='trace-route-near-knee.jsonl'}
                mock=@{queue_threshold=16;queue_slope_ms=40;max_queue_delay_ms=1500;max_inflight=200;batch_profile='none';prefix_cache_capacity=0}
                prediction_runs=@(@{backend='diag-a';load='low'},@{backend='diag-b';load='low'},@{backend='diag-a';load='near-knee'},@{backend='diag-b';load='near-knee'})
                route_ab_schedule=@(
                    @{mode='legacy';load='low';repeat=1},@{mode='output_only';load='low';repeat=1},
                    @{mode='output_only';load='near-knee';repeat=1},@{mode='legacy';load='near-knee';repeat=1},
                    @{mode='legacy';load='near-knee';repeat=2},@{mode='output_only';load='near-knee';repeat=2},
                    @{mode='output_only';load='low';repeat=2},@{mode='legacy';load='low';repeat=2}
                )
                measured_requests_per_run=120; warmup_rows_by_profile=@{low=40;'near-knee-diag-a'=200;'near-knee-diag-b'=140;'route-near-knee'=200}; concurrency=64; output_units=@(16,64)
                dispatch_gate_ms=@{p95=25;p99=50}
                prediction_gate=@{minimum_samples_per_backend_load_output_stratum=20; aggregate_mae_relative_reduction=0.10; maximum_stratum_mae_relative_worsening=0.05}
                route_gate=@{measured_rows=120;cache='disabled';exact_source_identity=$true;no_posthoc_parameter_changes=$true;maximum_metric_worsening_pct=5;minimum_metric_improvement_pct=5;stable_improvement_rule='Across both load tiers, both repeats must be valid with zero errors/incomplete; pooled per-load TTFT P95 and MISS TPOT P95 may not worsen by >5%, and at least one must improve by >=5% in each load tier with the same direction in both repeats.'}
                validity=@('Every prediction request joins CSV, gateway decision/access log, and Mock completed-stage log by request_id.', 'Use Mock decode_wall_ms / output_work_units as offline truth; never include cache waiters or stored hits in decode TPOT.', 'Dispatch P95 > 25ms or P99 > 50ms invalidates the run; do not alter thresholds.', 'Route AB runs only if paired prediction gate passes; the route schedule is fixed and interleaved.', 'Any incomplete, error, route/source identity mismatch, or insufficient stratum coverage is retained and marked INVALID; no threshold relaxation.')
            }
        }
        $manifest | ConvertTo-Json -Depth 14 | Set-Content -LiteralPath $ManifestPath -Encoding utf8
        Write-Host "Frozen experiment: $ManifestPath"
        return
    }

    if (-not (Test-Path -LiteralPath $ManifestPath)) { throw "Frozen manifest missing: $ManifestPath" }
    $manifest = Assert-FrozenIdentity
    Assert-NoPortsInUse
    if ($Stage -eq 'RouteAB') {
        $predictionPath = Join-Path $Exp 'prediction-comparison.json'
        if (-not (Test-Path -LiteralPath $predictionPath)) { throw 'Paired prediction analysis is missing; route A/B is not authorized by the frozen gate.' }
        $prediction = Get-Content -LiteralPath $predictionPath -Raw | ConvertFrom-Json
        if (-not $prediction.gate_passed) { throw 'Paired prediction gate failed; route A/B must not run.' }
        $jobs = @($manifest.design.route_ab_schedule)
        foreach ($job in $jobs) {
            $name = "{0}-{1}-rep{2}" -f $job.mode,$job.load,$job.repeat
            $runDir = Join-Path (Join-Path $Raw 'route-ab') $name
            if (Test-Path (Join-Path $runDir 'run-validity.json')) { throw "Run already has a result; refusing replay: $name" }
            New-Item -ItemType Directory -Force -Path $runDir | Out-Null
            $reasons = [System.Collections.Generic.List[string]]::new()
            try {
                $null = Start-Mock 'diag-a' $runDir; $null = Start-Mock 'diag-b' $runDir
                $gwOut=Join-Path $runDir 'gateway.stdout.jsonl'; $gwErr=Join-Path $runDir 'gateway.stderr.log'; $loadOut=Join-Path $runDir 'loadgen.stdout.log'; $loadErr=Join-Path $runDir 'loadgen.stderr.log'; $csv=Join-Path $runDir 'requests.csv'
                $cfg = if ($job.mode -eq 'legacy') { 'route-legacy.yaml' } else { 'route-output-only.yaml' }
                $gw = Start-Process -FilePath (Join-Path $Bin 'gateway.exe') -ArgumentList @('-config',(Join-Path $Frozen $cfg)) -PassThru -WindowStyle Hidden -RedirectStandardOutput $gwOut -RedirectStandardError $gwErr
                $Owned.Add($gw); Wait-Http ("http://127.0.0.1:{0}/readyz" -f $GatewayPort)
                $traceName = if ($job.load -eq 'low') { 'trace-low.jsonl' } else { 'trace-route-near-knee.jsonl' }
                $trace=Join-Path $Frozen $traceName
                $load=Start-Process -FilePath (Join-Path $Bin 'loadgen.exe') -ArgumentList @('-url',( "http://127.0.0.1:{0}" -f $GatewayPort),'-key','sk-decode-load-local-only','-model','prediction-diagnostic','-concurrency','64','-trace',$trace,'-trace-timeout','20m','-out-dir',$runDir,'-csv',$csv,'-label',$name,'-quiet') -PassThru -WindowStyle Hidden -RedirectStandardOutput $loadOut -RedirectStandardError $loadErr
                $Owned.Add($load); while (-not $load.HasExited) { Start-Sleep -Milliseconds 250; $load.Refresh() }; $load.WaitForExit()
                if ($load.ExitCode -ne 0) { $reasons.Add("loadgen_exit_$($load.ExitCode)") }
                Start-Sleep -Milliseconds 250
                $rows=@(Import-Csv -LiteralPath $csv); $measured=@($rows | Where-Object {$_.warmup -ne 'true'})
                $gateway=@(Read-JsonLog $gwOut | Where-Object {$_.msg -eq 'request'})
                $stageRows=@(); foreach($id in @('diag-a','diag-b')) { $stageRows += @(Read-JsonLog (Join-Path $runDir "$id.stderr.log") | Where-Object {$_.event -eq 'mock_request_stages'}) }
                $expectedWarmup = if ($job.load -eq 'low') { 40 } else { 200 }
                $warmupRows = @($rows | Where-Object {$_.warmup -eq 'true'}).Count
                if ($measured.Count -ne 120) { $reasons.Add('measured_rows_not_120') }
                if ($warmupRows -ne $expectedWarmup -or $rows.Count -ne (120 + $expectedWarmup)) { $reasons.Add('trace_warmup_boundary_mismatch') }
                if ($gateway.Count -ne $rows.Count) { $reasons.Add('gateway_csv_count_mismatch') }
                if ($stageRows.Count -ne $rows.Count) { $reasons.Add('mock_stage_row_count_mismatch') }
                $bad=@($measured | Where-Object {$_.status_code -ne '200' -or $_.error -or $_.in_flight -eq 'true' -or $_.cache_status -ne 'DISABLED'})
                if ($bad.Count) { $reasons.Add('measured_request_error_incomplete_or_cache_mismatch') }
                $csvMap=@{}; foreach($row in $rows) { if($row.request_id){$csvMap[$row.request_id]=$row} }
                $stageMap=@{}; foreach($row in $stageRows) {if($row.request_id){$stageMap[$row.request_id]=$row}}
                $joinErrors=0; $routeErrors=0; $trainingErrors=0
                foreach($row in $rows){
                    if(-not $row.request_id -or -not $stageMap.ContainsKey($row.request_id)){$joinErrors++;continue}
                    if($stageMap[$row.request_id].backend_id -ne $row.backend_id -or $stageMap[$row.request_id].status -ne 'completed' -or [int]$stageMap[$row.request_id].output_work_units -ne [int]$row.completion_tokens){$routeErrors++}
                    if($row.warmup -ne 'true'){$log=$gateway | Where-Object {$_.request_id -eq $row.request_id} | Select-Object -First 1;if(-not $log.service_curve_tpot_valid -or $log.service_curve_tpot_source -ne 'response.mock_diagnostic.decode_wall_ms'){$trainingErrors++}}
                }
                if($joinErrors){$reasons.Add("request_id_join_errors_$joinErrors")}; if($routeErrors){$reasons.Add("route_or_output_reconciliation_errors_$routeErrors")}; if($trainingErrors){$reasons.Add("training_contract_invalid_$trainingErrors")}
                $p95=Get-Quantile $measured 'dispatch_lag_ms' 0.95; $p99=Get-Quantile $measured 'dispatch_lag_ms' 0.99
                if($null -eq $p95 -or $p95 -gt 25){$reasons.Add('dispatch_p95_missing_or_over_25ms')}; if($null -eq $p99 -or $p99 -gt 50){$reasons.Add('dispatch_p99_missing_or_over_50ms')}
                $actualRPS = Get-ActualArrivalRPS $measured
                $result=[ordered]@{run=$name;mode=$job.mode;load=$job.load;repeat=$job.repeat;valid=($reasons.Count -eq 0);invalid_reasons=@($reasons);rows=$rows.Count;warmup_rows=$warmupRows;measured=$measured.Count;actual_arrival_rps=$actualRPS;gateway_rows=$gateway.Count;mock_stage_rows=$stageRows.Count;id_join_errors=$joinErrors;route_errors=$routeErrors;training_contract_errors=$trainingErrors;dispatch_lag_p95_ms=$p95;dispatch_lag_p99_ms=$p99;csv='requests.csv';gateway_log='gateway.stdout.jsonl'}
                $result | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $runDir 'run-validity.json') -Encoding utf8
                Write-Host ("[{0}] {1} measured={2} dispatch={3:N2}/{4:N2}ms" -f $name,$(if($result.valid){'VALID'}else{'INVALID'}),$measured.Count,$p95,$p99)
            } catch {
                @{run=$name;mode=$job.mode;load=$job.load;repeat=$job.repeat;valid=$false;invalid_reasons=@("runner_error: $($_.Exception.Message)")} | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $runDir 'run-validity.json') -Encoding utf8
                Write-Warning "[$name] retained INVALID after runner error: $($_.Exception.Message)"
            } finally { foreach ($p in @($Owned)) { Stop-Owned $p; $Owned.Remove($p) } }
        }
    } else {
        foreach ($job in @($manifest.design.prediction_runs)) {
            $name = "{0}-{1}" -f $job.backend,$job.load
            $runDir = Join-Path (Join-Path $Raw 'prediction') $name
            if (Test-Path (Join-Path $runDir 'run-validity.json')) { throw "Run already has a result; refusing replay: $name" }
            New-Item -ItemType Directory -Force -Path $runDir | Out-Null
            $reasons=[System.Collections.Generic.List[string]]::new(); $spec=$BackendSpec[$job.backend]
            try {
                $null=Start-Mock $job.backend $runDir
                $gwOut=Join-Path $runDir 'gateway.stdout.jsonl'; $gwErr=Join-Path $runDir 'gateway.stderr.log'; $loadOut=Join-Path $runDir 'loadgen.stdout.log'; $loadErr=Join-Path $runDir 'loadgen.stderr.log'; $csv=Join-Path $runDir 'requests.csv'
                $gw=Start-Process -FilePath (Join-Path $Bin 'gateway.exe') -ArgumentList @('-config',(Join-Path $Frozen "prediction-$($job.backend).yaml")) -PassThru -WindowStyle Hidden -RedirectStandardOutput $gwOut -RedirectStandardError $gwErr
                $Owned.Add($gw); Wait-Http ("http://127.0.0.1:{0}/readyz" -f $GatewayPort)
                $traceName = if ($job.load -eq 'low') { 'trace-low.jsonl' } elseif ($job.backend -eq 'diag-b') { 'trace-near-knee-diag-b.jsonl' } else { 'trace-near-knee-diag-a.jsonl' }
                $trace=Join-Path $Frozen $traceName
                $load=Start-Process -FilePath (Join-Path $Bin 'loadgen.exe') -ArgumentList @('-url',( "http://127.0.0.1:{0}" -f $GatewayPort),'-key','sk-decode-load-local-only','-model','prediction-diagnostic','-concurrency','64','-trace',$trace,'-trace-timeout','20m','-out-dir',$runDir,'-csv',$csv,'-label',$name,'-quiet') -PassThru -WindowStyle Hidden -RedirectStandardOutput $loadOut -RedirectStandardError $loadErr
                $Owned.Add($load); while (-not $load.HasExited) { Start-Sleep -Milliseconds 250; $load.Refresh() }; $load.WaitForExit()
                if($load.ExitCode -ne 0){$reasons.Add("loadgen_exit_$($load.ExitCode)")}; Start-Sleep -Milliseconds 250
                $rows=@(Import-Csv -LiteralPath $csv); $measured=@($rows | Where-Object {$_.warmup -ne 'true'}); $gateway=@(Read-JsonLog $gwOut | Where-Object {$_.msg -eq 'request'}); $stages=@(Read-JsonLog (Join-Path $runDir "$($job.backend).stderr.log") | Where-Object {$_.event -eq 'mock_request_stages'})
                $expectedWarmup = if ($job.load -eq 'low') { 40 } elseif ($job.backend -eq 'diag-b') { 140 } else { 200 }
                $warmupRows = @($rows | Where-Object {$_.warmup -eq 'true'}).Count
                if($measured.Count -ne 120){$reasons.Add('measured_rows_not_120')}; if($warmupRows -ne $expectedWarmup -or $rows.Count -ne (120+$expectedWarmup)){$reasons.Add('trace_warmup_boundary_mismatch')}; if($gateway.Count -ne $rows.Count){$reasons.Add('gateway_csv_count_mismatch')}; if($stages.Count -ne $rows.Count){$reasons.Add('mock_stage_row_count_mismatch')}
                $bad=@($measured | Where-Object {$_.status_code -ne '200' -or $_.error -or $_.in_flight -eq 'true' -or $_.backend_id -ne $job.backend -or $_.cache_status -ne 'DISABLED'}); if($bad.Count){$reasons.Add('measured_request_error_incomplete_or_route_cache_mismatch')}
                $csvMap=@{}; foreach($row in $rows){if($row.request_id){$csvMap[$row.request_id]=$row}}; $stageMap=@{}; foreach($row in $stages){if($row.request_id){$stageMap[$row.request_id]=$row}}
                $joinErrors=0; $trainingErrors=0; $compareErrors=0
                foreach($row in $rows){if(-not $row.request_id -or -not $stageMap.ContainsKey($row.request_id)){$joinErrors++;continue};$truth=$stageMap[$row.request_id];if($truth.status -ne 'completed' -or [int]$truth.output_work_units -ne [int]$row.completion_tokens){$compareErrors++};if($row.warmup -ne 'true'){$log=$gateway | Where-Object {$_.request_id -eq $row.request_id} | Select-Object -First 1;if(-not $log.service_curve_tpot_valid -or $log.service_curve_tpot_source -ne 'response.mock_diagnostic.decode_wall_ms'){$trainingErrors++}}}
                if($joinErrors){$reasons.Add("request_id_join_errors_$joinErrors")};if($trainingErrors){$reasons.Add("training_contract_invalid_$trainingErrors")};if($compareErrors){$reasons.Add("completion_truth_mismatch_$compareErrors")}
                $p95=Get-Quantile $measured 'dispatch_lag_ms' 0.95;$p99=Get-Quantile $measured 'dispatch_lag_ms' 0.99;if($null -eq $p95 -or $p95 -gt 25){$reasons.Add('dispatch_p95_missing_or_over_25ms')};if($null -eq $p99 -or $p99 -gt 50){$reasons.Add('dispatch_p99_missing_or_over_50ms')}
                $actualRPS=Get-ActualArrivalRPS $measured
                $result=[ordered]@{run=$name;backend=$job.backend;load=$job.load;valid=($reasons.Count -eq 0);invalid_reasons=@($reasons);rows=$rows.Count;warmup_rows=$warmupRows;measured=$measured.Count;actual_arrival_rps=$actualRPS;gateway_rows=$gateway.Count;mock_stage_rows=$stages.Count;id_join_errors=$joinErrors;training_contract_errors=$trainingErrors;truth_errors=$compareErrors;dispatch_lag_p95_ms=$p95;dispatch_lag_p99_ms=$p99;csv='requests.csv';gateway_log='gateway.stdout.jsonl';mock_log="$($job.backend).stderr.log"}
                $result | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $runDir 'run-validity.json') -Encoding utf8
                Write-Host ("[{0}] {1} measured={2} dispatch={3:N2}/{4:N2}ms" -f $name,$(if($result.valid){'VALID'}else{'INVALID'}),$measured.Count,$p95,$p99)
            } catch {
                @{run=$name;backend=$job.backend;load=$job.load;valid=$false;invalid_reasons=@("runner_error: $($_.Exception.Message)")} | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $runDir 'run-validity.json') -Encoding utf8
                Write-Warning "[$name] retained INVALID after runner error: $($_.Exception.Message)"
            } finally { foreach ($p in @($Owned)) { Stop-Owned $p; $Owned.Remove($p) } }
        }
    }
    $actualSource=[ordered]@{captured_at_utc=[DateTimeOffset]::UtcNow.ToString('o');source_sha256=[ordered]@{};binary_sha256=[ordered]@{};frozen_input_sha256=[ordered]@{}}
    foreach($entry in $manifest.source_sha256.PSObject.Properties){$actualSource.source_sha256[$entry.Name]=Get-Sha256 (Join-Path $Repo $entry.Name)}
    foreach($entry in $manifest.binaries.PSObject.Properties){$actualSource.binary_sha256[$entry.Name]=Get-Sha256 (Join-Path $Bin ("{0}.exe" -f $entry.Name))}
    foreach($entry in $manifest.frozen_input_sha256.PSObject.Properties){$actualSource.frozen_input_sha256[$entry.Name]=Get-Sha256 (Join-Path $Frozen $entry.Name)}
    $actualSource | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $Exp 'post-run-identity.json') -Encoding utf8
} finally { foreach ($p in @($Owned)) { Stop-Owned $p } }
