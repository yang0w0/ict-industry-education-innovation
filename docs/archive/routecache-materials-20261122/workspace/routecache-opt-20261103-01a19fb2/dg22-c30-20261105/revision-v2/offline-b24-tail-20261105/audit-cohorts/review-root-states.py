"""Independent scalar/log audit of the final conservative state reconstruction."""
from pathlib import Path
import collections
import csv
import datetime
import gzip
import hashlib
import json
import math
import re

HERE=Path(__file__).resolve().parent
OFFLINE=HERE.parent
REV=OFFLINE.parent
BASE=REV.parent.parent
STATE=OFFLINE/'state-reconstruction-03'
REPORT=REV/'postprocess-recovery-01'


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))
def csv_rows(path):return list(csv.DictReader(Path(path).open(encoding='utf-8-sig',newline='')))


def ns(value):
    if not value:return None
    match=re.fullmatch(r'(.{19})(?:\.(\d+))?(Z|[+-]\d{2}:\d{2})',value)
    assert match
    stamp=datetime.datetime.fromisoformat(match[1]+match[3].replace('Z','+00:00'))
    delta=stamp-datetime.datetime(1970,1,1,tzinfo=datetime.timezone.utc)
    return (delta.days*86400+delta.seconds)*1000000000+int((match[2] or '').ljust(9,'0'))


def short(event):return {k:event.get(k) for k in ('request_id','label_id','backend_id','dispatch_ns','terminal_ns','finalize_ns')}
def completed(events,bound,node=None):
    return sorted([e for e in events if e['terminal_ns']<bound and (node is None or e['backend_id']==node)],key=lambda e:(e['terminal_ns'],e['request_id']))


def context_check(context,events,bound,chosen):
    before=[e for e in events if e['dispatch_ns']<bound]
    assert context['prior_dispatches']==len(before)
    assert context['prior_dispatch_counts']==dict(collections.Counter(e['backend_id'] for e in before))
    run=[]
    for e in reversed(before):
        if e['backend_id']!=chosen:break
        run.append(e)
    assert context['consecutive_chosen_before_snapshot_nominal']==len(run)
    assert context['previous_12_dispatches']==[short(e) for e in before[-12:]]
    assert all(e['dispatch_ns']<bound for e in context['previous_12_dispatches'])
    for width,key in [(100000000,'last_100ms_dispatch_counts'),(1000000000,'last_1s_dispatch_counts')]:
        assert context[key]==dict(collections.Counter(e['backend_id'] for e in before if e['dispatch_ns']>=bound-width))


