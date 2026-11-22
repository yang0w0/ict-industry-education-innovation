import ast,copy,hashlib,json,shutil
from pathlib import Path
R=Path(__file__).resolve().parent
P=R.parent/'routecache-c32-diagnosis-20261114-01'
H=R/'harness';H.mkdir(exist_ok=False)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(n,x):(R/n).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
parents={}
for n in ['base.py','helper.py','capacity.py','sample_resources.py','owned_native.py','console_control_v5.py']:
 src=P/'harness'/n;shutil.copy2(src,H/n);parents[n]=sha(src)
shutil.copytree(P/'harness/profile',H/'profile')
(R/'bin').mkdir()
pins={}
for n,digest in [('gateway-observe.exe','d1dcd301e18d520dabff32e9e247b55ef6f1e96be8eeba144763db39ce4f47a6'),('shared-gpu-trace.exe','0cbe844fa69d089281ff8bdffda4cd0f05098efb30edd08d36fdad42239be277')]:
 src=P/'bin'/n;assert sha(src)==digest;shutil.copy2(src,R/'bin'/n);pins[n]=digest
cfg=json.loads((P/'config-off.json').read_text('utf-8-sig'))
def disable_children(o):
 if isinstance(o,dict):
  for k,v in o.items():
   if k=='enabled':o[k]=False
   else:disable_children(v)
disable_children(cfg['cache'])
cfg['cache']['l3']['reuse_shadow']['mode']='shadow'
cfg['prefix']['enabled']=False;cfg['routing']['affinity_override']['enabled']=False
assert cfg['metrics']['latency_phases']=={'enabled':False}
save('config.json',cfg)
s=(H/'base.py').read_text('utf-8')
i=s.index('        if cache:\n            if shutil.disk_usage')
j=s.index('        return phase',i)
s=s[:i]+'''        if cache:
            h.start('gateway',[str(GATEWAY_BINARY),'-config',str(a/'G0.json'),'-routing',ROUTING_MODE,'-semantic-shutdown-drain','8s'],50590,'/readyz')
            snapshot=h.get(50590,'/debug/cache');h.save('cache-before.json',snapshot)
            assert snapshot.get('enabled') is False,snapshot
'''+s[j:]
old="            h.save('collection-after-drain.json',h.get(50533,'/collections/opt_n11000_v4_hnsw32'))"
assert s.count(old)==1;s=s.replace(old,'            # Cache disabled: no vector store or drain query.')
i=s.index("    if name=='G':\n        log=(a/'logs/gateway.log')")
j=s.index('    origin=[x for x in audited',i)
s=s[:i]+s[j:]
ast.parse(s);(H/'base.py').write_text(s,encoding='utf-8')
request=dict(request_id='scheduler-only-c32-02',owner_thread='01a1d907-b2b5-7e43-8cdc-d985b0695553',order=['D0','R1','S1','S2','R2','D1'],C=32,dispatch_seconds=60,grace_seconds=120,wall_cap_seconds=1000,prime_excluded=4,meaning={'D':'direct fixed round-robin physical endpoints','R':'same gateway -routing round_robin','S':'same gateway -routing dynamic with existing weighted_cost config'},cache_enabled=False,L3_enabled=False,prefix_enabled=False,phase_observer=False,formal_acceptance=False,real_GPU='NOT_RUN')
save('request.json',request)
save('prepared.json',dict(parent=str(P),parent_harness_sha256=parents,binaries=pins,profile_sha256=sha(H/'profile/qwen38-27b-2xa100-int4.json'),config_sha256=sha(R/'config.json'),adapters=['replace G cache dependency setup with gateway only','explicit gateway routing flag','omit absent semantic drain requirement','no model/profile/workload edits']))
print('PREPARED_OFFLINE_ONLY')
