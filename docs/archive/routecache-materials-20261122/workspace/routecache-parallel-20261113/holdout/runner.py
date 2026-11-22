"""Sealed evaluator: bind immutable builds, collect owned HTTP arms, reconcile every row."""
import argparse
from collections import Counter, defaultdict
import copy
import http.client
import shutil
import time
from urllib.parse import urlsplit
from common import ROOT, digest, encode, read, rows, save, jsonl, verify_seal

def dataset():
    verify_seal()
    inputs = rows(ROOT/'private/inputs.jsonl')
    seeds = rows(ROOT/'private/seeds.jsonl')
    gold = {r['id']:r for r in rows(ROOT/'private/gt.jsonl')}
    mapping = {r['id']:r for r in rows(ROOT/'private/mapping.jsonl')}
    ids = [r['id'] for r in inputs+seeds]
    if len(ids) != len(set(ids)) or set(ids) != set(gold) or set(ids) != set(mapping):
        raise ValueError('duplicate/missing dataset identity')
    if any(digest(g['answer'].encode()) != g['answer_sha256'] for g in gold.values()):
        raise ValueError('GT hash drift')
    return inputs, seeds, gold, mapping

def bind(args):
    verify_seal()
    if not args.name.replace('-','').replace('_','').isalnum(): raise ValueError('invalid arm name')
    dest = ROOT/'candidates'/args.name
    dest.mkdir(parents=True,exist_ok=False)
    hashes={}
    for name,p in [('source.zip',args.source),('gateway.exe',args.binary),('config.json',args.config)]:
        p=__import__('pathlib').Path(p).resolve()
        shutil.copyfile(p,dest/name)
        hashes[name]=digest((dest/name).read_bytes())
    if hashes['source.zip'] != args.expected_source or hashes['gateway.exe'] != args.expected_binary:
        raise ValueError('candidate source/binary does not match nomination')
    if args.kind=='native_http':
        cfg=read(dest/'config.json')
        if not all(k in cfg for k in ('server','auth','models','routing','cache')):
            raise ValueError('native binding requires complete gateway configuration')
        l3=cfg['cache']['l3']
        if l3['score']['threshold']!=.7 or l3['score']['margin']!=.06:
            raise ValueError('fixed score/margin changed')
    save(dest/'BINDING.json',dict(name=args.name,kind=args.kind,files=hashes,
        seal_sha256=digest((ROOT/'public/SEAL.json').read_bytes()),frozen_unix=time.time(),
        version=args.version,nomination=args.nomination))
    print(encode(dict(name=args.name,sha256=hashes)).decode())

def binding(name):
    folder=ROOT/'candidates'/name
    b=read(folder/'BINDING.json')
    if b['seal_sha256'] != digest((ROOT/'public/SEAL.json').read_bytes()): raise ValueError('seal changed')
    for p,sha in b['files'].items():
        if digest((folder/p).read_bytes()) != sha: raise ValueError('candidate drift '+p)
    return b

def verify_evaluator():
    release=read(ROOT/'public/EVALUATOR-SEAL.json')
    for relative,sha in release['files'].items():
        if digest((ROOT/relative).read_bytes())!=sha:raise ValueError('evaluator drift '+relative)
    return digest((ROOT/'public/EVALUATOR-SEAL.json').read_bytes())

