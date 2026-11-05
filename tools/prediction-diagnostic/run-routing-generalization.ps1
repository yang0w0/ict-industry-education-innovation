param([ValidateSet('Prepare','Run')][string]$Stage='Prepare')
$ErrorActionPreference='Stop'
$Repo=(Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Name='MOCK-ROUTING-GENERALIZATION-20261001-v2'
$Exp=Join-Path (Join-Path $Repo 'experiments') $Name
$Frozen=Join-Path $Exp 'frozen-inputs'; $Bin=Join-Path $Exp 'bin'; $Raw=Join-Path $Exp 'raw'
$Go=if($env:MAAS_GATEWAY_GO_BIN){$env:MAAS_GATEWAY_GO_BIN}else{Join-Path $Repo '..\tools\go127\bin\go.exe'}
$GatewayPort=18280; $APort=19201; $BPort=19202
$Owned=[System.Collections.Generic.List[System.Diagnostics.Process]]::new()
function Hash([string]$p){(Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLowerInvariant()}
function JsonLog([string]$p){$a=@();foreach($line in (Get-Content -LiteralPath $p -ErrorAction SilentlyContinue)){ $i=$line.IndexOf('{');if($i -ge 0){try{$a+=($line.Substring($i)|ConvertFrom-Json)}catch{}}};return $a}
function Quantile([double[]]$v,[double]$q){$v=@($v|Sort-Object);if(!$v.Count){return $null};$p=($v.Count-1)*$q;$lo=[int][Math]::Floor($p);$hi=[int][Math]::Ceiling($p);if($lo -eq $hi){return $v[$lo]};return $v[$lo]+($v[$hi]-$v[$lo])*($p-$lo)}
function StopOwned($p){if($p -and !$p.HasExited){Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue;$p.WaitForExit()}}
function WaitHttp([string]$u){$until=[DateTimeOffset]::UtcNow.AddSeconds(30);while([DateTimeOffset]::UtcNow -lt $until){try{$null=Invoke-RestMethod -Uri $u -TimeoutSec 2;return}catch{Start-Sleep -Milliseconds 200}};throw "health timeout: $u"}
function WriteConfig([string]$path,[string]$mode){$yaml=@"
server:
  listen: "127.0.0.1:$GatewayPort"
auth:
  api_keys: ["sk-routing-generalization-local-only"]
models:
  - name: "mock-routing"
    backend_model: "mock"
    max_context: 8192
    endpoints:
      - id: "A"
        url: "http://127.0.0.1:$APort"
        weight: 1
      - id: "B"
        url: "http://127.0.0.1:$BPort"
        weight: 1
logging:
  level: "info"
  access_log: true
routing:
  strategy: "$(if($mode -eq 'new'){'service_curve'}else{'weighted_cost'})"
  log_decisions: true
  service_curve:
    decode_load_mode: "$(if($mode -eq 'new'){'output_only'}else{'legacy'})"
    window_samples: 64
    window_ttl_ms: 60000
    min_samples: 8
    baseline_warmup_samples: 16
  prediction_guard:
    enabled: false
    mode: "shadow"
prefix:
  enabled: false
cache:
  enabled: false
  l3:
    enabled: false
metrics:
  enabled: true
collector:
  health_interval_ms: 250
  metrics_interval_ms: 250
  metrics_label_filters: ["model_name=mock"]
"@;Set-Content -LiteralPath $path -Value $yaml -Encoding utf8}
function StartMock([string]$id,[int]$port,[int]$base,[int]$tpot,[string]$batch,[int]$qknee,[int]$qslope,[string]$dir){$out=Join-Path $dir "$id.stdout.log";$err=Join-Path $dir "$id.stderr.log";$args=@('-addr',"127.0.0.1:$port",'-node-id',$id,'-model-name','mock','-base-latency-ms',"$base",'-tpot-ms',"$tpot",'-tokens-min','128','-tokens-max','128','-queue-threshold',"$qknee",'-queue-slope-ms',"$qslope",'-max-queue-delay-ms','1500','-max-inflight','200','-tpot-batch-profile',$batch,'-prefix-cache-capacity','0','-diagnostic-timings');$p=Start-Process -FilePath (Join-Path $Bin 'mock-backend.exe') -ArgumentList $args -PassThru -WindowStyle Hidden -RedirectStandardOutput $out -RedirectStandardError $err;$Owned.Add($p);WaitHttp "http://127.0.0.1:$port/health"}
function FreezeSourceMap{$files=@('internal/routing/servicecurve.go','internal/routing/scheduler.go','internal/routing/decode_load_projection.go','services/mock-backend/main.go','tools/loadgen/main.go','tools/loadgen/trace.go','cmd/gateway/main.go','go.mod','tools/prediction-diagnostic/run-routing-generalization.ps1','tools/prediction-diagnostic/generate-routing-scenarios.py');$m=[ordered]@{};foreach($f in $files){$m[$f]=Hash (Join-Path $Repo $f)};return $m}
if($Stage -eq 'Prepare'){
 if(Test-Path (Join-Path $Exp 'pre-run-freeze.json')){throw "Experiment is already frozen; refusing to overwrite: $Exp"};New-Item -ItemType Directory -Force -Path $Frozen,$Bin,(Join-Path $Raw 'route') | Out-Null
 $env:GOCACHE=Join-Path $Repo '.gocache-go127';$env:GOMODCACHE=Join-Path $Repo '..\tools\gopath\pkg\mod';$env:GOPATH=Join-Path $Repo '..\tools\gopath';$env:GOPROXY='off';$env:GOSUMDB='off';$env:GOTELEMETRY='off'
 foreach($b in @(@{name='gateway';pkg='./cmd/gateway'},@{name='mock-backend';pkg='./services/mock-backend'},@{name='loadgen';pkg='./tools/loadgen'})){& $Go build -o (Join-Path $Bin "$($b.name).exe") $b.pkg;if($LASTEXITCODE){throw "build failed: $($b.pkg)"}}
 foreach($mode in @('legacy','new')){WriteConfig (Join-Path $Frozen "$mode.yaml") $mode}
 $catalog=Join-Path $Frozen 'scenario-catalog.json';$python=(Get-Command python).Source;& $python (Join-Path $Repo 'tools/prediction-diagnostic/generate-routing-scenarios.py') --out $Frozen
 $traces=@()
 foreach($scene in @('burst-hotspot-recovery')){$seed=20261023;$rps=20;$count=480;$repeats=80;$file=Join-Path $Frozen "$scene.jsonl";& (Join-Path $Bin 'loadgen.exe') -trace-out $file -out-dir $Exp -rps $rps -duration '30s' -warmup '10s' -trace-count $count -trace-seed $seed -length-mix 'short:0.5:16,long:0.5:128' -length-order shuffled -repeat-ratio 0 -system-prompt-repeats $repeats -quiet;if($LASTEXITCODE){throw "trace failed: $scene"};$rows=@(Get-Content -LiteralPath $file|ForEach-Object{$_|ConvertFrom-Json});$measured=$rows|Where-Object{$_.warmup -ne $true};$i=0;foreach($row in $measured){if($i -lt 120){$t=10000+$i*1000.0/12}else{if($i -lt 360){$t=20000+($i-120)*1000.0/24}else{$t=30000+($i-360)*1000.0/12}};$row.at_ms=[int][Math]::Round($t);$i++};$rows|ForEach-Object{$_|ConvertTo-Json -Compress -Depth 12}|Set-Content -LiteralPath $file -Encoding utf8;$traces+=@{file=(Split-Path $file -Leaf);sha256=(Hash $file);rows=$rows.Count;measured=$count;seed=$seed;system_prompt_repeats=$repeats;arrival_rps=16;scene=$scene}}
 $bins=[ordered]@{};foreach($n in @('gateway','mock-backend','loadgen')){$bins[$n]=Hash (Join-Path $Bin "$n.exe")}
 $configHashes=[ordered]@{};foreach($n in @('legacy.yaml','new.yaml','scenario-catalog.json')){$configHashes[$n]=Hash (Join-Path $Frozen $n)}
 $freeze=[ordered]@{frozen_at_utc=[DateTimeOffset]::UtcNow.ToString('o');source_sha256=(FreezeSourceMap);binary_sha256=$bins;input_sha256=$configHashes;trace_design=$traces;matrix=@('burst-hotspot-recovery confirmatory repair: round_robin, legacy, new rep1; new, round_robin, legacy rep2');validity=@('480 measured rows; 200 warmup excluded','zero errors/incomplete; cache disabled','100% request-ID CSV/gateway/Mock-stage join','output mix identical','dispatch P95<=25ms and P99<=50ms','actual arrival within 1% planned rate','INVALID retained, never retried')}
 $freeze|ConvertTo-Json -Depth 12|Set-Content -LiteralPath (Join-Path $Exp 'pre-run-freeze.json') -Encoding utf8
 Write-Host "Frozen inputs: $Exp";return
}
if(!(Test-Path (Join-Path $Exp 'pre-run-freeze.json'))){throw 'Frozen experiment missing.'}
$f=Get-Content (Join-Path $Exp 'pre-run-freeze.json') -Raw|ConvertFrom-Json
foreach($e in $f.source_sha256.PSObject.Properties){if((Hash (Join-Path $Repo $e.Name)) -ne $e.Value){throw "source changed after freeze: $($e.Name)"}}
foreach($e in $f.binary_sha256.PSObject.Properties){if((Hash (Join-Path $Bin "$($e.Name).exe")) -ne $e.Value){throw "binary changed after freeze: $($e.Name)"}}
foreach($e in $f.input_sha256.PSObject.Properties){if((Hash (Join-Path $Frozen $e.Name)) -ne $e.Value){throw "frozen input changed: $($e.Name)"}}
foreach($trace in $f.trace_design){if((Hash (Join-Path $Frozen $trace.file)) -ne $trace.sha256){throw "trace changed after freeze: $($trace.file)"}}
$schedule=@();foreach($scene in @('burst-hotspot-recovery')){foreach($pair in @(@('round_robin','legacy','new'),@('new','round_robin','legacy'))){$rep=if($pair[0] -eq 'new'){2}else{1};foreach($policy in $pair){$schedule+=@{scene=$scene;policy=$policy;repeat=$rep}}}}
foreach($job in $schedule){$name="$($job.scene)-$($job.policy)-rep$($job.repeat)";$dir=Join-Path (Join-Path $Raw 'route') $name;if(Test-Path (Join-Path $dir 'run-validity.json')){throw "Existing run retained; refusing to replay: $name"};New-Item -ItemType Directory -Force -Path $dir|Out-Null;$reasons=[System.Collections.Generic.List[string]]::new();try{
 if($job.scene -eq 'heterogeneous-knee'){$a=@{base=120;tpot=8;batch='legacy';knee=16;slope=40};$b=@{base=170;tpot=10;batch='alternative-knee';knee=16;slope=40};$trace='heterogeneous-knee.jsonl';$expected=300;$warm=200;$rate=20}else{$a=@{base=120;tpot=8;batch='legacy';knee=8;slope=80};$b=@{base=160;tpot=10;batch='alternative-knee';knee=20;slope=30};$trace='burst-hotspot-recovery.jsonl';$expected=480;$warm=200;$rate=16}
 StartMock A $APort $a.base $a.tpot $a.batch $a.knee $a.slope $dir;StartMock B $BPort $b.base $b.tpot $b.batch $b.knee $b.slope $dir
 $gwOut=Join-Path $dir 'gateway.jsonl';$gwErr=Join-Path $dir 'gateway.err';$args=@('-config',(Join-Path $Frozen "$($job.policy -eq 'new' ? 'new' : 'legacy').yaml"));if($job.policy -eq 'round_robin'){$args+=@('-routing','round_robin')};$gw=Start-Process -FilePath (Join-Path $Bin 'gateway.exe') -ArgumentList $args -PassThru -WindowStyle Hidden -RedirectStandardOutput $gwOut -RedirectStandardError $gwErr;$Owned.Add($gw);WaitHttp "http://127.0.0.1:$GatewayPort/readyz"
 $csv=Join-Path $dir 'requests.csv';$loadOut=Join-Path $dir 'loadgen.out';$loadErr=Join-Path $dir 'loadgen.err';$loadArgs=@('-url',"http://127.0.0.1:$GatewayPort",'-key','sk-routing-generalization-local-only','-model','mock-routing','-concurrency','64','-trace',(Join-Path $Frozen $trace),'-trace-timeout','20m','-out-dir',$dir,'-csv',$csv,'-label',$name,'-quiet');$load=Start-Process -FilePath (Join-Path $Bin 'loadgen.exe') -ArgumentList $loadArgs -PassThru -WindowStyle Hidden -RedirectStandardOutput $loadOut -RedirectStandardError $loadErr;$Owned.Add($load);while(!$load.HasExited){Start-Sleep -Milliseconds 250;$load.Refresh()};$load.WaitForExit();if($load.ExitCode){$reasons.Add("loadgen_exit_$($load.ExitCode)")}
 $rows=@(Import-Csv $csv);$measured=@($rows|Where-Object{$_.warmup -ne 'true'});$gateway=@(JsonLog $gwOut|Where-Object{$_.msg -eq 'request'});$stages=@();foreach($id in @('A','B')){$stages+=@(JsonLog (Join-Path $dir "$id.stderr.log")|Where-Object{$_.event -eq 'mock_request_stages'})};if($measured.Count -ne $expected){$reasons.Add('measured_count_mismatch')};if(@($rows|Where-Object{$_.warmup -eq 'true'}).Count -ne $warm){$reasons.Add('warmup_count_mismatch')};if($gateway.Count -ne $rows.Count -or $stages.Count -ne $rows.Count){$reasons.Add('log_count_mismatch')}
 $csvIds=@{};foreach($r in $rows){$csvIds[$r.request_id]=1};$gateIds=@{};foreach($r in $gateway){$gateIds[$r.request_id]=1};$stageIds=@{};foreach($r in $stages){$stageIds[$r.request_id]=1};$joinMismatch=0;foreach($id in $csvIds.Keys){if(!$gateIds.ContainsKey($id) -or !$stageIds.ContainsKey($id)){$joinMismatch++}};if($joinMismatch -or $csvIds.Count -ne $gateIds.Count -or $csvIds.Count -ne $stageIds.Count){$reasons.Add("request_id_join_mismatch_$joinMismatch")};$stageMap=@{};foreach($r in $stages){$stageMap[$r.request_id]=$r};$routeMismatch=0;foreach($r in $rows){if($stageMap.ContainsKey($r.request_id) -and ($stageMap[$r.request_id].backend_id -ne $r.backend_id -or [int]$stageMap[$r.request_id].output_work_units -ne [int]$r.completion_tokens)){$routeMismatch++}};if($routeMismatch){$reasons.Add("backend_or_output_reconciliation_$routeMismatch")};$bad=@($measured|Where-Object{$_.status_code -ne '200' -or $_.error -or $_.in_flight -eq 'true' -or $_.cache_status -ne 'DISABLED'});if($bad.Count){$reasons.Add('measured_error_incomplete_or_cache_enabled')};$mix16=@($measured|Where-Object{[int]$_.completion_tokens -eq 16}).Count;$mix128=@($measured|Where-Object{[int]$_.completion_tokens -eq 128}).Count;if($mix16 -ne [int]($expected/2) -or $mix128 -ne [int]($expected/2)){$reasons.Add('output_mix_mismatch')};$lag=@($measured|ForEach-Object{[double]$_.dispatch_lag_ms});$p95=Quantile $lag .95;$p99=Quantile $lag .99;if($p95 -gt 25){$reasons.Add('dispatch_p95_over_25ms')};if($p99 -gt 50){$reasons.Add('dispatch_p99_over_50ms')};$ticks=@($measured|ForEach-Object{([DateTimeOffset]::Parse($_.started_at)).UtcTicks}|Sort-Object);$actual=if($ticks.Count -gt 1){($ticks.Count-1)/(($ticks[-1]-$ticks[0])/10000000.0)}else{0};if([Math]::Abs($actual-$rate)/$rate -gt .01){$reasons.Add('actual_arrival_rate_mismatch')};$validity=[ordered]@{run=$name;scene=$job.scene;policy=$job.policy;repeat=$job.repeat;valid=($reasons.Count -eq 0);invalid_reasons=@($reasons);measured=$measured.Count;warmup=($rows.Count-$measured.Count);gateway_rows=$gateway.Count;mock_stage_rows=$stages.Count;request_id_join_errors=$joinMismatch;route_output_errors=$routeMismatch;actual_arrival_rps=$actual;dispatch_p95_ms=$p95;dispatch_p99_ms=$p99;output_16=$mix16;output_128=$mix128};$validity|ConvertTo-Json -Depth 8|Set-Content -LiteralPath (Join-Path $dir 'run-validity.json') -Encoding utf8;Write-Host "[$name] $(if($validity.valid){'VALID'}else{'INVALID'}) n=$($measured.Count) rps=$([Math]::Round($actual,2)) dispatch=$([Math]::Round($p95,2))/$([Math]::Round($p99,2)) ms"
 }catch{$reasons.Add("runner_error:$($_.Exception.Message)");@{run=$name;valid=$false;invalid_reasons=@($reasons)}|ConvertTo-Json -Depth 6|Set-Content -LiteralPath (Join-Path $dir 'run-validity.json') -Encoding utf8;Write-Warning "[$name] retained INVALID: $($_.Exception.Message)"}finally{foreach($p in @($Owned)){StopOwned $p;$Owned.Remove($p)}}}
