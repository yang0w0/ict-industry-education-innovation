param([Parameter(Mandatory=$true)][string]$C32Root,[Parameter(Mandatory=$true)][string]$C128Root)
$ErrorActionPreference='Stop'
$out=Join-Path $PSScriptRoot 'ttft-feedback-delay-20261115-01'
if(Test-Path -LiteralPath $out){throw 'Output exists; preserve prior evidence'}
New-Item -ItemType Directory -Path $out|Out-Null
function Q($values){
    $s=@($values|Where-Object{$null -ne $_}|Sort-Object)
    if($s.Count -eq 0){return [ordered]@{n=0;mean=$null;p50=$null;p95=$null;p99=$null;min=$null;max=$null}}
    return [ordered]@{n=$s.Count;mean=($s|Measure-Object -Average).Average;p50=$s[[Math]::Ceiling(.5*$s.Count)-1];p95=$s[[Math]::Ceiling(.95*$s.Count)-1];p99=$s[[Math]::Ceiling(.99*$s.Count)-1];min=$s[0];max=$s[-1]}
}
$rows=New-Object 'System.Collections.Generic.List[object]';$issues=New-Object 'System.Collections.Generic.List[string]';$hashes=@()
foreach($load in @([ordered]@{C=32;root=$C32Root},[ordered]@{C=128;root=$C128Root})){
    if(-not [IO.Path]::IsPathRooted($load.root)){throw 'Absolute evidence root required'}
    foreach($arm in @('B0','M7','M8_serial')){
        $folder=Join-Path $load.root ('runs/'+$arm)
        $audited=@(Get-Content -Raw -LiteralPath (Join-Path $folder 'requests-audited.json')|ConvertFrom-Json)
        $index=@{};foreach($r in $audited){if($index.ContainsKey([string]$r.session_id)){throw 'Duplicate audited session'};$index[[string]$r.session_id]=$r}
        $seen=@{};$rawFile=Join-Path $folder 'aiperf/profile_export_raw.jsonl'
        foreach($line in [IO.File]::ReadLines($rawFile)){
            $doc=[System.Text.Json.JsonDocument]::Parse($line)
            try{
                $root=$doc.RootElement;$sid=$root.GetProperty('metadata').GetProperty('conversation_id').GetString();$r=$index[$sid]
                if($null -eq $r -or $seen.ContainsKey($sid)){throw "Missing/duplicate audited join $arm $sid"};$seen[$sid]=$true
                $start=$root.GetProperty('start_perf_ns').GetInt64();$first=$null;$last=$null;$doneAt=$null;$responseEnd=$null;$events=0;$units=$null;$parseErrors=0
                foreach($response in $root.GetProperty('responses').EnumerateArray()){
                    $at=$response.GetProperty('perf_ns').GetInt64();if($null -eq $responseEnd -or $at -gt $responseEnd){$responseEnd=$at}
                    foreach($packet in $response.GetProperty('packets').EnumerateArray()){
                        $value=$packet.GetProperty('value');if($value.ValueKind -ne [System.Text.Json.JsonValueKind]::String){continue};$value=$value.GetString()
                        if($value -eq '[DONE]'){if($null -eq $doneAt){$doneAt=$at};continue}
                        if(-not $value.TrimStart().StartsWith('{')){continue}
                        try{$frame=[System.Text.Json.JsonDocument]::Parse($value)}catch{$parseErrors++;continue}
                        try{
                            $element=$frame.RootElement;$usage=[System.Text.Json.JsonElement]::new();$count=[System.Text.Json.JsonElement]::new()
                            if($element.TryGetProperty('usage',[ref]$usage) -and $usage.ValueKind -eq [System.Text.Json.JsonValueKind]::Object -and $usage.TryGetProperty('completion_tokens',[ref]$count) -and $count.ValueKind -eq [System.Text.Json.JsonValueKind]::Number){$units=$count.GetInt64()}
                            $choices=[System.Text.Json.JsonElement]::new()
                            if(-not $element.TryGetProperty('choices',[ref]$choices) -or $choices.ValueKind -ne [System.Text.Json.JsonValueKind]::Array){continue}
                            foreach($choice in $choices.EnumerateArray()){
                                $delta=[System.Text.Json.JsonElement]::new();$content=[System.Text.Json.JsonElement]::new()
                                if($choice.TryGetProperty('delta',[ref]$delta) -and $delta.ValueKind -eq [System.Text.Json.JsonValueKind]::Object -and $delta.TryGetProperty('content',[ref]$content) -and $content.ValueKind -eq [System.Text.Json.JsonValueKind]::String -and -not [string]::IsNullOrEmpty($content.GetString())){
                                    if($null -eq $first){$first=$at};$last=$at;$events++
                                }
                            }
                        }finally{$frame.Dispose()}
                    }
                }
                $ttft=$null;$toLast=$null;$toDone=$null;$toEnd=$null
                if($null -ne $first){$ttft=($first-$start)/1e6;$toLast=($last-$first)/1e6;if($null -ne $doneAt){$toDone=($doneAt-$first)/1e6};if($null -ne $responseEnd){$toEnd=($responseEnd-$first)/1e6}}
                if($start -ne $r.start_perf_ns -or $null -eq $ttft -or [Math]::Abs($ttft-[double]$r.raw_ttft_ms) -gt .05 -or $events -ne $r.content_events -or $units -ne $r.output_units -or $parseErrors -gt 0){$issues.Add("Raw/audited mismatch C$($load.C) $arm $sid")}
                $class=if($r.cached){'cached_no_M4_feedback'}elseif($r.backend -in @('mock-1','mock-2')){'origin_fast'}elseif($r.backend -in @('mock-3','mock-4')){'origin_slow'}else{'origin_unknown_backend'}
                $rows.Add([pscustomobject]@{C=$load.C;arm=$arm;session_id=$sid;request_id=$r.request_id;cohort=$r.cohort;class=$class;backend=$r.backend;success=$r.success;cancelled=$r.cancelled;cached=$r.cached;output_units=$units;content_events=$events;done_seen=($null -ne $doneAt);start_perf_ns=$start;first_content_perf_ns=$first;last_content_perf_ns=$last;done_perf_ns=$doneAt;last_recorded_response_perf_ns=$responseEnd;raw_ttft_ms=$ttft;first_to_last_content_ms=$toLast;first_to_DONE_ms=$toDone;first_to_last_recorded_response_ms=$toEnd})
            }finally{$doc.Dispose()}
        }
        if($seen.Count -ne $audited.Count){$issues.Add("Missing raw rows C$($load.C) $arm")}
        foreach($relative in @('requests-audited.json','aiperf/profile_export_raw.jsonl')){$hashes+=[ordered]@{C=$load.C;arm=$arm;path=$relative;sha256=(Get-FileHash -LiteralPath (Join-Path $folder $relative) -Algorithm SHA256).Hash.ToLowerInvariant()}}
    }
}
$rows|Export-Csv -LiteralPath (Join-Path $out 'all-request-windows.csv') -NoTypeInformation -Encoding utf8
$groups=@(foreach($g in ($rows|Group-Object C,arm,class)){
    $first=$g.Group[0]
    [ordered]@{C=$first.C;arm=$first.arm;class=$first.class;n=$g.Count;errors=@($g.Group|Where-Object{-not $_.success}).Count;cancelled=@($g.Group|Where-Object{$_.cancelled}).Count;missing_DONE=@($g.Group|Where-Object{-not $_.done_seen}).Count;first_to_last_content_ms=(Q @($g.Group.first_to_last_content_ms));first_to_DONE_ms=(Q @($g.Group.first_to_DONE_ms));first_to_last_recorded_response_ms=(Q @($g.Group.first_to_last_recorded_response_ms))}
})
$byCohort=@(foreach($g in ($rows|Group-Object C,arm,class,cohort)){
    $f=$g.Group[0];[ordered]@{C=$f.C;arm=$f.arm;class=$f.class;cohort=$f.cohort;n=$g.Count;first_to_DONE_ms=(Q @($g.Group.first_to_DONE_ms))}
})
$result=[ordered]@{status=if($issues.Count -eq 0){'PASS_OFFLINE_RAW_CLIENT_WINDOW_RECOMPUTATION'}else{'ISSUES_FOUND'};requests=$rows.Count;issues=@($issues);quantiles='Nearest rank, all raw business rows kept, caches separately marked not M4 feedback';clock_scope='All packet perf_ns subtractions stay in the client process. First-content-to-DONE/raw-end is a proxy for the open-stream wait before completion feedback, NOT the exact gateway-to-M4 update delay or its lower bound. Gateway network/read/cleanup offset is unmeasured; do not subtract process epochs.';groups=$groups;by_cohort=$byCohort;server_update='M11 first visible only records local firstToken and StartDecode. Ordinary success: DONE -> same-reader cleanup -> releaseSchedulerSlot -> finishRequest -> M4.OnRequestEnd(ttftMS,false). No early M4 TTFT observation call found.';M4_timestamp_owner_confirmation='Controller read baseline registry.go: OnRequestEnd810 valid condition,816-818/827-829 EWMA/LastSampleAt=Now,838 UpdatedAt=Now; no LastTTFTSampleAt. OnRequestDecode899/900/919 also refreshes LastSampleAt/UpdatedAt. LastSampleAt is documented receive time, not a timestamp semantic bug.';limit='No causality or gain inferred; no code/config/native/HTTP changes. C128 a02/a01 runner untouched.';sources=$hashes}
[IO.File]::WriteAllText((Join-Path $out 'summary.json'),($result|ConvertTo-Json -Depth 10)+"`n",(New-Object Text.UTF8Encoding($false)))
[ordered]@{status=$result.status;requests=$result.requests;issues=@($issues);groups=@($groups|ForEach-Object{[ordered]@{C=$_.C;arm=$_.arm;class=$_.class;n=$_.n;first_to_DONE=$_.first_to_DONE_ms}})}|ConvertTo-Json -Depth 6
