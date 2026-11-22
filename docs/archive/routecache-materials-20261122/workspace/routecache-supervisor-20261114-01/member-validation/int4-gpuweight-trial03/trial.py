"""One authorized single-factor ABBA, fresh ordinary banks, no retry."""
import collections,copy,hashlib,json,os,shutil,socket,sys,time,traceback
from pathlib import Path
import base as c
T=Path(__file__).resolve().parent;M=T.parent;TEAM=M.parent
def save(n,x):
    p=T/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def pair(a,b):
    measures=dict(P99_improvement=1-b['TTFT_ms']['p99']/a['TTFT_ms']['p99'],all_request_TPOT_ratio=b['all_request_TPOT_ms']['mean']/a['all_request_TPOT_ms']['mean'],origin_TPOT_ratio=b['origin_TPOT_ms']['mean']/a['origin_TPOT_ms']['mean'],origin_ITL_ratio=b['origin_ITL_ms']['mean']/a['origin_ITL_ms']['mean'],RPS_ratio=b['RPS']/a['RPS'])
    gates=dict(P99_gt_2pct=measures['P99_improvement']>.02,all_request_TPOT_le_1p02=measures['all_request_TPOT_ratio']<=1.02,origin_TPOT_le_1p02=measures['origin_TPOT_ratio']<=1.02,origin_ITL_le_1p02=measures['origin_ITL_ratio']<=1.02,RPS_ge_p98=measures['RPS_ratio']>=.98,quality=all(x['status']=='PASS_ENGINEERING_ONLY' and x['errors']==x['wrong_reuse']==x['NEW_reuse']==0 for x in (a,b)))
    return dict(control=a['arm'],candidate=b['arm'],metrics=measures,gates=gates,passed=all(gates.values()),samples=dict(A=a['n'],B=b['n']))
def prepare():
    hand=c.read(TEAM/'member-routing/int4-gpuweight-v1/config-handoff.json');decision=TEAM/'int4-gpuweight-trial03-decision.json'
    configs={}
    for v in ('A','B'):
        p=Path(hand[v]['file']);assert c.sha(p)==hand[v]['sha256'];shutil.copy2(p,T/(v+'.json'));configs[v]=c.read(p)
    assert c.diff(configs['A'],configs['B'])==[dict(pointer='/routing/output_pools/weights/medium/gpu',before=.22,after=0)]
    defaults=dict(gpu=.22,concurrency=.22,ewma_ttft=.2,queue=.13,context_mismatch=.13,prefix_affinity=.2,tpot=.05,decode_queue=.05,decode_tokens=0,long_request=0)
    assert configs['A']['routing']['output_pools']['weights']['medium']==defaults
    assert c.diff(c.read(M/'int4-dg-diagnostic01/G0.json'),configs['A'])==[dict(pointer='/routing/output_pools/weights',before=None,after=dict(medium=defaults))]
    pins={c.AS/'bin/gateway.exe':'9e0eafd2d05f7e123b0a7506833bd56cc682d389a97722ce72bb2d9b25196b6b',c.NATIVE/'bin/shared-gpu.exe':'3c7b09c198db79a0dc8fc559348fa71ce47a8901112f9813345e8cb539c3b814',c.NATIVE/'profiles/qwen38-27b-2xa100-int4.json':'d1dc03b16cd2543bf2b3e31035953a76ef2eae8d4a231753c4a5691493a967e8',c.AS/'inputs/source.zip':'724d72ab934febe7a2ec2c73d1b0faf4f4082e240cfc1c156cd663454f997985',c.AS/'inputs/inputs.jsonl':'62af4a2b35902adcaa381db9625706380421c1c4853c93ed8140a1d5b440bb98',c.AS/'inputs/labels.jsonl':'8db1ce143a8fc705391ab09e6e3176306775b02cd32433103c690eddbcbf89c0',c.h.OLD/'banks/INITIAL-RECEIPT.json':'9f3eeda76d6f20329e6565c840233e68ef6d34354c583b9e09aa2a320ceeb152',c.AS/'bin/llama-server.exe':'997a4cd6e70d517f51e3200ee39ece05a66b6c3b4e5aee10516ee6c5bf4ea425',c.AS/'bin/qdrant.exe':'2a19ab4fa3d127a320f5231e86228174c793d193e0d2ff1507079e3b50a65979',c.AS/'models/bge-small-zh-v1.5-f16.gguf':'ab9b81d9cd329c712eee379cf0068eabe6a5e2a01d0def61535eba9384085e2c',c.AS/'models/bge-reranker-base-q4_k_m.gguf':'81d6607342e05c28f2f80019bd889d90e2145918b9766f1146f4785c961b401a'}
    for p,d in pins.items():assert c.sha(p)==d,str(p)
    original=c.read(c.NATIVE/'profiles/qwen38-27b-2xa100-int4.json');runtime=c.read(T/'profile/qwen38-27b-2xa100-int4.json');expected=copy.deepcopy(original)
    for i,r in enumerate(expected['replicas']):r['listen']=f'127.0.0.1:{c.PORTS[i]}'
    assert runtime==expected
    for cfg in configs.values():
        assert cfg['routing']['ttft_normalize_ms']==3000 and cfg['routing']['log_decisions'] is False
        assert cfg['cache']['read_only'] is False and cfg['cache']['l3']['sync_budget_ms']==1000 and cfg['cache']['l3']['query_memo']==dict(enabled=False)
    inputs=[json.loads(l) for l in (c.AS/'inputs/inputs.jsonl').read_text('utf-8').splitlines()];labels=[json.loads(l) for l in (c.AS/'inputs/labels.jsonl').read_text('utf-8').splitlines()]
    assert len(inputs)==len(labels)==65536
    digest=hashlib.sha256()
    for x in inputs:
        p=x['payload'];assert p['model']=='test-retrieval-opt' and p['max_tokens']==128 and 'mock_input_units' not in p
        digest.update(c.canon({k:v for k,v in p.items() if k!='model'})+b'\n')
    save('intake.json',dict(decision_sha256=c.sha(decision),handoff_sha256=c.sha(TEAM/'member-routing/int4-gpuweight-v1/config-handoff.json'),pins={str(p):d for p,d in pins.items()},config_SHA={v:c.sha(T/(v+'.json')) for v in configs},single_factor_diff=c.diff(configs['A'],configs['B']),runtime_profile_sha256=c.sha(T/'profile/qwen38-27b-2xa100-int4.json'),profile_rebinding=c.diff(original,runtime),nonmodel_ordered_payload_sha256=digest.hexdigest(),runtime_config_rebinding=[],all_runtime_addresses_same_as_G0=True,bank_paths_owned_by_qdrant_config=True,logging=False,read_only=False,order=['A1','B1','B2','A2'],C=32,dispatch_seconds=60,grace_seconds=120,prime_n_excluded=4,first_pair_stop_on_failure=True,thresholds=dict(P99_improvement_gt=.02,TPOT_ITL_ratio_le=1.02,RPS_ratio_ge=.98),calibration='estimated',real_GPU=False,formal_pairs=0))
    for v in ('A','B'):
        argv=[str(c.AS/'bin/gateway.exe'),'-config',str(T/(v+'.json')),'-check-config']
        with (T/(v+'-check-config.log')).open('xb') as f:
            job=c.Owned(argv,T,dict(os.environ,GOMAXPROCS='2'),f)
            try:code=job.wait(15)
            finally:closure=job.close()
        save(v+'-check-config.json',dict(argv=argv,exit_code=code,closure=closure));assert code==0 and not closure['forced'] and closure['job_after']['active_processes']==0
    return configs,inputs,labels
