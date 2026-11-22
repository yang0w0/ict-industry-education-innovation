"""Offline C64 config fact/returned content audit, separate from performance."""
import argparse
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ORACLE = HERE.parent / 'config-fact-audit/audit_config_facts.py'
spec = importlib.util.spec_from_file_location('config_facts', ORACLE)
oracle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(oracle)


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read(path):
    return json.loads(Path(path).read_text('utf-8'))


def lines(path):
    with Path(path).open(encoding='utf-8') as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def audit(root):
    output = root/'config-factual-quality'
    output.mkdir(exist_ok=False)
    manifest = read(root/'manifest.json')
    inputs = {r['session_id']:r['payload'] for r in lines(manifest['inputs_path'])}
    labels = {r['session_id']:r for r in lines(manifest['labels_path'])}
    assert sha(manifest['inputs_path']) == manifest['inputs_sha256']
    assert sha(manifest['labels_path']) == manifest['labels_sha256']
    total, facts, windows = Counter(), [], []
    with (output/'returns.jsonl').open('x',encoding='utf-8') as out:
        for arm in manifest['arms']:
            if not arm['semantic']:
                continue
            folder=root/'runs'/arm['name'];config_path=root/'configs'/(arm['name']+'.json')
            config=read(config_path);assert sha(config_path)==manifest['config_sha256'][arm['name']]
            receipt=read(folder/'receipt.json');assert receipt['state']=='complete'
            processes=read(folder/'processes.json');gateway=next(p for p in processes if p['name']=='gateway')
            assert Path(gateway['args'][gateway['args'].index('-config')+1]).resolve()==config_path.resolve()
            collection=folder/'qdrant/storage_path/collections/module_ablation_c128_v1/config.json'
            vector=read(collection);audited={r['session_id']:r for r in read(folder/'requests-audited.json')}
            native={r['metadata']['conversation_id']:r for r in lines(folder/'aiperf/profile_export.jsonl')
                    if r['metadata'].get('benchmark_phase')=='profiling'}
            values={'S1':config['cache']['l2']['ttl_seconds'],'S2':vector['params']['vectors']['size'],
                    'S3':config['cache']['l3']['rerank_candidates'],'S4':config['cache']['l1']['max_entries']}
            assert values=={'S1':1800,'S2':512,'S3':2,'S4':10000}
            facts.append(dict(window=arm['name'],facts=values,config_path=str(config_path),config_sha256=sha(config_path),
                actual_collection_path=str(collection),actual_collection_sha256=sha(collection),l2_driver=config['cache']['l2']['driver'],
                scope='L2 TTL; actual vector dimensions; gateway candidate cap; configured L1 ceiling. Memory does not prove shared replicas.'))
            stats=Counter();seen=set()
            for raw in lines(folder/'aiperf/profile_export_raw.jsonl'):
                meta=raw['metadata']
                if meta.get('benchmark_phase')!='profiling':
                    continue
                sid=meta['conversation_id'];assert sid not in seen;seen.add(sid)
                if labels[sid]['cohort']!='REPEAT':
                    continue
                prior=audited[sid];answer,packets=oracle.captured_data_answer(raw)
                assert oracle.js(raw['payload'])==oracle.js(inputs[sid])
                assert oracle.sha(answer.encode())==prior['output_sha256'] and prior['success']
                headers={k.lower():v for k,v in native[sid]['trace_data']['response_headers'].items()}
                assert headers['x-request-id']==prior['request_id']
                assert headers['x-cache-status']==prior['cache_status']
                assert headers.get('x-cache-layer','')==prior['cache_layer']
                question=raw['payload']['messages'][0]['content'];fact=oracle.fact_question(question)
                assert oracle.sha(question.encode())==labels[sid]['prompt_sha256']
                grade=oracle.grade(answer)
                row=dict(window=arm['name'],session_id=sid,request_id=prior['request_id'],fact_id=fact,
                    expected_config_value=values.get(fact),cache_status=prior['cache_status'],cache_layer=prior['cache_layer'],
                    content_sha256=prior['output_sha256'],packets=packets,alignment='PASS',**grade)
                out.write(json.dumps(row,ensure_ascii=False)+'\n')
                stats['repeat']+=1;stats[grade['factual_quality']]+=1
                if prior['cached']:
                    stats['cached_repeat']+=1;stats['cached_'+grade['factual_quality']]+=1
                if prior['cache_status']=='HIT' and prior['cache_layer']=='L3':
                    stats['l3_hit_repeat']+=1;stats['l3_hit_'+grade['factual_quality']]+=1
            assert len(seen)==len(audited)==len(native)
            assert stats['repeat']==sum(r['cohort']=='REPEAT' for r in audited.values())
            windows.append(dict(window=arm['name'],**stats));total.update(stats)
    result=dict(schema='c64-independent-factual-quality-v1',status='FAIL_FACTUAL_ANSWER_QUALITY' if total['FAIL'] else 'UNKNOWN',
        binding='PASS',counts=dict(total),windows=windows,facts=facts,oracle_sha256=sha(ORACLE),auditor_sha256=sha(__file__),
        manifest_sha256=sha(root/'manifest.json'),captured_returns_sha256=sha(output/'returns.jsonl'),
        cache_matching_correctness='UNKNOWN_NO_NATIVE_SELECTED_POINT_BINDING',real_model_performance='NOT_RUN',
        limits='Factual answer failure is not cache mismatch rate. Classifier rejects unchanged generic Mock filler; arbitrary prose stays UNKNOWN. No output, label, denominator or expected_answer_id changed.',
        service_starts=0,http_requests=0)
    with (output/'report.json').open('x',encoding='utf-8') as out:json.dump(result,out,ensure_ascii=False,indent=2);out.write('\n')
    print(json.dumps({'status':result['status'],'counts':dict(total),'windows':len(windows)},ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('root',type=Path);audit(parser.parse_args().root.resolve())
