"""Incremental read-only admission QA; only subprocesses are copied offline evaluators."""
import argparse
import copy
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
import zipfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
import independent_metrics as m

ROUTE = ROOT.parents[2] / 'routecache-origin-routing-goal-20261113-01'
OWNER = ROOT.parents[2] / 'routecache-opt-20261103-01a19fb2'


def dump(path, data):
    with path.open('x', encoding='utf8') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)


def ref(path):
    return dict(path=str(path), bytes=path.stat().st_size, sha256=m.sha(path))


def identity(out):
    sealroot = ROUTE/'handoff/sealed-answer-combination-01'
    seal = m.read(sealroot/'SEALED.json')
    source = sealroot/'source.zip'
    binary = Path(seal['gateway_path'])
    mapping = sealroot/'FILES-SHA256.json'
    m.require(m.sha(source) == seal['source_zip_sha256'], '881 source archive identity mismatch')
    m.require(m.sha(binary) == seal['gateway_sha256'], 'answer-route binary identity mismatch')
    m.require(m.sha(mapping) == seal['source_map_sha256'], 'source map identity mismatch')
    with zipfile.ZipFile(source) as archive:
        names = [x.filename for x in archive.infolist() if not x.is_dir()]
    m.require(len(names) == len(set(names)) == seal['files'] == len(m.read(mapping)), 'source archive file count mismatch')
    copies = out/'sealed-reference'
    copies.mkdir()
    for name in ['SEALED.json','FILES-SHA256.json','INTEGRATION.json','BUILD.json','RACE.json','FROZEN-WC08.json']:
        shutil.copyfile(sealroot/name, copies/name)
    integration = m.read(ROUTE/'INTEGRATION-answer-v1.json')
    result = dict(status='PASS_SOURCE_ZIP_MAP_BINARY_IDENTITY', source=ref(source), binary=ref(binary),
        source_map=ref(mapping), file_count=len(names), member_decompression='NOT_RUN during active native window; exact ZIP SHA verified',
        integration=ref(ROUTE/'INTEGRATION-answer-v1.json'), validation=integration['own_validation'],
        performance_window=ref(ROUTE/'performance-window.json'),
        observed_window=m.read(ROUTE/'performance-window.json'),
        final_effective_config_frozen=False, E2E='NOT_ESTABLISHED', generalization='NOT_ESTABLISHED',
        formal_performance='NOT_RUN', scope='Identity check, not adoption or formal admission')
    dump(out/'LATEST-IDENTITY.json', result)
    return result


