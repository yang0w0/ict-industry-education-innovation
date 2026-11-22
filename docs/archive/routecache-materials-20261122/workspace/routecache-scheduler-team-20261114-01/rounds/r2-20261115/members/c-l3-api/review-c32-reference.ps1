param([Parameter(Mandatory=$true)][string]$EvidenceRoot)
$ErrorActionPreference='Stop'
if(-not [IO.Path]::IsPathRooted($EvidenceRoot)){throw 'EvidenceRoot must be absolute'}
$outputRoot=Join-Path $PSScriptRoot 'analysis-c32-20261115-01'
if(Test-Path -LiteralPath $outputRoot){throw 'Evidence output exists; preserve history'}
New-Item -ItemType Directory -Path $outputRoot | Out-Null
function NSMS($n){if($null -eq $n){return $null};return [double]$n/1e6}
function Q($v){
    $s=@($v|Where-Object{$null -ne $_}|Sort-Object)
    if($s.Count -eq 0){return [ordered]@{n=0;mean=$null;p50=$null;p95=$null;p99=$null;min=$null;max=$null}}
    return [ordered]@{n=$s.Count;mean=($s|Measure-Object -Average).Average;p50=$s[[Math]::Ceiling(.5*$s.Count)-1];p95=$s[[Math]::Ceiling(.95*$s.Count)-1];p99=$s[[Math]::Ceiling(.99*$s.Count)-1];min=$s[0];max=$s[-1]}
}
$run=Join-Path $EvidenceRoot 'runs/P_M8_serial'
$requests=@(Get-Content -Raw -LiteralPath (Join-Path $run 'requests-audited.json')|ConvertFrom-Json)
$access=@{}
foreach($line in [IO.File]::ReadLines((Join-Path $run 'gateway.log'))){
    if($line -notmatch '"gateway_observation"'){continue}
    $r=$line|ConvertFrom-Json
    $access[[string]$r.request_id]=$r
}
$rows=@(foreach($request in ($requests|Sort-Object sequence)){
    $r=$access[[string]$request.request_id];$o=$r.gateway_observation;$p=$r.phase_segments;$s=$r.semantic_observation
    $attempts=if($null -eq $o){@()}else{@($o.attempts)}
    $visible=NSMS $o.upstream_first_visible.elapsed_ns
    $phaseSum=$null;$coverageError=$null
    if($null -ne $visible){
        $phaseSum=0.0
        foreach($name in @('gateway_auth_ms','gateway_parse_ms','cache_exact_ms','cache_semantic_ms','queue_wait_ms','dispatch_ms','retry_ms','upstream_headers_ms','first_token_ms')){
            if($null -ne $p.$name){$phaseSum += [double]$p.$name}
        }
        $coverageError=$phaseSum-$visible
    }
    $row=[ordered]@{request_id=$request.request_id;session_id=$request.session_id;sequence=$request.sequence;cohort=$request.cohort;success=$request.success;cached=$request.cached;access_matched=($null -ne $r)
        client_ttft_ms=$request.ttft_ms;semantic_reason=$r.semantic_reason;query_phase_ms=$p.cache_semantic_ms
        adapter_calls=$attempts.Count;dispatch_ms=if($attempts.Count -gt 0){NSMS $attempts[0].adapter_dispatch.elapsed_ns}else{$null}
        dispatch_to_headers_marker_ms=$p.upstream_headers_ms;headers_marker_to_parsed_content_ms=$p.first_token_ms
        actual_Do_return_point_ms=$null;actual_source_content_read_point_ms=$null
        parsed_content_ms=$visible;visible_flush_return_ms=(NSMS $o.downstream_first_visible_flush_return.elapsed_ns)
        terminal_ms=(NSMS $o.response_terminal.elapsed_ns);finalize_ms=(NSMS $o.handler_finalize.elapsed_ns)
        phase_sum_ms=$phaseSum;phase_sum_minus_visible_ms=$coverageError
        mock_queue_ms=$request.stage.queue_wall_ms;mock_prefill_ms=$request.stage.prefill_wall_ms;mock_status=$request.stage.status
        admission_site=$s.admission.site;admission_subgate=$s.admission.subgate;admission_wait_ms=(NSMS $s.admission.wait_ns)}
    foreach($dep in @('embedding','vector','rerank')){
        $part=$s.$dep
        $row[$dep+'_mode']=$part.mode;$row[$dep+'_status']=$part.status
        foreach($field in @('caller_ns','gate_wait_ns','shared_wait_ns','work_ns')){$row[$dep+'_'+$field.Replace('_ns','_ms')]=NSMS $part.$field}
        $row[$dep+'_rpc_started']=$part.rpc_started;$row[$dep+'_rpc_done']=$part.rpc_done
    }
    [pscustomobject]$row
})
if(@($rows|Where-Object{-not $_.access_matched}).Count -ne 0){throw 'Unmatched business access rows'}
$rows|Export-Csv -LiteralPath (Join-Path $outputRoot 'same-request-ledger.csv') -NoTypeInformation -Encoding utf8
$origin=@($rows|Where-Object{-not $_.cached});$cached=@($rows|Where-Object{$_.cached})
$tail=@($rows|Sort-Object client_ttft_ms -Descending|Select-Object -First ([Math]::Ceiling($rows.Count*.01)))
$tail|Export-Csv -LiteralPath (Join-Path $outputRoot 'all-business-tail-1pct.csv') -NoTypeInformation -Encoding utf8
$rerank=@($rows|Where-Object{$null -ne $_.rerank_caller_ms})
$pairedRerank=@($rerank|Where-Object{$null -ne $_.rerank_shared_wait_ms})
$modes=@(foreach($group in ($rerank|Group-Object rerank_mode)){
    [ordered]@{mode=$group.Name;n=$group.Count;caller_ms=(Q @($group.Group.rerank_caller_ms));gate_wait_ms=(Q @($group.Group.rerank_gate_wait_ms));shared_select_wait_ms=(Q @($group.Group.rerank_shared_wait_ms));worker_envelope_ms=(Q @($group.Group.rerank_work_ms))}
})
$primary=Get-Content -Raw -LiteralPath (Join-Path $EvidenceRoot 'summary.json')|ConvertFrom-Json
$primarySerial=$primary.arms|Where-Object{$_.name -eq 'M8_serial'}
$staged=@(Get-Content -Raw -LiteralPath (Join-Path $EvidenceRoot 'runs/M8_semantic/requests-audited.json')|ConvertFrom-Json)
$hitCosts=@(foreach($r in ($staged|Where-Object{$_.cached})){
    [pscustomobject]@{request_id=$r.request_id;session_id=$r.session_id;backend=$r.backend;source_started=($null -ne $r.stage);status=$r.stage.status;mock_queue_ms=$r.stage.queue_wall_ms;mock_prefill_ms=$r.stage.prefill_wall_ms;mock_generation_end_ms=$r.stage.generation_done_elapsed_ms;mock_output_units=$r.stage.output_work_units;gateway_cancel_Do_close_release_points='UNKNOWN';remote_stop_ACK='UNKNOWN'}
})
$hitCosts|Export-Csv -LiteralPath (Join-Path $outputRoot 'staged-HIT-background-cost.csv') -NoTypeInformation -Encoding utf8
$sourcePaths=@('runs/P_M8_serial/requests-audited.json','runs/P_M8_serial/gateway.log','runs/P_M8_serial/processes.json','runs/M8_semantic/requests-audited.json','summary.json')
$hashes=@(foreach($relative in $sourcePaths){[ordered]@{path=$relative;sha256=(Get-FileHash -LiteralPath (Join-Path $EvidenceRoot $relative) -Algorithm SHA256).Hash.ToLowerInvariant()}})
$summary=[ordered]@{
    status='OFFLINE_REFERENCE_SAME_REQUEST_MECHANISM_REVIEW'
    cohort=[ordered]@{diagnostic='P_M8_serial';n=$rows.Count;matched_access=$rows.Count;origin=$origin.Count;cached=$cached.Count;primary_M8_serial_n=$primarySerial.requests;primary_M8_serial_HIT=$primarySerial.cache_paths.'HIT/L3';warning='Independent diagnostic run, not the primary979 rows despite equal count; do not substitute diagnostic quantiles for primary +55.773632% result'}
    serial_barrier=[ordered]@{all_query_ms=(Q @($rows.query_phase_ms));origin_query_ms=(Q @($origin.query_phase_ms));origin_dispatch_ms=(Q @($origin.dispatch_ms));query_not_after_dispatch_count=@($origin|Where-Object{$_.query_phase_ms -le $_.dispatch_ms}).Count
        one_actual_adapter_call=@($origin|Where-Object{$_.adapter_calls -eq 1}).Count;cached_adapter_calls=($cached|Measure-Object adapter_calls -Sum).Sum
        origin_mock_queue_ms=(Q @($origin.mock_queue_ms));same_gateway_phase_sum_error_ms=(Q @($origin.phase_sum_minus_visible_ms))
        dispatch_to_existing_headers_marker_ms=(Q @($origin.dispatch_to_headers_marker_ms));headers_marker_to_handler_visible_ms=(Q @($origin.headers_marker_to_parsed_content_ms))
        origin_query_over_visible_fraction=(Q @($origin|ForEach-Object{if($_.parsed_content_ms -gt 0){$_.query_phase_ms/$_.parsed_content_ms}}))
        interpretation='Positive sequential cache_semantic span is in the actual gateway TTFT path before one Do, while Mock queue=0. Headers marker includes the small existing post-Do bookkeeping; exact Do return/source read points are absent. No cross-process subtraction.'}
    rerank=[ordered]@{n=$rerank.Count;modes=$modes;paired_caller_shared_n=$pairedRerank.Count;caller_outside_shared_select_ms=(Q @($pairedRerank|ForEach-Object{$_.rerank_caller_ms-$_.rerank_shared_wait_ms}));caller_within_query_count=@($rerank|Where-Object{$_.rerank_caller_ms -le $_.query_phase_ms}).Count
        interpretation='SharedWait is caller waiting for a shared worker, not queue-only. Worker Work includes transport/service/body decode, not model CPU. These nested/overlapping spans must not be added. Work missing rows remain missing; no aggregate-population subtraction.'}
    all_business_tail=[ordered]@{n=$tail.Count;cached=@($tail|Where-Object{$_.cached}).Count;query_ms=(Q @($tail.query_phase_ms));rerank_caller_ms=(Q @($tail.rerank_caller_ms));mock_queue_ms=(Q @($tail.mock_queue_ms))}
    staged_HIT_cost=[ordered]@{n=$hitCosts.Count;source_started=@($hitCosts|Where-Object{$_.source_started}).Count;status_counts=@($hitCosts|Group-Object status|ForEach-Object{[ordered]@{status=$_.Name;n=$_.Count}});output_units=($hitCosts|Measure-Object mock_output_units -Sum).Sum;prefill_ms=(Q @($hitCosts.mock_prefill_ms));backend_counts=@($hitCosts|Group-Object backend|ForEach-Object{[ordered]@{backend=$_.Name;n=$_.Count}});warning='Own Mock clock only; cancellation may still incur measured prefill. Gateway cancel/Do return/Close/release and remote end ACK remain unmeasured in this primary run.'}
    minimal_coordination='First keep core/winner/budget and measure B service-envelope reduction on real executed queries. In parallel, use existing staged only as separately registered coordination experiment: complete valid HIT still wins under its original policy; true final-MISS early release needs a controller-frozen M8 interface, never a first-candidate rejection. Count hit-rate and canceled-source costs. No budget cut or query skip as speedup.'
    unresolved=@('Exact upstream read/body-ready before current pump begins','Precise ordinary Adapter.Do-return timestamp separate from existing headers marker','Primary staged cancel/close/release/join endpoints','Model-service queue/CPU fractions inside Work envelope')
    gate='C128 fresh paired scheduler and final unrounded P99 improvement>=30%, P50<=RR unchanged; C32 additional mechanism/regression only'
    new_native_Go_HTTP='NOT_RUN';v01='UNCHANGED';sources=$hashes
}
$json=$summary|ConvertTo-Json -Depth 11
[IO.File]::WriteAllText((Join-Path $outputRoot 'summary.json'),$json+"`n",(New-Object Text.UTF8Encoding($false)))
$json
