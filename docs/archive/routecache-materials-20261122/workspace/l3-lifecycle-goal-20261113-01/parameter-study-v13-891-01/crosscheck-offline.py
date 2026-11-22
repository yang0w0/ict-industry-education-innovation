"""Additional opaque table and historical RR-B checks. Reads only public archives."""
from collections import Counter
import json
from pathlib import Path

from protocol import read, require, sha

ROOT=Path(__file__).resolve().parent
WORK=ROOT.parent.parent
OLD=WORK/'l3-retrieval-opt-20261111-01/aiperf-full-c32-2round-20261113-03'
BATCH=WORK/'routecache-origin-routing-goal-20261113-01/runs/combination-target-01'


def ref(p):return {'path':str(p),'sha256':sha(p)}
def save(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def main():
    scopes=('tenant_scope','model_scope','revision_scope','knowledge_scope','constraint_scope','extra_scope','prompt_scope')
    table=ROOT/'attribution-161-03/REQUESTS.jsonl'
    rows=[json.loads(l) for l in table.read_text(encoding='utf-8-sig').splitlines()]
    require(len(rows)==161,'table denominator')
    positives={r['prompt_sha256']:r for r in (json.loads(l) for l in
        (WORK/'l3-retrieval-opt-20261111-01/final-v7-positive-queries.jsonl').read_text(encoding='utf-8-sig').splitlines())}
    checked=Counter()
    diagnostic_keys=Counter()
    for arm in ('06-R1','07-R1'):
        audited=read(BATCH/arm/'gateway/requests-audited.json')
        labels={r['session_id']:r for r in (json.loads(l) for l in (BATCH/arm/'labels.jsonl').read_text(encoding='utf-8-sig').splitlines())}
        wanted={r['opaque_request_id'] for r in rows if r['arm']==arm}
        for line in (BATCH/arm/'gateway/instance/gateway.log').read_text(encoding='utf-8-sig').splitlines():
            try:event=json.loads(line)
            except ValueError:continue
            if event.get('request_id') in wanted:
                for key in ('l3_diagnostic','l3_trace','semantic_observation'):
                    diagnostic_keys[key]+=key in event
        for row in [r for r in rows if r['arm']==arm]:
            a=audited[row['provenance_lines']['audited_array_index']]
            label=labels[a['session_id']];positive=positives[label['prompt_sha256']]
            require(a['prompt_sha_matches'] is True,'actual audited prompt mismatch')
            require(a['gold_answer']==label['expected_answer']==positive['expected_answer'],'publicGT chain mismatch')
            require(set(row['seven_scope_evidence'])==set(scopes),'scope set incomplete')
            require(all(v['actual_query_filter']==v['actual_selected_match']=='UNKNOWN'
                for v in row['seven_scope_evidence'].values()),'runtime scope invented')
            require(row['eligible_runtime_pointset_sha256'] is None,'eligible set invented')
            require(all(len(row[k])==64 for k in ('fact_identity_sha256','GT_answer_sha256',
                'registered_fact_pointset_sha256','full_bank_fingerprint_sha256')),'opaque digest truncated')
            checked['prompt_and_GT_chain']+=1
            for k,v in row['actual_lookup_timing_ns'].items():checked['timing_present/'+k]+=v is not None
    check={'status':'PASS_OFFLINE_TABLE_CONTRACT','table':ref(table),'requests_checked':dict(checked),
        'scope_runtime_unknown':161,'eligible_pointsets_unknown':161,'new_product_oracles':'NOT_RUN',
        'additional_actual_diagnostic_key_presence':dict(diagnostic_keys),
        'private792_GT':'UNTOUCHED'}
    save(ROOT/'TABLE-CROSSCHECK.json',check)
    b_rows=[]
    paths=[OLD/'r1/baseline',OLD/'r2/baseline',BATCH/'05-B/baseline',BATCH/'08-B/baseline']
    for folder in paths:
        started=folder/'instance/started.json';config=folder/'instance/config.json';log=folder/'instance/gateway.log'
        process=read(started);cfg=read(config)
        require('-routing=round_robin' in process['command'],'historical B CLI override missing')
        strategy=Counter();messages=Counter()
        for line in log.read_text(encoding='utf-8-sig').splitlines():
            try:r=json.loads(line)
            except ValueError:continue
            if 'strategy' in r:strategy[r['strategy']]+=1;messages[r.get('msg','UNKNOWN')]+=1
        require(strategy['round_robin']>0,'runtime B strategy evidence missing')
        b_rows.append({'batch':str(folder),'started':ref(started),'config':ref(config),'gateway_log':ref(log),
            'actual_argv':process['command'],'binary_sha256':process['executable_sha256'],
            'literal_config_routing_strategy':cfg['routing']['strategy'],'effective_CLI_override':'round_robin',
            'runtime_strategy_event_counts':dict(strategy),'runtime_strategy_event_messages':dict(messages),
            'per_request_internal_scheduler_trace':'UNKNOWN; no extra per-request score/projection inference',
            'cache_enabled':cfg['cache']['enabled'],'prefix_enabled':cfg['prefix']['enabled']})
    save(ROOT/'B-CONTEXT-CORRECTION.json',{'status':'HISTORICAL_RR_B_CORRECTION_RUNTIME_EVIDENCE_BOUND',
        'corrects_without_overwrite':[ref(ROOT.parent/'parameter-study-v12/EXECUTION-READINESS-03.json'),
            ref(WORK/'routecache-parallel-20261113/cache-lead/FUTURE-NATIVE-READINESS-01.json')],
        'cause':'Old statement read only literal full-profile weighted_cost; actual original run_arm passes -routing=round_robin, with startup/runtime strategy logs confirming override.',
        'entry_source':ref(OLD/'local_compare.py'),'entry_lines':[128,216],
        'full_profile':ref(OLD/'full-profile.json'),'applies_to_actual_archived_arms':b_rows,
        'limits':'These four historical B arms only. canonical891 has no new B run; G0/Gref unit is not RR-B or directD. Formal D/G remains separately bound.'})
    print(json.dumps({'table_crosscheck':'PASS','requests':161,'historical_RR_B_arms':len(b_rows)}))


if __name__=='__main__':main()