def local_B(out):
    base = ROUTE/'runs/combination-target-01'
    report = m.read(base/'B-PAIRS.json')
    data, vectors, bindings = {}, {}, []
    for name, face in [('05-B','baseline'),('06-R1','gateway'),('07-R1','gateway'),('08-B','baseline')]:
        p = base/name/face
        receipt = m.read(p/'receipt.json')
        aggregate = p/'aiperf/profile_export_aiperf.json'
        samples = p/'aiperf/profile_export.jsonl'
        raw = p/'aiperf/profile_export_raw.jsonl'
        d, ttft, tpot = m.audit_native(samples, aggregate, raw)
        m.require(receipt['dispatch_seconds'] == 60 and receipt['concurrency'] == 32,
                  'local arm is not expected engineering C32/60s')
        ack = base/name/'semantic-shutdown-ack.json'
        stop = m.read(ack) if ack.exists() else None
        d.update(role='B' if face=='baseline' else 'C500', receipt=ref(p/'receipt.json'),
            gateway_sha256=receipt['gateway_sha256'], dispatch_seconds=60,
            pending_semantic_tasks=stop.get('pending_semantic_tasks') if stop else None)
        data[name], vectors[name] = d, (ttft,tpot)
        bindings += [ref(x) for x in [aggregate,samples,raw,p/'instance/config.json']]
    m.require(len({x['gateway_sha256'] for x in data.values()})==1, 'local B/C500 binary mismatch')
    def proxy(b, g):
        result = m.pair_result(b,g)
        renames = dict(D_P99_ms='B_P99_ms',G_P99_ms='C500_P99_ms',D_mean_TPOT='B_mean_TPOT',
                       G_mean_TPOT='C500_mean_TPOT',minimum='proxy_minimum_40_30',stretch='proxy_stretch_50_40')
        return {renames.get(k,k):v for k,v in result.items()}
    pairs = []
    for b,g in [('05-B','06-R1'),('08-B','07-R1')]:
        d = dict(B=b,C500=g,**proxy(data[b],data[g]))
        threshold = .6*data[b]['ttft_ms']['p99']
        d.update(target_ms=threshold, over_target=sum(v>threshold for v in vectors[g][0]))
        pairs.append(d)
    pool = {}
    for role,names in [('B',['05-B','08-B']),('C500',['06-R1','07-R1'])]:
        pool[role] = dict(ttft_ms=m.stats([x for n in names for x in vectors[n][0]]),
            all_request_mean_tpot_ms_per_output_unit=m.stats([x for n in names for x in vectors[n][1]]))
    pooled = proxy(pool['B'],pool['C500'])
    threshold = .6*pool['B']['ttft_ms']['p99']
    over = sum(x>threshold for n in ['06-R1','07-R1'] for x in vectors[n][0])
    expected = report['target_pooled']
    m.require(m.close(pool['B']['ttft_ms']['p99'],expected['B']['ttft']['p99']) and
              m.close(pool['C500']['ttft_ms']['p99'],expected['R1']['ttft']['p99']) and
              m.close(pool['B']['all_request_mean_tpot_ms_per_output_unit']['mean'],expected['B']['native_tpot_ms']['mean']) and
              m.close(pool['C500']['all_request_mean_tpot_ms_per_output_unit']['mean'],expected['R1']['native_tpot_ms']['mean']) and
              over==expected['over_target']==741, 'local B report arithmetic mismatch')
    for own, expected_pair in zip(pairs,report['target_pairs']):
        m.require(m.close(own['B_P99_ms'],expected_pair['B']['ttft']['p99']) and
                  m.close(own['C500_P99_ms'],expected_pair['R1']['ttft']['p99']) and
                  own['over_target']==expected_pair['over_target'], 'local pair arithmetic mismatch')
    result = dict(status='PASS_INDEPENDENT_LOCAL_B_RECOMPUTE', arms=data, pairs=pairs, pool=pool,
        pooled_comparison=pooled,target_ms=threshold,over_target=over,n=pool['C500']['ttft_ms']['n'],
        original_report=ref(base/'B-PAIRS.json'), evidence=bindings,
        baseline_kind='four-Mock cache-off round_robin gateway B; NOT formal dual-direct D',
        unit='ms per Mock work unit; all native requests equally weighted including replay zero',
        formal_acceptance='NOT_EVALUATED',current_881_source_performance='NOT_EVALUATED_FROM_OLD_BUILD')
    dump(out/'LOCAL-B-RECOMPUTE.json',result)
    return result


