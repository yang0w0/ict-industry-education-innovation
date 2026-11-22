"""Verify the archive and derive tail cohorts without changing prior evidence."""
from collections import Counter
import datetime as dt
import hashlib
import json
from pathlib import Path
import zipfile

RUN=Path(__file__).resolve().parent
ROOT=RUN.parent/'routecache-final-engineering-20261106'
PRIOR=RUN.parent/'l3-retrieval-opt-20261111-01/aiperf-full-c32-2round-20261113-03'
FIX=RUN.parent/'l3-tail-fix-20261113-01'

def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()

def stats(values):
    values=sorted(v for v in values if isinstance(v,(int,float)))
    if not values:
        return dict(n=0)
    def quantile(q):
        at=(len(values)-1)*q
        lower=int(at)
        upper=min(lower+1,len(values)-1)
        return values[lower]+(values[upper]-values[lower])*(at-lower)
    return dict(n=len(values),mean=sum(values)/len(values),p50=quantile(.5),p95=quantile(.95),p99=quantile(.99),max=values[-1])

receipt=read(FIX/'FINAL-RECEIPT.json')
archive=Path(receipt['tested_source_archive'])
expected=read(PRIOR/'source-before.json')
with zipfile.ZipFile(archive) as package:
    archived={name:hashlib.sha256(package.read(name)).hexdigest() for name in package.namelist() if not name.endswith('/')}
bad={name:dict(expected=digest,actual=archived.get(name)) for name,digest in expected.items() if archived.get(name)!=digest}
review_files=sorted(str(path.relative_to(PRIOR)) for path in PRIOR.rglob('*') if path.is_file() and ('before-report-review' in path.parts))
drift=read(FIX/'workspace-posttest-drift.json')
ownership=[]
for change in drift['changes']:
    name=change['path']
    before=RUN/'before'/name
    ownership.append(dict(path=name,pre_goal_backup_sha256=sha(before),tested_sha256=change['tested_sha256'],
                          pre_goal_matches_tested=sha(before)==change['tested_sha256'],
                          current_sha256=sha(ROOT/name),
                          note='M0 fields/docs/example were edited by this active Goal after its baseline snapshot; no archive restoration was applied'))
audit=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),archive_sha256=sha(archive),
           archive_hash_matches_receipt=sha(archive)==receipt['tested_source_archive_sha256'],
           archived_files=len(archived),expected_files=len(expected),source_mismatches=bad,
           before_report_review_present=(PRIOR/'before-report-review').is_dir(),matching_preserved_review_files=review_files,
           archival_gap='Referenced pre-review report directory is absent; original draft was not recovered or reconstructed',
           posttest_configuration_ownership=ownership,prior_evidence_modified=False)
(RUN/'archive-audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')

tails={}
for round_name in ('r1','r2'):
    baseline=read(PRIOR/round_name/'baseline/aiperf/profile_export_aiperf.json')
    threshold=baseline['time_to_first_token']['p99']*.6
    folder=PRIOR/round_name/'gateway'
    requests=read(folder/'requests-audited.json')
    logs={}
    with (folder/'instance/gateway.log').open(encoding='utf-8-sig') as stream:
        for line in stream:
            if not line.startswith('{'):
                continue
            row=json.loads(line)
            if row.get('msg')=='request':
                logs[row['request_id']]=row
    cohorts={}
    for cohort in ('ALL','NEW','REPEAT'):
        for path in ('ALL','HIT','MISS'):
            rows=[r for r in requests if (cohort=='ALL' or r['cohort']==cohort)
                  and (path=='ALL' or (r['cache_status']=='HIT')==(path=='HIT'))]
            if not rows:
                continue
            stage=[logs.get(r['gateway_request_id'],{}) for r in rows]
            dispatch_to_visible=[]
            for r,log in zip(rows,stage):
                dispatch=log.get('gateway_dispatch_started_elapsed_ms')
                visible=log.get('first_visible_ttft_ms')
                if r['generated_origin'] and isinstance(dispatch,(int,float)) and isinstance(visible,(int,float)):
                    dispatch_to_visible.append(visible-dispatch)
            cohorts[cohort+'/'+path]=dict(ttft_ms=stats(r['native_ttft_ms'] for r in rows),
                semantic_query_ms=stats(log.get('semantic_query_ms') for log in stage),
                dispatch_start_elapsed_ms=stats(log.get('gateway_dispatch_started_elapsed_ms') for log in stage),
                dispatch_to_first_visible_ms=stats(dispatch_to_visible),
                backend_distribution=dict(Counter(r.get('body_origin_node') for r in rows)),
                above_40pct_target=sum(r['native_ttft_ms']>threshold for r in rows),
                above_40pct_target_fraction_of_all=sum(r['native_ttft_ms']>threshold for r in rows)/len(requests))
    semantic=read(folder/'cache-after.json')['semantic_l3']
    warm={key:value for key,value in semantic.items() if key.startswith('vectorwarm_')}
    tails[round_name]=dict(target_40pct_ttft_p99_ms=threshold,cohorts=cohorts,optional_warm=warm,
        attribution_limit='Dispatch-to-visible is derived from same-request scalar timestamps. Embedding/Qdrant/reranker/judge exclusive CPU and causal warm-timeout impact are not established by these logs.')
(RUN/'prior-tail-cohorts.json').write_text(json.dumps(tails,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(archive_hash_verified=audit['archive_hash_matches_receipt'],archived_files=len(archived),mismatches=len(bad),missing_report_archive=not audit['before_report_review_present'],tail_groups={key:list(value['cohorts']) for key,value in tails.items()})))
