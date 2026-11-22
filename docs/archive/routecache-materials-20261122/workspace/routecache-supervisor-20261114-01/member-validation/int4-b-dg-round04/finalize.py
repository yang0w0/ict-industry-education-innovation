"""Full offline replay plus measured reject-path refinement; never starts native work."""
import collections,json,zipfile
from pathlib import Path
import round04 as run
import base as c
T=Path(__file__).resolve().parent
def main():
    run.recompute();result=c.read(T/'round04-result.json');source=[]
    with zipfile.ZipFile(c.AS/'inputs/source.zip') as z:
        for name,ranges in [('internal/api/request_execution.go',[(67,69),(186,210)]),('internal/api/server.go',[(818,835),(855,866),(1459,1465),(3020,3026)])]:
            blob=z.read(name);lines=blob.decode('utf-8',errors='replace').splitlines()
            source.append(dict(path_in_pinned_source_zip=name,sha256=run.hashlib.sha256(blob).hexdigest(),excerpts=[dict(line=i,text=lines[i-1]) for lo,hi in ranges for i in range(lo,hi+1)]))
    directions=[]
    for pair in result['pairs']:
        name=pair['G'];a=T/name/'G';diag=c.read(T/name/'over-line-diagnosis.json');line=diag['line_ms'];events={}
        for no,s in enumerate((a/'logs/gateway.log').read_text('utf-8').splitlines(),1):
            if not s.startswith('{'):continue
            e=json.loads(s)
            if e.get('msg')=='request':events[e['request_id']]=(no,e)
        selected=[];reasons=collections.Counter()
        for r in diag['all_over_line_requests']:
            no,e=events[r['actual_request_id']];reasons[(r['path'],r['cohort'],e.get('semantic_reason'))]+=1
            if r['reused'] or not (r['engine_first_content_ms'] is not None and 0<=r['engine_first_content_ms']<=line):continue
            if e.get('semantic_reason')!='reuse_unproved' or e['semantic_query_ms']<=line:continue
            assert e['request_execution_core']=='staged' and e['request_execution_staged_overlap'] and e['request_execution_lookup_joined'] and e['request_execution_selected_outcome']=='upstream'
            assert not e['request_execution_lookup_abandoned'] and e['semantic_overlap_do_calls']==1
            lookup_ns=e['request_execution_lookup_finished_elapsed_ns'];visible_ns=e['first_visible_ttft_ns'];assert lookup_ns<=visible_ns
            selected.append(dict(sequence=r['sequence'],actual_request_id=r['actual_request_id'],cohort=r['cohort'],batch=r['batch'],client_TTFT_ms=r['TTFT_ms'],engine_first_content_duration_ms=r['engine_first_content_ms'],semantic_query_ms=e['semantic_query_ms'],lookup_finished_request_elapsed_ms=lookup_ns/1e6,first_visible_request_elapsed_ms=visible_ns/1e6,first_visible_after_lookup_ms=(visible_ns-lookup_ns)/1e6,Do_start_request_elapsed_ns=e['semantic_overlap_do_start_elapsed_ns'],Do_return_request_elapsed_ns=e['semantic_overlap_do_return_elapsed_ns'],semantic_reason=e['semantic_reason'],stage1_verdict=e['request_execution_stage1_verdict'],gateway_log_line=no,backend_log_line=r['stages'][0]['log_line'],no_native_to_gateway_absolute_anchor_inferred=True))
        details=dict(pair=dict(D=pair['D'],G=name),line_ms=line,over_line_denominator=diag['over_line'],total_G_requests=diag['over_line_denominator'],largest_observed_subpath='REPEAT origin with reuse_unproved: semantic query exceeds D*.60 while remote first-content duration does not; staged lookup priority completes before first visible content',subpath_n=len(selected),fraction_of_over_line=len(selected)/diag['over_line'] if diag['over_line'] else 0,batches=dict(collections.Counter(r['batch'] for r in selected)),stage1_verdicts=dict(collections.Counter(r['stage1_verdict'] for r in selected)),engine_first_content_duration_ms=c.metrics(r['engine_first_content_duration_ms'] for r in selected),lookup_request_elapsed_ms=c.metrics(r['lookup_finished_request_elapsed_ms'] for r in selected),first_visible_after_lookup_ms=c.metrics(r['first_visible_after_lookup_ms'] for r in selected),all_over_line_paths=[dict(path=k[0],cohort=k[1],semantic_reason=k[2],n=v) for k,v in reasons.items()],requests=selected)
        run.save(name+'/reject-path-refinement.json',details);directions.append({k:v for k,v in details.items() if k!='requests'})
    refinement=dict(status='OFFLINE_MEASURED_PATH_LOCALIZATION',source_zip_sha256=c.sha(c.AS/'inputs/source.zip'),source_evidence=source,directions=directions,source_behavior='Explicit staged overlap enables lookupPriority; upstream headers do not select upstream in that branch; finishPendingSemantic waits for lookup before any body. This preserves the original bounded provenance opportunity.',limits=['Remote duration is not added to gateway elapsed time; no exact cross-process first-content timestamp or waiting-saving counterfactual is claimed','Counts identify the largest observed over-line subpath; reducing it alone may not close the full P99 target gap','No cache budget, proof/GT thresholds, prime, timing profile, binary, source or native controller changed; no new native run'],next_review='Cache/execution owner should inspect lookup rejection-path latency and staged provenance gating while preserving full proof, the frozen budget, single Do, cancellation and drain contracts; no next experiment or product change is authorized here')
    run.save('largest-gap-refinement.json',refinement)
    result['next_largest_gap']['largest_observed_subpath']=dict(description=refinement['source_behavior'],directions=directions,evidence=dict(path=str(T/'largest-gap-refinement.json'),sha256=c.sha(T/'largest-gap-refinement.json')),next_review=refinement['next_review'])
    result['offline_recompute']='PASS_FULL_RAW_AND_SOURCE_BOUND_PATH_REFINEMENT';result['recompute_command']='python -B finalize.py'
    result['totals'].update(business_Do=sum(s['all_Do_including_cancel']['n'] for s in result['arms']),cancelled_or_incomplete_business_Do=sum(s['all_Do_including_cancel']['statuses'].get('cancelled_or_incomplete',0) for s in result['arms']),cancelled_output_work_units=sum(g['cancelled_output_work_units'] for s in result['arms'] for g in s['all_Do_including_cancel']['gpu_work'].values()))
    run.save('round04-result.json',result)
    manifest=c.read(T/'artifact-manifest.json');manifest['sha256']={str(p.relative_to(T)):c.sha(p) for p in T.rglob('*') if p.is_file() and p.name!='artifact-manifest.json' and not any(k in p.parts for k in ('qdrant','__pycache__'))};run.save('artifact-manifest.json',manifest)
    print(json.dumps(dict(final_status=result['status'],offline=result['offline_recompute'],subpath_counts=[d['subpath_n'] for d in directions],totals=result['totals'])),flush=True)
if __name__=='__main__':main()