def fixtures(out):
    tools = out/'tools'
    tools.mkdir()
    for name in ['formal_bridge.py','recompute.py']:
        shutil.copyfile(ROUTE/'tools'/name,tools/name)
        m.require(m.sha(tools/name)==m.sha(ROUTE/'tools'/name), 'bridge copy mismatch')
    results = []
    # Case mutations are copied independently and all candidate inputs/outputs are retained.
    cases = ['minimum','stretch','zero_replay','missing_metric','wrong_unit','mixed_G_binary',
             'missing_row','duplicate_id','cancelled_request','HTTP_error','aggregate_mismatch',
             'actual_duration60','gzip_magic','wrong_unit_optimized','mixed_G_binary_optimized']
    for name in cases:
        case = out/'bridge-cases'/name
        case.mkdir(parents=True)
        rows_by_role = {}
        for role in ['D','G']:
            ttft,tpot = (100,10) if role=='D' else ((50,6) if name=='stretch' else (60,7))
            rows = []
            for i in range(10):
                per_token = (0 if i<5 else 14) if name=='zero_replay' and role=='G' else tpot
                rows.append(dict(metadata=dict(x_request_id=f'{role}-{i}',was_cancelled=False),
                    trace_data=dict(response_status_code=200,response_headers={'X-Cache-Status':'HIT'} if per_token==0 else {}),
                    metrics={k:dict(value=v,unit=u) for k,v,u in [
                        ('time_to_first_token',ttft,'ms'),('inter_token_latency',per_token,'ms'),
                        ('request_latency',ttft+2*per_token,'ms'),('decode_duration',2*per_token,'ms'),
                        ('output_sequence_length',3,'tokens')]}))
            rows_by_role[role] = rows
        original_rows = copy.deepcopy(rows_by_role)
        if name=='missing_metric': rows_by_role['G'][0]['metrics'].pop('inter_token_latency')
        if name in ['wrong_unit','wrong_unit_optimized']: rows_by_role['G'][0]['metrics']['inter_token_latency']['unit']='ns'
        if name=='missing_row': rows_by_role['G'].pop()
        if name=='duplicate_id': rows_by_role['G'][0]['metadata']['x_request_id']='G-1'
        if name=='cancelled_request': rows_by_role['G'][0]['metadata']['was_cancelled']=True
        if name=='HTTP_error': rows_by_role['G'][0]['trace_data']['response_status_code']=500
        refs = {}
        for role,rows in rows_by_role.items():
            samples,aggregate,raw = (case/(role+s) for s in ['-samples.jsonl','-aggregate.json','-raw.jsonl'])
            encoded = ''.join(json.dumps(x)+'\n' for x in rows).encode()
            samples.write_bytes(gzip.compress(encoded,mtime=0) if name=='gzip_magic' else encoded)
            raw.write_text(''.join(json.dumps(dict(metadata=x['metadata'],status=200))+'\n' for x in original_rows[role]),encoding='utf8')
            agg = dict(aiperf_version='0.13.0',is_complete=True,was_cancelled=False,error_summary=[],
                request_count=dict(unit='requests',avg=10),completed_request_count=dict(unit='requests',avg=10),
                input_config=dict(phases=[dict(concurrency=32,duration=60 if name=='actual_duration60' else 600,grace_period=120)],
                    endpoint=dict(urls=['http://127.0.0.1:1','http://127.0.0.1:2'] if role=='D' else ['http://127.0.0.1:3'])))
            for key in ['time_to_first_token','inter_token_latency']:
                st=m.stats([x['metrics'][key]['value'] for x in original_rows[role]])
                agg[key]=dict(unit='ms',count=10,avg=st['mean'],p50=st['p50'],p95=st['p95'],p99=st['p99'])
            if name=='aggregate_mismatch' and role=='G':agg['time_to_first_token']['p99']=1
            dump(aggregate,agg)
            refs[role]={key:dict(path=str(p),sha256=m.sha(p)) for key,p in
                [('native_samples',samples),('native_aggregate',aggregate),('native_raw',raw)]}
        bridge_arms=[]
        own_arms=[]
        for i,role in enumerate('DGGDDG'):
            binary = 'f'*64 if name in ['mixed_G_binary','mixed_G_binary_optimized'] and i==2 else 'a'*64
            bridge_arms.append(dict(role=role,concurrency=32,dispatch_seconds=600,binary_sha256=binary,
                                    config_sha256='b'*64,native_samples=refs[role]['native_samples']['path']))
            own_arms.append(dict(role=role,invocation_id=f'synthetic-{i}',concurrency=32,dispatch_seconds=600,
                binary_sha256=binary,config_sha256='b'*64,workload_sha256='c'*64,controller_sha256='d'*64,
                source_sha256='e'*64,backend_sha256='0'*64,full_cache_enabled=role=='G',
                topology='dual_direct' if role=='D' else 'full_gateway',**refs[role]))
        dump(case/'bridge-manifest.json',dict(arms=bridge_arms))
        dump(case/'independent-manifest.json',dict(schema='independent-native-acceptance-v1',synthetic=True,arms=own_arms))
        argv=[sys.executable,'-B']+(['-O'] if name.endswith('_optimized') else [])+[
            str(tools/'formal_bridge.py'),'evaluate',str(case/'bridge-manifest.json'),'--out',str(case/'bridge-result.json')]
        process=subprocess.run(argv,capture_output=True,text=True,encoding='utf8',timeout=15)
        (case/'stdout.txt').write_text(process.stdout,encoding='utf8')
        (case/'stderr.txt').write_text(process.stderr,encoding='utf8')
        independent_error=None
        try:own=m.evaluate(case/'independent-manifest.json')
        except (ValueError,OSError,KeyError,TypeError) as error:
            independent_error=str(error);own=dict(status='INVALID_EVIDENCE',error=independent_error)
        dump(case/'independent-result.json',own)
        bridge=m.read(case/'bridge-result.json') if (case/'bridge-result.json').exists() else None
        expected_pass=name not in ['missing_metric','wrong_unit','mixed_G_binary','gzip_magic']
        expected_independent=name in ['minimum','stretch','zero_replay','gzip_magic']
        m.require((process.returncode==0)==expected_pass,'unexpected original bridge outcome: '+name)
        m.require((independent_error is None)==expected_independent,'unexpected independent evaluator outcome: '+name)
        if name=='zero_replay':
            m.require(bridge['pairs'][0]['G_mean_TPOT']==7 and own['pairs'][0]['G_mean_TPOT']==7,
                      'replay zeros were removed from denominator')
        item=dict(case=name,synthetic=True,command=argv,original_exit=process.returncode,
                  original_result_present=bridge is not None,original_minimum=bridge.get('all_pairs_minimum') if bridge else None,
                  independent_valid=independent_error is None,independent_error=independent_error,
                  expected_outcomes_pass=True)
        results.append(item)
    dump(out/'BRIDGE-QA.json',dict(status='PASS_ALL_EXPECTED_QA_OUTCOMES',cases=results,
        source_copies={name:ref(tools/name) for name in ['formal_bridge.py','recompute.py']},
        findings=['Original bridge checks normal unit and same G binary with assert; -O disables these gates',
                  'Original bridge accepts missing/duplicate/error/cancelled request evidence, aggregate mismatch and actual native60s when manifest says600',
                  'Original bridge cannot read gzip-by-magic JSONL; independent evaluator can',
                  'Both include native replay-zero TPOT in arithmetic denominator',
                  'All outcomes are synthetic/offline; neither evaluator proves owner admission']))
    return results


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=ROOT/('run-'+str(time.time_ns())))
    args=parser.parse_args()
    out=args.out.resolve()
    m.require(out.is_relative_to(ROOT),'output escaped incremental acceptance directory')
    out.mkdir(exist_ok=False)
    critical=[OWNER/'load-ledger.jsonl',OWNER/'c32-final-restart-seal-r13/runs/invocation-b7e4c0a95d31f2687ac40e1b93d5f726.json',
              OWNER/'c32-final-restart-seal-r13/runs/actual-user-decision-record.json']
    before={str(p):ref(p) for p in critical}
    latest=identity(out)
    local=local_B(out)
    cases=fixtures(out)
    after={str(p):ref(p) for p in critical}
    m.require(before==after,'owner critical inputs changed; no current admission conclusion')
    result=dict(status='COMPLETE_INCREMENTAL_OFFLINE_QA',at_utc=datetime.now(timezone.utc).isoformat(),
        formal_admission='NO_GO',formal_load_started=0,services_started=0,ledger_writes=0,authorization_writes=0,
        critical_before=before,critical_after=after,owner_critical_bytes_unchanged=True,
        latest_binary=latest['binary']['sha256'],old_B_pooled=local['pooled_comparison'],
        original_bridge_cases=len(cases),all_expected_cases_pass=True,
        source_scope='881 source identity only; original B/C500 data uses older a78aa build',
        unchanged_formal_blockers=['new final source/config/controller binding','global local-load settlement',
            'current complete inventory/growth/continuous resource bounds','explicit exclusive window and stable memory gate',
            'new one-shot authorization tied to new nonce/roots','new formal DG/GD/DG receipt chain'])
    dump(out/'RECEIPT.json',result)
    print(json.dumps(dict(status=result['status'],out=str(out),cases=len(cases),formal_admission='NO_GO'),ensure_ascii=False))


if __name__=='__main__':
    main()