def main():
    summary=read(STATE/'SUMMARY.json');details=read(STATE/'tracked-picks.json')
    assert summary['official_denominators']=={'a01':1279,'a04':1346}
    assert summary['union_inputs']==27 and summary['tracked_observations']==len(details)==54
    for path,digest in summary['sources_sha256'].items():assert sha(BASE/path)==digest
    assert summary['analysis_script_sha256']==sha(OFFLINE/'analyze_states.py')
    tail1=[r['input_id'] for r in csv_rows(HERE/'a01-worst13-to-a04.csv')]
    tail4=[r['input_id'] for r in csv_rows(HERE/'a04-worst14-to-a01.csv')]
    assert summary['cohorts_by_native_TTFT_desc']=={'1':tail1,'4':tail4}
    expected={(label,arm) for label in set(tail1+tail4) for arm in (1,4)}
    assert {(r['label_id'],r['arm']) for r in details}==expected
    assert len(expected)==54
    originals={};events_by={};mock_by={}
    for arm in (1,4):
        by_response={r['response_request_id']:r for r in csv_rows(REPORT/f'arm-{arm:02d}/requests.csv')}
        logs={};events=[]
        batch=BASE/f'dg30v2/a{arm:02d}/batches/c030-gateway'
        with gzip.open(batch/'native/gateway.stdout.log.gz','rt',encoding='utf-8') as f:
            for line_no,line in enumerate(f,1):
                if not line.lstrip().startswith('{'):continue
                row=json.loads(line)
                if row.get('msg')!='request':continue
                rid=row['request_id'];assert rid not in logs
                logs[rid]=(line_no,row)
                obs=row['gateway_observation']
                events.append({'request_id':rid,'label_id':by_response.get(rid,{}).get('label_id'),'backend_id':row['backend_id'],
                               'dispatch_ns':obs['attempts'][0]['adapter_dispatch']['unix_ns'],
                               'terminal_ns':obs['response_terminal']['unix_ns'],'finalize_ns':obs['handler_finalize']['unix_ns']})
        assert len(logs)==len(by_response)+4
        originals[arm]=logs;events_by[arm]=sorted(events,key=lambda e:(e['dispatch_ns'],e['request_id']))
        mock={}
        for name in ('mock.stderr.log.gz','mock-slow.stderr.log.gz'):
            path=batch/'native'/name
            with gzip.open(path,'rt',encoding='utf-8') as f:
                for line_no,line in enumerate(f,1):
                    if '{' not in line:continue
                    row=json.loads(line[line.index('{'):])
                    if row.get('event')=='mock_request_stages':
                        assert row['request_id'] not in mock
                        mock[row['request_id']]=(line_no,row,path)
        assert set(mock)==set(logs);mock_by[arm]=mock
        assert len(csv_rows(STATE/f'dispatch-timeline-a{arm:02d}.csv'))==len(logs)
        assert len(csv_rows(STATE/f'completed-response-proxies-a{arm:02d}.csv'))==len(logs)
    future_samples=0;during_count=0;init_difference=0
    for record in details:
        arm=record['arm'];rid=record['native_request']['response_request_id'];line_no,raw=originals[arm][rid]
        decision=raw['route_decision_evidence'][0];assert record['recorded_decision']==decision
        assert record['observed_event']['backend_id']==raw['backend_id']
        assert record['observed_event']['gateway_log_line']==line_no
        assert record['member_a01_tail13']==(record['label_id'] in tail1)
        assert record['member_a04_tail14']==(record['label_id'] in tail4)
        bound=raw['handler_enter_unix_ns']+round(raw['gateway_decision_started_elapsed_ms']*1000000)-1000
        decision_end=ns(decision['decision_timestamp'])
        assert record['selection_started_conservative_lower_bound_ns']==bound
        assert record['observed_event']['decision_ns']==decision_end
        assert 'not atomic' in record['snapshot_semantics']
        context_check(record['dispatch_context'],events_by[arm],bound,raw['backend_id'])
        native=[e for e in events_by[arm] if e['label_id'] is not None]
        context_check(record['native_dispatch_context'],native,bound,raw['backend_id'])
        init_difference+=record['dispatch_context']['prior_dispatches']-record['native_dispatch_context']['prior_dispatches']
        observed=raw['gateway_observation']
        assert record['observed_event']['first_body_ns']==observed['upstream_first_visible']['unix_ns']
        assert record['observed_event']['terminal_ns']==observed['response_terminal']['unix_ns']
        mock_line,mock,mock_path=mock_by[arm][rid]
        assert record['mock_stages']==dict(mock,source_file=mock_path.relative_to(BASE).as_posix(),source_line=mock_line)
        assert math.isclose(record['stages']['backend_queue_ms'],mock['queue_wall_ms'],abs_tol=1e-9)
        assert math.isclose(record['stages']['backend_prefill_ms'],mock['prefill_wall_ms'],abs_tol=1e-9)
        past=completed(events_by[arm],bound)
        recent=[e for e in past if e['terminal_ns']>=bound-1000000000]
        assert [short(e) for e in record['completed_last_1s']]==[short(e) for e in recent]
        during=[e for e in events_by[arm] if bound<=e['terminal_ns']<=decision_end]
        assert [short(e) for e in record['completion_events_during_selection_availability_unknown']]==[short(e) for e in during]
        during_count+=len(during)
        for node,state in record['candidate_states'].items():
            score=[s for s in decision['candidate_scores'] if s['backend_id']==node]
            assert len(score)==1 and state['score']==score[0]
            fields={r['field']:r for r in decision['fields'] if r['candidate_backend_id']==node}
            assert all(value==fields[key] for key,value in state['recorded_fields'].items())
            pool=completed(events_by[arm],bound,node)
            assert state['prior_completed_response_count']==len(pool)
            assert [short(e) for e in state['last_5_completed_response_proxies']]==[short(e) for e in pool[-5:]]
            for name,proxy in state['sample_freshness_and_completion_proxies'].items():
                field=fields.get(name,{})
                stamp=ns(field.get('source_sample_timestamp'))
                assert proxy['source_sample_ns']==stamp
                assert proxy['source_strictly_before_selection_start_lower_bound']==(stamp<bound if stamp is not None else None)
                future_samples+=int(stamp is not None and stamp>=bound)
                candidates=completed(events_by[arm],bound,None if field.get('source')=='cluster_aggregate' else node)
                nearest=min(candidates,key=lambda e:abs(e['terminal_ns']-stamp)) if candidates and stamp is not None else None
                assert proxy['nearest_prior_terminal_proxy']==(short(nearest) if nearest else None)
                assert proxy['feedback_request_id'] is None and proxy['matching_timestamp_proves_registry_feedback_identity'] is False
    verdict=read(REPORT/'verdict.json')
    assert summary['official_verdict_unchanged']=={key:verdict[key] for key in summary['official_verdict_unchanged']}
    ledger=BASE/'load-ledger.jsonl';ledger_rows=[json.loads(line) for line in ledger.read_text(encoding='utf-8').splitlines()]
    charged=[r for r in ledger_rows if 'charged_total_seconds' in r][-1]['charged_total_seconds']
    assert charged==50762 and sha(ledger)==summary['sources_sha256']['load-ledger.jsonl']
    result={'schema':'B24_tail_root_state_independent_review_v1','status':'PASS_OFFLINE_OBSERVATION_SCOPE',
            'observations':54,'unique_fixed_inputs':27,'tail_memberships_exact':True,'original_denominators':[1279,1346],
            'original_gateway_decision_and_candidate_fields_exact':True,'original_Mock_queue_prefill_first_content_records_exact':True,
            'cutoff':'decision_start_rounded_ns minus 1000ns; every prior dispatch/terminal strictly below cutoff',
            'all_event_and_native_only_dispatch_contexts_independently_checked':True,
            'initialization_events_additional_prior_count_across54':init_difference,
            'feedback_timestamp_not_strictly_before_cutoff_count':future_samples,
            'completed_response_events_during_selection_marked_UNKNOWN':during_count,
            'nearest_feedback_candidates_only_strictly_prior_completed_response_proxies':True,
            'registry_feedback_identity':'UNKNOWN; neither timestamp proximity nor terminal marker proves registry update identity',
            'no_atomic_snapshot_or_causal_claim':True,'ledger_charged_seconds':charged,'ledger_sha256':sha(ledger),
            'official_first_failed_gate':verdict['first_failed_gate'],'candidate_retained':False,'retained_baseline':'B24',
            'new_load_seconds':0,'reviewed_files_sha256':{str(p.relative_to(OFFLINE)):sha(p) for p in [
                OFFLINE/'analyze_states.py',OFFLINE/'test_analyze_states.py',STATE/'SUMMARY.json',STATE/'tracked-picks.json',STATE/'tracked-picks.csv',
                STATE/'dispatch-timeline-a01.csv',STATE/'dispatch-timeline-a04.csv',STATE/'completed-response-proxies-a01.csv',STATE/'completed-response-proxies-a04.csv',Path(__file__)]}}
    with (OFFLINE/'root-state-review.json').open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=True,indent=2);f.write('\n')
    print(json.dumps(result,ensure_ascii=True))


if __name__=='__main__':main()
