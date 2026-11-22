"""Verify raw native HTTP evidence, source deliveries, immutable banks and health."""
import argparse
from collections import Counter, defaultdict
from common import ROOT, read, rows, digest, save
from runner import dataset, binding, collect_metrics
from native_run_yaml_v4 import verify_native, file_sha, PLANROOT

def reconcile(run):
    seal=verify_native();plan=read(PLANROOT/'PLAN.json');inputs,seeds,gold,mapping=dataset()
    root=ROOT/'native/runs'/run;batch=read(root/'BATCH.json')
    if batch['status']!='COMPLETE' or batch['native_seal_sha256']!=seal:raise ValueError('incomplete or mismatched native batch')
    results={}
    for arm in plan['arms']:
        name=arm['name'];folder=root/name;b=binding(name);receipt=read(folder/'RUN.json');closed=read(folder/'CLOSED.json')
        if receipt['status']!='COMPLETE' or not closed['success'] or not closed['all_terminal'] or closed['any_forced']:
            raise ValueError('arm did not complete with ordinary process closure')
        if receipt['native_seal_sha256']!=seal or receipt['binding_sha256']!=file_sha(ROOT/'candidates'/name/'BINDING.json'):
            raise ValueError('native evaluator/candidate mismatch')
        if receipt['input_seal_sha256']!=file_sha(ROOT/'public/SEAL.json'):raise ValueError('input mismatch')
        observed=rows(folder/'query/observations.jsonl');seed_rows=rows(folder/'seed/observations.jsonl')
        if receipt['observations_sha256']!=file_sha(folder/'query/observations.jsonl') or receipt['seed_observations_sha256']!=file_sha(folder/'seed/observations.jsonl'):
            raise ValueError('observation drift')
        for phase,records in [('query',observed),('seed',seed_rows)]:
            for r in records:
                if 'raw_file' not in r:continue
                path=(folder/phase/r['raw_file']).resolve()
                if not path.is_relative_to((folder/phase/'raw').resolve()):raise ValueError('raw path escape')
                raw=path.read_bytes()
                if digest(raw)!=r['raw_sha256']:raise ValueError('raw HTTP drift')
                if r.get('complete'):
                    choice=__import__('json').loads(raw)['choices'][0]
                    if choice.get('finish_reason')!='stop' or choice['message']['content']!=r['answer']:raise ValueError('decoded HTTP mismatch')
        metrics=collect_metrics(inputs,gold,observed,mode='http')
        seed_ids={s['id'] for s in seeds}
        if len(seed_rows)!=60 or {s['id'] for s in seed_rows}!=seed_ids:raise ValueError('seed denominator mismatch')
        seed_errors=[s for s in seed_rows if not s.get('complete') or s.get('answer')!=gold[s['id']]['answer'] or s.get('cache_status') not in ('MISS','BYPASS')]
        origin=rows(folder/'origin-audit.jsonl');by_id=defaultdict(list)
        for record in origin:by_id[record.get('request_id')].append(record)
        missing=[]
        for item in inputs:
            r=next(r for r in observed if r['id']==item['id'])
            if r.get('complete') and not r.get('error') and r.get('cache_status') not in ('HIT','MERGED'):
                expected_key=digest(dict(model=item['request']['model'],messages=item['request']['messages']))
                before=r.get('origin_received_before',-1);after=r.get('origin_received_after',-1)
                if not any(o['status']=='completed' and o.get('question_sha256')==expected_key and before<o['sequence']<=after for o in origin):
                    missing.append(item['id'])
        for role in ('seed','readonly'):
            close=read(folder/('gateway-'+role+'-closed.json'))
            if not close.get('strict_shutdown_pass'):raise ValueError('strict zero-queue shutdown missing')
        judge=read(folder/'judge/audit/closed.json')
        if judge.get('state')!='CLOSED' or judge.get('all_checks_pass') is not True:raise ValueError('judge audit or shutdown failed')
        if judge['request_log_sha256']!=file_sha(folder/'judge/audit/requests.jsonl'):raise ValueError('judge audit drift')
        origin_status=read(folder/'origin-final-status.json')
        if origin_status['active']!=0:raise ValueError('origin not drained')
        if digest(read(folder/'INITIAL-BANK.json'))!=digest(read(folder/'FINAL-BANK.json')):raise ValueError('bank mutated during read-only terminal')
        stats=read(folder/'query-final-stats.json')
        if stats.get('stores',0) or stats['semantic_l3'].get('stores',0) or any(stats.get('layer_hits',{}).values()):raise ValueError('terminal cache learning/promotion')
        metrics.update(seed_errors=seed_errors,seed_denominator=60,origin_delivery_evidence_missing=missing,
            origin_audit_sha256=file_sha(folder/'origin-audit.jsonl'),observations_sha256=receipt['observations_sha256'],
            binding=b,initial_point_count=len(read(folder/'INITIAL-BANK.json')),strict_shutdown_pass=True)
        metrics['safety_pass']=metrics['safety_pass'] and not seed_errors and not missing and origin_status['invalid']==0
        results[name]=metrics
    baseline=results[plan['arms'][0]['name']];candidate=results[plan['arms'][1]['name']]
    loss=baseline['utility']['rate']-candidate['utility']['rate']
    utility=candidate['utility']['nonzero_coverage_pass'] and loss<=.05+1e-12
    health=not batch['any_forced'] and all(c['terminal'] and not c['forced'] for c in batch['closures'])
    safety=candidate['safety_pass']
    return dict(status='PASS' if utility and safety and health else 'FAIL',run=run,mode='NATIVE_HTTP_CLOSED_SYNTHETIC_ORIGIN',
        native_seal_sha256=seal,input_seal_sha256=file_sha(ROOT/'public/SEAL.json'),arms=results,
        safety_pass=safety,utility_pass=utility,health_pass=health,nonexact_rate_loss=loss,formal_performance='NOT_TESTED',
        boundary='Real v7 gateway/BGE/reranker/Qdrant; inherited cyclic judge is synthetic and text-independent; origin is a closed exact oracle. No real-model hallucination or formal D/G performance claim.')

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);p.add_argument('--publish',action='store_true');args=p.parse_args()
    result=reconcile(args.run)
    if args.publish:
        save(ROOT/'native/reports'/(args.run+'.json'),result)
        public={k:v for k,v in result.items() if k!='arms'};public['arms']={}
        for name,arm in result['arms'].items():
            public['arms'][name]={k:v for k,v in arm.items() if k not in ('errors','seed_errors','origin_delivery_evidence_missing')}
            public['arms'][name]['seed_error_count']=len(arm['seed_errors'])
            public['arms'][name]['origin_evidence_missing_count']=len(arm['origin_delivery_evidence_missing'])
        save(ROOT/'public'/('NATIVE-'+args.run+'.json'),public)
        lines=['# 原生泛化留出 '+args.run,'',f"结论：{result['status']}；安全={result['safety_pass']}，效用={result['utility_pass']}，健康={result['health_pass']}。",'',
            '|设置/分类|请求数|正确L3|正确精确|误答案复用|禁止复用|安全回源|异常|','|---|---:|---:|---:|---:|---:|---:|---:|']
        for name,arm in result['arms'].items():
            for category,c in arm['counts'].items():
                if category!='ALL' and not category.startswith('category/'):continue
                keys=['total','correct_l3_hit','correct_exact_hit','wrong_answer_reuse','forbidden_reuse','safe_origin','errors']
                lines.append('|'+name+'/'+category+'|'+'|'.join(str(c.get(k,0)) for k in keys)+'|')
        lines+=['',result['boundary'],'','完整逐族/逐类交叉计数、候选/配置/原始证据SHA见同名JSON。逐题输入、GT与错误保留在评测侧。']
        with (ROOT/'public'/('NATIVE-'+args.run+'.md')).open('x',encoding='utf-8') as stream:stream.write('\n'.join(lines)+'\n')
    print(__import__('json').dumps({k:v for k,v in result.items() if k!='arms'},ensure_ascii=True))

if __name__=='__main__':main()