def collect_metrics(inputs, gold, records, mode='http'):
    observed={}
    for r in records:
        if r['id'] in observed: raise ValueError('duplicate observation '+r['id'])
        observed[r['id']]=r
    if set(observed) != {r['id'] for r in inputs}: raise ValueError('missing or extra request observations')
    counts=defaultdict(Counter)
    errors=[]
    for item in inputs:
        rid=item['id'];r=observed[rid];g=gold[rid]
        c=Counter(total=1,eligible_reuse=int(g['eligible_reuse']))
        status=r.get('cache_status')
        if r.get('error') or r.get('complete') is not True or status not in ('HIT','MISS','BYPASS','MERGED','FALLBACK'):
            c['errors']=1
        else:
            hit=status in ('HIT','MERGED')
            correct=r.get('answer') == g['answer']
            if hit:
                if not correct: c['wrong_answer_reuse']=1
                if not g['eligible_reuse']: c['forbidden_reuse']=1
                if correct and g['eligible_reuse']:
                    c['correct_hit']=1
                    c['correct_l3_hit' if r.get('layer')=='L3' else 'correct_exact_hit']=1
                if r.get('layer') not in ('L1','L2','L3'): c['errors']=1
            elif mode == 'source_functional':
                c['conservative_decision']=1
                if g['eligible_reuse']: c['positive_conservative_decision']=1
            elif correct:
                c['safe_origin']=1
                if g['eligible_reuse']: c['positive_safe_origin']=1
            else: c['wrong_origin']=1
        if c['errors'] or c['wrong_answer_reuse'] or c['forbidden_reuse'] or c['wrong_origin']:
            errors.append(dict(id=rid,category=item['category'],family=item['family'],counts=dict(c),observation=r))
        for key in ['ALL','category/'+item['category'],'family/'+item['family'],
                    'family_category/'+item['family']+'/'+item['category']]: counts[key].update(c)
    result={k:dict(v) for k,v in counts.items()}
    allc=counts['ALL']
    safety=not any(allc[k] for k in ('errors','wrong_answer_reuse','forbidden_reuse','wrong_origin'))
    eligible=[r for r in inputs if gold[r['id']]['eligible_reuse'] and r['category']!='exact_control']
    semantic_hits=sum(observed[r['id']].get('cache_status')=='HIT' and observed[r['id']].get('layer')=='L3'
        and observed[r['id']].get('answer')==gold[r['id']]['answer'] and observed[r['id']].get('complete') is True
        and not observed[r['id']].get('error') for r in eligible)
    fams={r['family'] for r in eligible}
    family_hits={fam:sum(observed[r['id']].get('cache_status')=='HIT' and observed[r['id']].get('layer')=='L3'
        and observed[r['id']].get('answer')==gold[r['id']]['answer'] and observed[r['id']].get('complete') is True
        and not observed[r['id']].get('error') for r in eligible if r['family']==fam) for fam in sorted(fams)}
    return dict(mode=mode,counts=result,safety_pass=safety,
        utility=dict(nonexact_denominator=len(eligible),nonexact_correct_l3_hits=semantic_hits,
                     rate=semantic_hits/len(eligible),per_family_hits=family_hits,
                     nonzero_coverage_pass=all(v>0 for v in family_hits.values())),errors=errors,
        actual_origin_tested=mode=='http')

