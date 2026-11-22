"""Full engineering controls/candidates, not a final holdout nomination."""
import copy
import json
from pathlib import Path
import benchlib as b

out=b.ROOT/'control-profiles-v7'
out.mkdir(exist_ok=False)
qualified=b.a.read(b.ROOT/'qualified/v7-functional-gate/QUALIFIED.json')
exports=b.a.read(b.ROOT/'handoff/v7-functional-gate-repro-02/EXPORT.json')
base=b.bound_config(copy.deepcopy(b.PROFILE['face_configs']['gateway']))
base['cache']['l3']['answer_guard']=dict(enabled=False,max_answer_bytes=4096)
base['cache']['l3']['eviction']=dict(enabled=False)
base['cache']['l3']['query_memo']=dict(enabled=False)
profiles={'G0':base,'guard-only':copy.deepcopy(base)}
profiles['guard-only']['cache']['l3']['answer_guard']['enabled']=True
fixed=dict(enabled=True,publication_wait=True,owner=b.OWNER,exclusive_collection=True,capacity=35000,
    high_watermark=.8,new_grace_ms=60000,hit_grace_ms=30000,age_scale_ms=240000,
    frequency_half_life_ms=600000,frequency_scale=4,interval_ms=1000,batch_size=16,work_budget_ms=100)
candidates={
    'Gref':dict(strategy='idle_ratio',delete_ratio=.3,low_watermark=.65,weight_age=.5,weight_frequency=.25,weight_never=.25),
    'C-retention':dict(strategy='weighted',delete_ratio=.04,low_watermark=.799,weight_age=.8,weight_frequency=.05,weight_never=.15),
    'C-middle':dict(strategy='weighted',delete_ratio=.06,low_watermark=.775,weight_age=.65,weight_frequency=.05,weight_never=.3),
    'C-small':dict(strategy='weighted',delete_ratio=1,low_watermark=.05,weight_age=.05,weight_frequency=0,weight_never=.95),
}
for name,policy in candidates.items():
    config=copy.deepcopy(profiles['guard-only'])
    config['cache']['l3']['eviction']=dict(fixed,**policy)
    profiles[name]=config
files={}
for name,config in profiles.items():
    b.save(out/(name+'.json'),config)
    files[name]=dict(path=name+'.json',sha256=b.a.sha(out/(name+'.json')))
binding=dict(status='FROZEN_ENGINEERING_CONTROLS_NOT_RUN_NOT_FINAL',profiles=files,
    source_export='handoff/v7-functional-gate-repro-02/source.zip',source_zip_sha256=exports['candidate_source_zip_sha256'],
    qualified_map='qualified/v7-functional-gate/QUALIFIED.json',binary_sha256=qualified['binary_sha256'],
    initial_bank_manifest='service/guard-publication-wait-01/initial-bank-sha256.json',
    initial_bank_manifest_sha256=b.a.sha(b.ROOT/'service/guard-publication-wait-01/initial-bank-sha256.json'),
    semantic_bank_receipt_sha256=b.a.sha(b.ROOT/'banks/tagged-template/TAG-RECEIPT.json'),
    workload_profile_sha256=b.a.sha(b.PRIOR/'full-profile.json'),
    Gref_definition='Previous idle ratio formula on v7 common safety/H-to-L/publication-wait wrapper: idle=(now-protected_until)/age_scale; f=frequency*2^(-elapsed/half_life); score=idle/(1+f). D=.30,L=.65,H=.80. Three weight fields satisfy schema but are ignored by idle_ratio score.',
    weighted_formula='age=-expm1(-idle); cold=1/(1+decayed_frequency/frequency_scale); never=1 iff never hit; score=sum(weights*components). Pins/TTL/new/hit/recovery protection force0.',
    comparison='G0 retains original all-new-features-off definition. guard-only isolates answer admission; Gref/weighted compare on identical guard and publication-wait, query memo OFF. Never call Gref G0.',
    units='durations milliseconds; ratios fractions; capacity logical groups, batch groups; raw input/profile/initial corpus unchanged',
    allowed_runtime_binding='Publish a new complete effective config/SHA after deterministic private loopback port/Qdrant URL mapping; no hidden score/margin/context/TTL/workload changes.',
    limits=['No runtime measurements for these exact configs yet; model representatives are not adopted.',
        'Known v7 SSE admission repair is owned by answer line; these are engineering v7 controls, not final correctness or holdout nomination.',
        'Formal directD/G target belongs to integration; historical proxyB is separate.'])
b.save(out/'FROZEN.json',binding)
with (b.ROOT/'handoff-cache.md').open('a',encoding='utf-8') as stream:
    stream.write('\n## 完整工程对照配置（非终测提名）\n\n`control-profiles-v7/FROZEN.json` 绑定G0、guard-only、Gref及三个模型方向的完整有效配置/源代码/二进制/初始库/原池SHA；未运行，不采用。Gref明确为idle/(1+decayed_frequency)、D=.30/L=.65/H=.8；共同guard和publication-wait，query_memo关闭。该完整配置可供memo线另行绑定私有端口；不得把Gref命名为G0或把它当最终候选。\n')
print(json.dumps(dict(profiles={n:v['sha256'] for n,v in files.items()},status=binding['status'])))
