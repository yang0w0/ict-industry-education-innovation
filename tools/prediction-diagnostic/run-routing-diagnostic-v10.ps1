param([ValidateSet('Prepare','Smoke','Run')][string]$Stage='Prepare')
$ErrorActionPreference='Stop'
$Repo=(Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Name='MOCK-ROUTING-DIAGNOSTIC-20261002-v10'
$Exp=Join-Path (Join-Path $Repo 'experiments') $Name
$Hypothesis=Join-Path (Join-Path $Repo 'experiments') 'MOCK-ROUTING-DIAGNOSTIC-20261002-v10-HYPOTHESIS.md'
$Frozen=Join-Path $Exp 'frozen-inputs';$Bin=Join-Path $Exp 'bin';$Raw=Join-Path $Exp 'raw'
$Go=if($env:MAAS_GATEWAY_GO_BIN){$env:MAAS_GATEWAY_GO_BIN}else{Join-Path $Repo '..\tools\go127\bin\go.exe'}
$GatewayPort=18580;$APort=19501;$BPort=19502
$Owned=[System.Collections.Generic.List[System.Diagnostics.Process]]::new()
function Hash([string]$p){(Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLowerInvariant()}
function AssertPortFree([int]$port){$listeners=[Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners();if(@($listeners|Where-Object{$_.Port -eq $port}).Count){throw "port already occupied by a TCP listener: $port"}}
function AssertAllPortsFree{foreach($p in @($GatewayPort,$APort,$BPort)){AssertPortFree $p}}
function StopOwned($p){if($p -and !$p.HasExited){Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue;$p.WaitForExit()|Out-Null}}
function StopAllOwned{foreach($p in @($Owned)){StopOwned $p};$Owned.Clear()}
function JsonLog([string]$p){$a=@();foreach($line in (Get-Content -LiteralPath $p -ErrorAction SilentlyContinue)){$i=$line.IndexOf('{');if($i -ge 0){try{$a+=($line.Substring($i)|ConvertFrom-Json)}catch{}}};return $a}
function Quantile([double[]]$v,[double]$q){$v=@($v|Sort-Object);if(!$v.Count){return $null};$p=($v.Count-1)*$q;$lo=[int][Math]::Floor($p);$hi=[int][Math]::Ceiling($p);if($lo -eq $hi){return $v[$lo]};return $v[$lo]+($v[$hi]-$v[$lo])*($p-$lo)}
function WriteConfig([string]$path,[string]$policy,[string]$decodeMode,[string]$queueMode='legacy'){$strategy=if($policy -like 'service_curve_*'){'service_curve'}else{'weighted_cost'};$yaml=@"
server:
  listen: "127.0.0.1:$GatewayPort"
auth:
  api_keys: ["sk-routing-diagnostic-local-only"]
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
  strategy: "$strategy"
  log_decisions: true
  service_curve:
    decode_load_mode: "$decodeMode"
    ttft_queue_mode: "$queueMode"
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
function PolicyConfig([string]$policy){switch($policy){'round_robin'{return 'round_robin.yaml'}'weighted_cost'{return 'weighted_cost.yaml'}'service_curve_output_only'{return 'service_curve_output_only.yaml'}'service_curve_queue_observed'{return 'service_curve_queue_observed.yaml'}default{throw "unknown policy: $policy"}}}
function StartMock([string]$id,[int]$port,[int]$base,[int]$tpot,[string]$batch,[int]$qknee,[int]$qslope,[string]$dir){$out=Join-Path $dir "$id.stdout.log";$err=Join-Path $dir "$id.stderr.log";$a=@('-addr',"127.0.0.1:$port",'-node-id',$id,'-model-name','mock','-base-latency-ms',"$base",'-tpot-ms',"$tpot",'-tokens-min','128','-tokens-max','128','-queue-threshold',"$qknee",'-queue-slope-ms',"$qslope",'-max-queue-delay-ms','1500','-max-inflight','200','-tpot-batch-profile',$batch,'-prefix-cache-capacity','0','-diagnostic-timings','-stage-timing-header');$p=Start-Process -FilePath (Join-Path $Bin 'mock-backend.exe') -ArgumentList $a -PassThru -WindowStyle Hidden -RedirectStandardOutput $out -RedirectStandardError $err;$Owned.Add($p);$until=[DateTimeOffset]::UtcNow.AddSeconds(30);while([DateTimeOffset]::UtcNow -lt $until){if($p.HasExited){throw "mock $id exited $($p.ExitCode); see $err"};try{$h=Invoke-WebRequest -Uri "http://127.0.0.1:$port/health" -TimeoutSec 2;if($h.StatusCode -eq 200){$s=Invoke-RestMethod -Uri "http://127.0.0.1:$port/admin/status" -TimeoutSec 2;if($s.model_name -ne 'mock'){throw "mock $id ready response model_name mismatch"};return}}catch{if($_.Exception.Message -like '*model_name mismatch*'){throw}};Start-Sleep -Milliseconds 200};throw "mock readiness timeout: $id port $port"}
function StartGateway([string]$policy,[string]$dir){AssertPortFree $GatewayPort;$out=Join-Path $dir 'gateway.jsonl';$err=Join-Path $dir 'gateway.err';$a=@('-config',(Join-Path $Frozen (PolicyConfig $policy)));if($policy -eq 'round_robin'){$a+=@('-routing','round_robin')};$p=Start-Process -FilePath (Join-Path $Bin 'gateway.exe') -ArgumentList $a -PassThru -WindowStyle Hidden -RedirectStandardOutput $out -RedirectStandardError $err;$Owned.Add($p);$until=[DateTimeOffset]::UtcNow.AddSeconds(30);while([DateTimeOffset]::UtcNow -lt $until){if($p.HasExited){throw "gateway exited $($p.ExitCode); see $err"};try{$r=Invoke-WebRequest -Uri "http://127.0.0.1:$GatewayPort/readyz" -TimeoutSec 2;if($r.StatusCode -eq 200){return}}catch{};Start-Sleep -Milliseconds 200};throw 'gateway readiness timeout'}
function SmokeRequest([string]$policy,[string]$dir){$before=0;foreach($id in @('A','B')){$before+=@(JsonLog (Join-Path $dir "$id.stderr.log")|Where-Object{$_.event -eq 'mock_request_stages'}).Count};$payload=@{model='mock-routing';messages=@(@{role='user';content='Return a short diagnostic response.'});max_tokens=16;stream=$false}|ConvertTo-Json -Depth 5;$r=Invoke-WebRequest -Uri "http://127.0.0.1:$GatewayPort/v1/chat/completions" -Method Post -Headers @{Authorization='Bearer sk-routing-diagnostic-local-only';'X-Tenant-Id'='route-diagnostic'} -ContentType 'application/json' -Body $payload -TimeoutSec 30;if($r.StatusCode -ne 200){throw "$policy smoke HTTP $($r.StatusCode)"};$body=$r.Content|ConvertFrom-Json;if([int]$body.usage.completion_tokens -ne 16){throw "$policy smoke output mismatch: $($body.usage.completion_tokens)"};$until=[DateTimeOffset]::UtcNow.AddSeconds(5);$stages=@();while(!$stages.Count -and [DateTimeOffset]::UtcNow -lt $until){foreach($id in @('A','B')){$stages+=@(JsonLog (Join-Path $dir "$id.stderr.log")|Where-Object{$_.event -eq 'mock_request_stages' -and $_.status -notin @('failed','cancelled','incomplete') -and [int]$_.output_work_units -eq 16})};if($stages.Count -le $before){$stages=@();Start-Sleep -Milliseconds 100}};if($stages.Count -le $before){throw "$policy smoke returned 200 but did not add a successful 16-unit Mock stage"};$gatewayPath=Join-Path (Join-Path $dir $policy) 'gateway.jsonl';$gatewayRows=@(JsonLog $gatewayPath|Where-Object{$_.msg -eq 'request' -and $_.stage_timing_valid -eq $true});if(!$gatewayRows.Count){throw "$policy smoke returned 200 but gateway did not validate the post-selection stage header"};$row=$gatewayRows[-1];if($null -eq $row.stage_queue_wait_ms -or $null -eq $row.stage_prefill_ms){throw "$policy smoke stage header missing queue/prefill milliseconds"};return [ordered]@{policy=$policy;http_status=$r.StatusCode;completion_tokens=$body.usage.completion_tokens;mock_stage_rows=($stages.Count-$before);stage_timing_valid=$row.stage_timing_valid;stage_queue_wait_ms=$row.stage_queue_wait_ms;stage_prefill_ms=$row.stage_prefill_ms;backend_id=$stages[-1].backend_id}}
function SourceMap{$files=@('tools/loadgen/trace.go','tools/loadgen/main.go','internal/api/server.go','internal/config/config.go','internal/routing/servicecurve.go','internal/routing/scheduler.go','internal/routing/decode_load_projection.go','services/mock-backend/main.go','cmd/gateway/main.go','go.mod','tools/prediction-diagnostic/run-routing-diagnostic-v10.ps1');$m=[ordered]@{};foreach($f in $files){$m[$f]=Hash (Join-Path $Repo $f)};return $m}
function BuildTrace([string]$name,[int]$seed,[int]$count,[int]$systemRepeats,[string]$scene){$path=Join-Path $Frozen "$name.jsonl";$rps=if($scene -eq 'low-load'){5}else{20};$duration=[int][Math]::Ceiling($count/$rps);$warmup=[int][Math]::Ceiling(200/$rps);$traceLog=Join-Path $Raw "$name-generation.log";& (Join-Path $Bin 'loadgen.exe') -trace-out $path -out-dir $Exp -rps $rps -duration "$($duration)s" -warmup "$($warmup)s" -trace-count $count -trace-seed $seed -length-mix 'short:0.5:16,long:0.5:128' -length-order shuffled -repeat-ratio 0 -system-prompt-repeats $systemRepeats -quiet *> $traceLog;if($LASTEXITCODE){throw "trace generation failed: $name; see $traceLog"};$rows=@(Get-Content -LiteralPath $path|ForEach-Object{$_|ConvertFrom-Json});$measured=@($rows|Where-Object{$_.warmup -ne $true});if($measured.Count -ne $count){throw "trace count mismatch: $name"};if($scene -eq 'hotspot-burst-recovery'){$i=0;foreach($row in $measured){$cycle=[Math]::Floor($i/480);$j=$i%480;if($j -lt 120){$t=10000+$cycle*30000+$j*1000.0/12}elseif($j -lt 360){$t=20000+$cycle*30000+($j-120)*1000.0/24}else{$t=30000+$cycle*30000+($j-360)*1000.0/12};$row.at_ms=[int][Math]::Round($t);$i++}};$rows|ForEach-Object{$_|ConvertTo-Json -Compress -Depth 12}|Set-Content -LiteralPath $path -Encoding utf8;$profile=if($scene -eq 'hotspot-burst-recovery'){'12/24/12 req/s in 10/10/10 s phases; repeated unchanged'}else{"constant $rps req/s"};return [ordered]@{file=(Split-Path $path -Leaf);sha256=(Hash $path);seed=$seed;rows=$rows.Count;measured=$count;warmup=($rows.Count-$count);scene=$scene;arrival_profile=$profile;output_mix='50% max_tokens=16; 50% max_tokens=128';system_prompt_repeats=$systemRepeats}}
if($Stage -eq 'Prepare'){
 if(Test-Path $Exp){throw "Refusing to overwrite any existing experiment directory: $Exp"}
 New-Item -ItemType Directory -Force -Path $Frozen,$Bin,(Join-Path $Raw 'smoke'),(Join-Path $Raw 'route')|Out-Null
 $env:GOCACHE=Join-Path $Repo '.gocache-go127';$env:GOMODCACHE=Join-Path $Repo '..\tools\gopath\pkg\mod';$env:GOPATH=Join-Path $Repo '..\tools\gopath';$env:GOPROXY='off';$env:GOSUMDB='off';$env:GOTELEMETRY='off'
 foreach($b in @(@{name='gateway';pkg='./cmd/gateway'},@{name='mock-backend';pkg='./services/mock-backend'},@{name='loadgen';pkg='./tools/loadgen'})){& $Go build -o (Join-Path $Bin "$($b.name).exe") $b.pkg;if($LASTEXITCODE){throw "build failed: $($b.pkg)"}}
 WriteConfig (Join-Path $Frozen 'round_robin.yaml') 'round_robin' 'legacy';WriteConfig (Join-Path $Frozen 'weighted_cost.yaml') 'weighted_cost' 'legacy';WriteConfig (Join-Path $Frozen 'service_curve_output_only.yaml') 'service_curve_output_only' 'output_only' 'legacy';WriteConfig (Join-Path $Frozen 'service_curve_queue_observed.yaml') 'service_curve_queue_observed' 'output_only' 'observed'
 if(!(Test-Path $Hypothesis)){throw "Frozen repair hypothesis is missing: $Hypothesis"};Copy-Item -LiteralPath $Hypothesis -Destination (Join-Path $Exp 'FROZEN-REPAIR-HYPOTHESIS.md')
 $knee=BuildTrace 'heterogeneous-knee' 20261123 3000 20 'heterogeneous-knee';$burst=BuildTrace 'hotspot-burst-recovery' 20261124 2880 80 'hotspot-burst-recovery';$low=BuildTrace 'low-load' 20261125 1200 40 'low-load';$scenes=@($knee,$burst,$low)
 $schedule=@();foreach($scene in $scenes){foreach($repeat in @(1,2,3)){foreach($policy in @('round_robin','weighted_cost','service_curve_output_only','service_curve_queue_observed')){$schedule+=@{scene=$scene.scene;policy=$policy;repeat=$repeat}}}};$schedule=@($schedule|ForEach-Object{[ordered]@{scene=$_.scene;policy=$_.policy;repeat=$_.repeat}})
 $bins=[ordered]@{};foreach($n in @('gateway','mock-backend','loadgen')){$bins[$n]=Hash (Join-Path $Bin "$n.exe")};$configs=[ordered]@{};foreach($n in @('round_robin.yaml','weighted_cost.yaml','service_curve_output_only.yaml','service_curve_queue_observed.yaml')){$configs[$n]=Hash (Join-Path $Frozen $n)}
 $freeze=[ordered]@{experiment_version='routing-diagnostic-v10';frozen_at_utc=[DateTimeOffset]::UtcNow.ToString('o');repair_hypothesis_sha256=(Hash $Hypothesis);source_sha256=(SourceMap);binary_sha256=$bins;config_sha256=$configs;traces=$scenes;matrix=$schedule;registered_runs=$schedule.Count;stop_rule='Run exactly the 36 registered runs once in listed order. Retain INVALID. Stop at the first INVALID or runner integrity failure; never repeat to select a better result.';validity=@('3000 heterogeneous, 2880 burst, 1200 low-load measured requests per run; 200 warmups','zero failed, rejected, or incomplete measured requests; cache disabled','100% unique request_id join among loadgen, gateway access log, and Mock stage','exact frozen output composition and trace timing profile','dispatch P95<=25ms and P99<=50ms; actual rate within 1% of plan per scene')}
 $freeze|ConvertTo-Json -Depth 16|Set-Content -LiteralPath (Join-Path $Exp 'pre-run-freeze.json') -Encoding utf8;Write-Host "Frozen $($freeze.experiment_version) experiment: $Exp";return
}
if(!(Test-Path (Join-Path $Exp 'pre-run-freeze.json'))){throw 'Frozen v4 experiment missing; run Prepare first.'}
$freeze=Get-Content (Join-Path $Exp 'pre-run-freeze.json') -Raw|ConvertFrom-Json
if((Hash (Join-Path $Exp 'FROZEN-REPAIR-HYPOTHESIS.md')) -ne $freeze.repair_hypothesis_sha256){throw 'Frozen repair hypothesis changed after Prepare.'}
foreach($e in $freeze.source_sha256.PSObject.Properties){if((Hash (Join-Path $Repo $e.Name)) -ne $e.Value){throw "source changed after freeze: $($e.Name)"}}
foreach($e in $freeze.binary_sha256.PSObject.Properties){if((Hash (Join-Path $Bin "$($e.Name).exe")) -ne $e.Value){throw "binary changed after freeze: $($e.Name)"}}
foreach($e in $freeze.config_sha256.PSObject.Properties){if((Hash (Join-Path $Frozen $e.Name)) -ne $e.Value){throw "config changed after freeze: $($e.Name)"}}
foreach($t in $freeze.traces){if((Hash (Join-Path $Frozen $t.file)) -ne $t.sha256){throw "trace changed after freeze: $($t.file)"}}
if($Stage -eq 'Smoke'){
 if(Test-Path (Join-Path $Exp 'smoke-complete.json')){throw 'Smoke evidence already exists; refusing to overwrite.'};AssertAllPortsFree
 $smokeRoot=Join-Path $Raw 'smoke';StartMock A $APort 120 8 legacy 16 40 $smokeRoot;StartMock B $BPort 170 10 alternative-knee 16 40 $smokeRoot;$results=@()
 try{foreach($policy in @('round_robin','weighted_cost','service_curve_output_only','service_curve_queue_observed')){$d=Join-Path $smokeRoot $policy;New-Item -ItemType Directory -Path $d|Out-Null;StartGateway $policy $d;$results+=SmokeRequest $policy $smokeRoot;StopOwned $Owned[-1];$Owned.RemoveAt($Owned.Count-1)}}finally{StopAllOwned}
 $out=[ordered]@{completed_at_utc=[DateTimeOffset]::UtcNow.ToString('o');experiment_version='routing-diagnostic-v10';results=$results};$out|ConvertTo-Json -Depth 8|Set-Content -LiteralPath (Join-Path $Exp 'smoke-complete.json') -Encoding utf8;Write-Host 'All four configurations completed real HTTP Mock generation and stage-header validation.';return
}
if(!(Test-Path (Join-Path $Exp 'smoke-complete.json'))){throw 'Run refused: successful four-policy HTTP generation Smoke is required.'}
$runIndex=0
foreach($job in $freeze.matrix){$runIndex++;$name="$($job.scene)-$($job.policy)-rep$($job.repeat)";$dir=Join-Path (Join-Path $Raw 'route') $name;if(Test-Path $dir){throw "Existing run directory retained; refusing overwrite/replay: $name"};New-Item -ItemType Directory -Path $dir|Out-Null;$reasons=[System.Collections.Generic.List[string]]::new()
 try{
  AssertAllPortsFree
  if($job.scene -eq 'heterogeneous-knee'){$a=@{base=120;tpot=8;batch='legacy';knee=16;slope=40};$b=@{base=170;tpot=10;batch='alternative-knee';knee=16;slope=40};$trace='heterogeneous-knee.jsonl';$expected=[int](($freeze.traces|Where-Object{$_.scene -eq $job.scene}).measured);$rate=20}elseif($job.scene -eq 'low-load'){$a=@{base=120;tpot=8;batch='legacy';knee=16;slope=40};$b=@{base=170;tpot=10;batch='alternative-knee';knee=16;slope=40};$trace='low-load.jsonl';$expected=[int](($freeze.traces|Where-Object{$_.scene -eq $job.scene}).measured);$rate=5}else{$a=@{base=120;tpot=8;batch='legacy';knee=8;slope=80};$b=@{base=160;tpot=10;batch='alternative-knee';knee=20;slope=30};$trace='hotspot-burst-recovery.jsonl';$expected=[int](($freeze.traces|Where-Object{$_.scene -eq $job.scene}).measured);$rate=16}
  StartMock A $APort $a.base $a.tpot $a.batch $a.knee $a.slope $dir;StartMock B $BPort $b.base $b.tpot $b.batch $b.knee $b.slope $dir;StartGateway $job.policy $dir
  $csv=Join-Path $dir 'requests.csv';$lo=Join-Path $dir 'loadgen.out';$le=Join-Path $dir 'loadgen.err';$args=@('-url',"http://127.0.0.1:$GatewayPort",'-key','sk-routing-diagnostic-local-only','-model','mock-routing','-concurrency','256','-trace',(Join-Path $Frozen $trace),'-trace-timeout','20m','-out-dir',$dir,'-csv',$csv,'-label',$name,'-quiet');$load=Start-Process -FilePath (Join-Path $Bin 'loadgen.exe') -ArgumentList $args -PassThru -WindowStyle Hidden -RedirectStandardOutput $lo -RedirectStandardError $le;$Owned.Add($load);while(!$load.HasExited){Start-Sleep -Milliseconds 300;$load.Refresh()};$load.WaitForExit();if($load.ExitCode){$reasons.Add("loadgen_exit_$($load.ExitCode)")}
  $rows=@(Import-Csv $csv);$measured=@($rows|Where-Object{$_.warmup -ne 'true'});$gateway=@(JsonLog (Join-Path $dir 'gateway.jsonl')|Where-Object{$_.msg -eq 'request'});$stages=@();foreach($id in @('A','B')){$stages+=@(JsonLog (Join-Path $dir "$id.stderr.log")|Where-Object{$_.event -eq 'mock_request_stages'})};if($measured.Count -ne $expected){$reasons.Add('measured_count_mismatch')};if($gateway.Count -ne $rows.Count -or $stages.Count -ne $rows.Count){$reasons.Add('log_count_mismatch')}
  $csvIds=@{};$dup=0;foreach($r in $rows){if($csvIds.ContainsKey($r.request_id)){$dup++};$csvIds[$r.request_id]=1};$gateIds=@{};foreach($r in $gateway){if($gateIds.ContainsKey($r.request_id)){$dup++};$gateIds[$r.request_id]=1};$stageIds=@{};foreach($r in $stages){if($stageIds.ContainsKey($r.request_id)){$dup++};$stageIds[$r.request_id]=1};$joinMismatch=0;foreach($id in $csvIds.Keys){if(!$gateIds.ContainsKey($id) -or !$stageIds.ContainsKey($id)){$joinMismatch++}};foreach($id in $gateIds.Keys){if(!$csvIds.ContainsKey($id)){$joinMismatch++}};foreach($id in $stageIds.Keys){if(!$csvIds.ContainsKey($id)){$joinMismatch++}};if($joinMismatch -or $dup -or $csvIds.Count -ne $gateIds.Count -or $csvIds.Count -ne $stageIds.Count){$reasons.Add("request_id_join_or_duplicate_mismatch_$joinMismatch`_$dup")}
  $bad=@($measured|Where-Object{$_.status_code -ne '200' -or $_.error -or $_.in_flight -eq 'true' -or $_.cache_status -ne 'DISABLED'});if($bad.Count){$reasons.Add("measured_error_incomplete_or_cache_$($bad.Count)")};$mix16=@($measured|Where-Object{[int]$_.completion_tokens -eq 16}).Count;$mix128=@($measured|Where-Object{[int]$_.completion_tokens -eq 128}).Count;if($mix16 -ne [int]($expected/2) -or $mix128 -ne [int]($expected/2)){$reasons.Add('output_mix_mismatch')}
  $lag=@($measured|ForEach-Object{[double]$_.dispatch_lag_ms});$p95=Quantile $lag .95;$p99=Quantile $lag .99;if($p95 -gt 25){$reasons.Add('dispatch_p95_over_25ms')};if($p99 -gt 50){$reasons.Add('dispatch_p99_over_50ms')};$ticks=@($measured|ForEach-Object{([DateTimeOffset]::Parse($_.started_at)).UtcTicks}|Sort-Object);$actual=if($ticks.Count -gt 1){($ticks.Count-1)/(($ticks[-1]-$ticks[0])/10000000.0)}else{0};if([Math]::Abs($actual-$rate)/$rate -gt .01){$reasons.Add('actual_arrival_rate_mismatch')}
  $shortByBackend=@{};$longByBackend=@{};foreach($backend in @('A','B')){$shortN=@($stages|Where-Object{$_.backend_id -eq $backend -and [int]$_.output_work_units -eq 16}).Count;$longN=@($stages|Where-Object{$_.backend_id -eq $backend -and [int]$_.output_work_units -eq 128}).Count;$shortByBackend[$backend]=$shortN;$longByBackend[$backend]=$longN};if($job.scene -in @('hotspot-burst-recovery','low-load')){$floor=[int][Math]::Ceiling(($expected/2)*.05);if($shortByBackend.A -lt $floor -or $shortByBackend.B -lt $floor -or $longByBackend.A -lt $floor -or $longByBackend.B -lt $floor){$reasons.Add('healthy_backend_below_5pct_output_tier_fairness_floor')}}
  $v=[ordered]@{run_index=$runIndex;run=$name;scene=$job.scene;policy=$job.policy;repeat=$job.repeat;valid=($reasons.Count -eq 0);invalid_reasons=@($reasons);measured=$measured.Count;warmup=($rows.Count-$measured.Count);failed=@($measured|Where-Object{$_.status_code -ne '200' -or $_.error}).Count;incomplete=@($measured|Where-Object{$_.in_flight -eq 'true'}).Count;gateway_rows=$gateway.Count;mock_stage_rows=$stages.Count;request_id_join_errors=$joinMismatch;request_id_duplicates=$dup;actual_arrival_rps=$actual;dispatch_p95_ms=$p95;dispatch_p99_ms=$p99;output_16=$mix16;output_128=$mix128;backend_short_counts=$shortByBackend;backend_long_counts=$longByBackend};$v|ConvertTo-Json -Depth 8|Set-Content -LiteralPath (Join-Path $dir 'run-validity.json') -Encoding utf8;Write-Host "[$runIndex/$($freeze.registered_runs)] $name $(if($v.valid){'VALID'}else{'INVALID'}) n=$($v.measured) rps=$([Math]::Round($actual,2)) dispatch=$([Math]::Round($p95,2))/$([Math]::Round($p99,2))"
 }catch{$reasons.Add("runner_error:$($_.Exception.Message)");@{run_index=$runIndex;run=$name;valid=$false;invalid_reasons=@($reasons)}|ConvertTo-Json -Depth 8|Set-Content -LiteralPath (Join-Path $dir 'run-validity.json') -Encoding utf8;Write-Warning "[$name] retained INVALID: $($_.Exception.Message)"}finally{StopAllOwned};if(!(Get-Content (Join-Path $dir 'run-validity.json') -Raw|ConvertFrom-Json).valid){break}
}