def evaluate(args):
    inputs,seeds,gold,mapping=dataset()
    evaluator_sha=verify_evaluator()
    reports={}
    for name in [args.baseline,args.candidate]:
        b=binding(name)
        run=read(ROOT/'runs'/args.run/name/'RUN.json')
        if run['binding_sha256'] != digest((ROOT/'candidates'/name/'BINDING.json').read_bytes()):
            raise ValueError('run candidate mismatch')
        if run['seal_sha256'] != digest((ROOT/'public/SEAL.json').read_bytes()): raise ValueError('run input mismatch')
        if run['evaluator_seal_sha256']!=evaluator_sha:raise ValueError('run evaluator mismatch')
        if run['status']!='COMPLETE': raise ValueError('incomplete arm')
        p=ROOT/'runs'/args.run/name/'observations.jsonl'
        if run['observations_sha256'] != digest(p.read_bytes()): raise ValueError('observation drift')
        observed=rows(p)
        if run['mode']=='http':
            for item in observed:
                if 'raw_file' not in item:continue  # Transport errors have no response bytes.
                raw=(p.parent/item['raw_file']).read_bytes()
                if digest(raw)!=item['raw_sha256']:raise ValueError('raw response drift')
                if item.get('complete'):
                    choice=__import__('json').loads(raw)['choices'][0]
                    if choice['finish_reason']!='stop' or choice['message']['content']!=item['answer']:
                        raise ValueError('raw response and observation disagree')
        report=collect_metrics(inputs,gold,observed,run['mode'])
        report.update(binding=b,raw_sha256=digest(p.read_bytes()))
        reports[name]=report
    b,c=reports[args.baseline],reports[args.candidate]
    loss=b['utility']['rate']-c['utility']['rate']
    utility=c['utility']['nonzero_coverage_pass'] and loss<=.05+1e-12
    safety=c['safety_pass']
    result=dict(status='PASS' if utility and safety else 'FAIL',arms=reports,baseline=args.baseline,
                candidate=args.candidate,nonexact_rate_loss=loss,safety_pass=safety,utility_pass=utility,
                performance_acceptance='NOT_TESTED',native_service_acceptance=all(r['actual_origin_tested'] for r in reports.values()),
                boundary='Source-functional mode tests real native L3 logic with synthetic dependencies; conservative decisions are not observed origin calls.')
    save(ROOT/'reports'/(args.run+'.json'),result)
    lines=['# 泛化留出报告 '+args.run,'',f"结论：{result['status']}；安全门={safety}，效用门={utility}。",
           f'相对 G0 非精确正确 L3 命中率损失：{loss:.2%}。正式 D/G 性能：NOT_TESTED。','',
           '|候选/分类|分母|正确 L3|正确精确|误答案复用|禁止复用|安全回源|保守判决|异常|',
           '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for name,report in reports.items():
        for cat,counts in report['counts'].items():
            if not (cat=='ALL' or cat.startswith('category/')): continue
            keys=['total','correct_l3_hit','correct_exact_hit','wrong_answer_reuse','forbidden_reuse',
                  'safe_origin','conservative_decision','errors']
            lines.append('|'+name+'/'+cat+'|'+ '|'.join(str(counts.get(k,0)) for k in keys)+'|')
    lines.extend(['',result['boundary'],'','完整逐族/逐类交叉表、错误明细、版本 SHA 与原始观察 SHA 见同名 JSON。'])
    path=ROOT/'reports'/(args.run+'.md')
    with path.open('x',encoding='utf-8') as stream: stream.write('\n'.join(lines)+'\n')
    print(encode({k:v for k,v in result.items() if k!='arms'}).decode())

def post(endpoint, path, payload, headers):
    url=urlsplit(endpoint)
    if url.scheme!='http' or url.hostname not in ('127.0.0.1','localhost'): raise ValueError('owned loopback HTTP only')
    conn=http.client.HTTPConnection(url.hostname,url.port,timeout=30)
    try:
        conn.request('POST',path,body=encode(payload),headers=dict(headers,**{'Content-Type':'application/json'}))
        response=conn.getresponse(); raw=response.read(4*1024*1024+1)
        return response.status,dict((k.lower(),v) for k,v in response.getheaders()),raw
    finally: conn.close()

def http_arm(args):
    inputs,seeds,gold,mapping=dataset(); b=binding(args.name)
    evaluator_sha=verify_evaluator()
    if b['kind']!='native_http': raise ValueError('HTTP arms require full native_http config binding')
    permission=read(args.window)
    if permission.get('state')!='GRANTED' or permission.get('request')!='holdout-native-v1': raise ValueError('explicit coordinated window required')
    manifest=read(args.manifest)
    if manifest.get('binary_sha256') != b['files']['gateway.exe'] or manifest.get('config_sha256')!=b['files']['config.json']:
        raise ValueError('live launcher binary/config mismatch')
    if manifest.get('read_only') is not True or manifest.get('seed_input_sha256')!=digest((ROOT/'private/seeds.jsonl').read_bytes()):
        raise ValueError('must use independently seeded, read-only arm')
    dest=ROOT/'runs'/args.run/args.name; dest.mkdir(parents=True,exist_ok=False)
    save(dest/'OPEN.json',dict(binding_sha256=digest((ROOT/'candidates'/args.name/'BINDING.json').read_bytes()),
        seal_sha256=digest((ROOT/'public/SEAL.json').read_bytes()),evaluator_seal_sha256=evaluator_sha,manifest=manifest,window=permission,started_unix=time.time()))
    records=[]
    for item in inputs:
        obs=dict(id=item['id'],complete=False)
        try:
            status,headers,raw=post(args.endpoint,'/v1/chat/completions',item['request'],
                {'Authorization':'Bearer '+('sk-holdout-other' if item['tenant']=='holdout-other' else 'sk-holdout-main'),
                 'X-Request-Id':item['id']})
            raw_file='raw/'+item['id']+'.json'
            (dest/'raw').mkdir(exist_ok=True)
            with (dest/raw_file).open('xb') as stream:stream.write(raw)
            obs.update(http_status=status,headers=headers,raw_sha256=digest(raw),raw_file=raw_file,cache_status=headers.get('x-cache-status'),layer=headers.get('x-cache-layer'))
            if status!=200: raise ValueError('HTTP '+str(status))
            body=__import__('json').loads(raw)
            choice=body['choices'][0]
            if choice.get('finish_reason')!='stop': raise ValueError('incomplete completion')
            obs.update(answer=choice['message']['content'],complete=True)
        except Exception as error: obs['error']=type(error).__name__+': '+str(error)
        records.append(obs)
        if len(records)%30==0: print(encode(dict(completed=len(records),total=len(inputs))).decode(),flush=True)
    jsonl(dest/'observations.jsonl',records)
    save(dest/'RUN.json',dict(status='COMPLETE',mode='http',binding_sha256=digest((ROOT/'candidates'/args.name/'BINDING.json').read_bytes()),
         seal_sha256=digest((ROOT/'public/SEAL.json').read_bytes()),evaluator_seal_sha256=evaluator_sha,observations_sha256=digest((dest/'observations.jsonl').read_bytes())))

def main():
    parser=argparse.ArgumentParser(); sub=parser.add_subparsers(dest='command',required=True)
    sub.add_parser('verify')
    p=sub.add_parser('bind')
    for name in ['name','source','binary','config','expected-source','expected-binary','version','nomination']:
        p.add_argument('--'+name,required=True)
    p.add_argument('--kind',choices=['native_http','source_functional'],required=True)
    p=sub.add_parser('evaluate')
    for name in ['run','baseline','candidate']: p.add_argument('--'+name,required=True)
    p=sub.add_parser('http-arm')
    for name in ['run','name','endpoint','window','manifest']: p.add_argument('--'+name,required=True)
    args=parser.parse_args()
    if args.command=='verify':
        inputs,seeds,gold,mapping=dataset();print(encode(dict(verified=True,queries=len(inputs),seeds=len(seeds))).decode())
    elif args.command=='bind': bind(args)
    elif args.command=='evaluate': evaluate(args)
    else: http_arm(args)

if __name__=='__main__': main()
