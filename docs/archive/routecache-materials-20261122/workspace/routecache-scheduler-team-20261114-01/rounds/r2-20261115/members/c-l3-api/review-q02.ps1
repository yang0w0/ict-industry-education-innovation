param([Parameter(Mandatory=$true)][string]$RunRoot,[Parameter(Mandatory=$true)][string]$Version)
$ErrorActionPreference='Stop'
if($Version -notmatch '^0[2-9]$' -or -not [IO.Path]::IsPathRooted($RunRoot)){throw 'Require absolute RunRoot and fresh version02..09'}
$out=Join-Path $PSScriptRoot ('review-Q02-20261115-'+$Version)
if(Test-Path -LiteralPath $out){throw 'Review version exists; preserve history'}
New-Item -ItemType Directory -Path $out|Out-Null
function ReadEvents($path,$pattern){
    foreach($line in [IO.File]::ReadLines($path)){
        if($line -notmatch $pattern){continue}
        $start=$line.IndexOf('{');if($start -lt 0){throw "Missing JSON in $path"}
        $line.Substring($start)|ConvertFrom-Json
    }
}
$ledger=Get-Content -Raw -LiteralPath (Join-Path $RunRoot 'final-ledger.json')|ConvertFrom-Json
$reviews=@();$rows=@();$issues=@();$hashes=@()
foreach($arm in @('Q_TIMING_OFF','Q_TIMING_ON')){
    $enabled=$arm -eq 'Q_TIMING_ON';$access=@{};$stages=@{}
    foreach($r in (ReadEvents (Join-Path $RunRoot ($arm+'/gateway.log')) '"request_id"')){
        if($r.msg -eq 'request'){$access[[string]$r.request_id]=@($access[[string]$r.request_id])+@($r)}
    }
    foreach($node in @('mock-1','mock-2','mock-3','mock-4')){
        foreach($r in (ReadEvents (Join-Path $RunRoot ($arm+'/'+$node+'.log')) 'mock_request_stages')){
            $stages[[string]$r.request_id]=@($stages[[string]$r.request_id])+@($r)
        }
    }
    $armRows=@()
    foreach($request in @($ledger.$arm)){
        $rid=[string]$request.headers.'x-request-id';$g=@($access[$rid]|Where-Object{$null -ne $_});$m=@($stages[$rid]|Where-Object{$null -ne $_})
        if($g.Count -ne 1 -or $m.Count -ne 1){$issues+="$arm RID join count $rid";continue};$g=$g[0];$m=$m[0]
        $complete=$request.state -eq 'COMPLETE' -and $request.status -eq 200 -and $request.SSE.done -eq 1 -and $request.SSE.stop -eq 1 -and $request.SSE.units -eq 128 -and $g.status -eq 200 -and $g.backend_generation_complete -eq $true -and $g.cache_status -eq 'DISABLED' -and $g.stream -eq $true -and ($null -eq $g.terminal -or $g.terminal -eq '') -and ($null -eq $g.retries -or $g.retries -eq 0) -and $m.output_work_units -eq 128
        if(-not $complete){$issues+="$arm incomplete/ineligible $rid"}
        $wire=$request.SSE.diagnostic;$target=$null;$difference=$null;$prefill=$null
        if($enabled){
            $wireValid=$wire.contract -eq 'mock_decode_v1' -and $wire.generation_complete -eq $true -and $wire.output_work_units -eq 128 -and $wire.output_work_unit -eq 'mock_output_work_unit' -and $wire.decode_wall_ms -gt 0
            $target=[double]$wire.decode_wall_ms/[double]$wire.output_work_units;$difference=[double]$g.service_curve_tpot_ms-$target
            if(-not $wireValid -or $g.service_curve_tpot_valid -ne $true -or $g.service_curve_tpot_contract -ne 'completed_generation_v2' -or $g.service_curve_tpot_source -ne 'response.mock_diagnostic.decode_wall_ms' -or $g.service_curve_tpot_unit -ne 'ms/mock_output_work_unit' -or [Math]::Abs($difference) -gt 1e-12 -or $g.service_curve_output_units -ne 128 -or $g.service_curve_decode_ms -ne $wire.decode_wall_ms -or $g.stage_timing_valid -ne $true -or $g.estimated_prompt_tokens -le 0){$issues+="$arm target/unit/complete mismatch $rid"}
            $prefill=[double]$g.stage_prefill_ms/[double]$g.estimated_prompt_tokens
        }elseif($g.service_curve_tpot_valid -eq $true -or $null -ne $wire){$issues+="$arm unexpected target $rid"}
        $row=[pscustomobject]@{arm=$arm;request_id=$rid;backend=$g.backend_id;eligible_complete=$complete;origin_records=1;output_units=$request.SSE.units;wire_decode_ms=$wire.decode_wall_ms;D_div_N_ms=$target;gateway_target_ms=$g.service_curve_tpot_ms;difference_ms=$difference;unit=$g.service_curve_tpot_unit;valid=$g.service_curve_tpot_valid;prefill_ms=$g.stage_prefill_ms;prompt_estimate=$g.estimated_prompt_tokens;usage_prompt_tokens=$g.prompt_tokens;prefill_ms_per_estimated_token=$prefill}
        $armRows+=$row;$rows+=$row
    }
    $before=(Get-Content -Raw -LiteralPath (Join-Path $RunRoot ($arm+'/before.json'))|ConvertFrom-Json).gateway_debug_instances
    $after=(Get-Content -Raw -LiteralPath (Join-Path $RunRoot ($arm+'/after.json'))|ConvertFrom-Json).gateway_debug_instances
    $nodes=@(foreach($node in $after.instances){
        $b=$before.instances|Where-Object{$_.id -eq $node.id};$s=$node.signals;$samples=@($armRows|Where-Object{$_.backend -eq $node.id})
        if($b.signals.ewma_tpot_valid -eq $true -or $b.signals.prefill_valid -eq $true){$issues+="$arm initially valid receiver $($node.id)"}
        $tRange=$null;$pRange=$null
        if($enabled){
            $min=($samples|Measure-Object D_div_N_ms -Minimum).Minimum;$max=($samples|Measure-Object D_div_N_ms -Maximum).Maximum
            $pmin=($samples|Measure-Object prefill_ms_per_estimated_token -Minimum).Minimum;$pmax=($samples|Measure-Object prefill_ms_per_estimated_token -Maximum).Maximum
            $tRange=$s.ewma_tpot_ms -ge ($min-1e-12) -and $s.ewma_tpot_ms -le ($max+1e-12);$pRange=$s.prefill_ms_per_token -ge ($pmin-1e-12) -and $s.prefill_ms_per_token -le ($pmax+1e-12)
            if($s.ewma_tpot_valid -ne $true -or $s.prefill_valid -ne $true -or $s.sample_count -ne $samples.Count -or -not $tRange -or -not $pRange){$issues+="$arm receiver mismatch $($node.id)"}
        }elseif($s.ewma_tpot_valid -eq $true -or $s.prefill_valid -eq $true -or $s.sample_count -ne 0){$issues+="$arm invalid receiver became valid $($node.id)"}
        if($s.backend_tpot_valid -ne $false){$issues+="$arm collector unexpectedly qualified $($node.id)"}
        [ordered]@{id=$node.id;completed_origin_requests=$samples.Count;ewma_tpot_valid=$s.ewma_tpot_valid;ewma_tpot_ms=$s.ewma_tpot_ms;debug_decode_sample_count=$s.sample_count;prefill_valid=$s.prefill_valid;prefill_ms_per_estimated_token=$s.prefill_ms_per_token;EWMA_within_same_node_targets=$tRange;prefill_within_same_node_targets=$pRange;backend_collector_tpot_valid=$s.backend_tpot_valid}
    })
    if($armRows.Count -ne 32){$issues+="$arm request count $($armRows.Count)"}
    $reviews+=[ordered]@{arm=$arm;n=$armRows.Count;complete=@($armRows|Where-Object{$_.eligible_complete}).Count;valid_targets=@($armRows|Where-Object{$_.valid}).Count;nodes=$nodes;TPOT_cost_weight=$after.scheduler.weights.TPOT}
    foreach($name in @('gateway.log','before.json','after.json','mock-1.log','mock-2.log','mock-3.log','mock-4.log')){$relative=$arm+'/'+$name;$hashes+=[ordered]@{path=$relative;sha256=(Get-FileHash -LiteralPath (Join-Path $RunRoot $relative) -Algorithm SHA256).Hash.ToLowerInvariant()}}
}
$rows|Export-Csv -LiteralPath (Join-Path $out 'receiver-lineage.csv') -NoTypeInformation -Encoding utf8
$hashes+=[ordered]@{path='final-ledger.json';sha256=(Get-FileHash -LiteralPath (Join-Path $RunRoot 'final-ledger.json') -Algorithm SHA256).Hash.ToLowerInvariant()}
$result=[ordered]@{status=if($issues.Count -eq 0){'PASS_BOUNDED_M11_TO_M4_RECEIVER_REVIEW_ONLY'}else{'ISSUES_FOUND'};requests=$rows.Count;issues=$issues;arms=$reviews;method='Join existing wire ledger to actual gateway and one timestamp-prefixed Mock JSON stage per RID; D/N, units and completion gates; before/after validity/count and same-node numeric envelope. Prefill normalization uses estimated_prompt_tokens from M6/Decision, not backend usage prompt_tokens. No assumed EWMA update order/alpha.';limits=@('Not full EWMA recurrence proof or M7 accepted-training/cost readiness','C8 prefix32 per arm, no C128 performance claim','TPOT cost weight0, backend collector TPOT false','No new Go/native/HTTP; source and v01 unchanged','Next SCHED TTFT a02/a01 keeps original flags OFF');supersedes=@('../review-Q02-20261115-01/INVALID.json','../review-Q02-20261115-02/INVALID.json');sources=$hashes}
[IO.File]::WriteAllText((Join-Path $out 'summary.json'),($result|ConvertTo-Json -Depth 10)+"`n",(New-Object Text.UTF8Encoding($false)))
[ordered]@{status=$result.status;requests=$result.requests;issues=$issues;arms=$reviews}|ConvertTo-Json -Depth 7