def run():
    started=time.monotonic();c.END=started+900;out=dict(status='FAILED_RETAINED',arms=[],directions=[],formal_pairs=0,real_GPU=False,calibration='estimated',historical_D_P99_ms=313.508586,historical_D_use='reference only; no same-period D, no formal claim')
    try:
        assert not (T/'progress.json').exists(),'one use only'
        for port in c.PORTS:
            with socket.socket() as s:s.bind(('127.0.0.1',port))
        configs,inputs,labels=prepare()
        for name in ('A1','B1','B2','A2'):
            a=T/name;a.mkdir();shutil.copytree(T/'profile',a/'profile')
            for script in ('sample_resources.py','mock_judge.py'):shutil.copy2(T/script,a/script)
            c.R=a;print(name+' START',flush=True)
            result=c.arm('G',configs[name[0]],inputs,labels);result.update(arm=name,variant=name[0]);out['arms'].append(result);save(name+'/summary.json',result)
            print(name+' CLOSED '+json.dumps(dict(n=result['n'],p99=result['TTFT_ms']['p99'])),flush=True)
            if name=='B1':
                out['directions'].append(pair(out['arms'][0],out['arms'][1]))
                if not out['directions'][-1]['passed']:
                    out['status']='REJECTED_FIRST_PAIR_STOP';save('progress.json',out);break
            if name=='A2':
                out['directions'].append(pair(out['arms'][3],out['arms'][2]));out['status']='PASS_BOTH_DIRECTIONS_ENGINEERING_ONLY' if all(p['passed'] for p in out['directions']) else 'REJECTED_REVERSE_DIRECTION'
            save('progress.json',out)
    except BaseException:out['error']=traceback.format_exc();print(out['error'],flush=True)
    finally:
        out['elapsed_seconds']=time.monotonic()-started;out['within_900s']=out['elapsed_seconds']<=900
        out['limitations']=['Estimated synthetic shared-GPU timing, no weights/real GPU run','GT validates cache replay only; origin x output is not semantic quality','No production default change; fixed tie .02 means raw remaining-cost band .0156 for B']
        save('trial03-result.json',out);print(json.dumps(dict(status=out['status'],directions=out['directions'],elapsed=out['elapsed_seconds'])),flush=True)
    return 1 if out.get('error') else 0
if __name__=='__main__':assert sys.argv[1:]==['run'];raise SystemExit(run())
