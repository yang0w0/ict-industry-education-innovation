"""Assemble the two overlaps and frozen joint configuration artifacts offline."""
from pathlib import Path
import copy
import difflib
import hashlib
import json
import yaml
from prepare_joint import ROOT,WORK,PAR,specs,save,load,sha

NOTE='联合离线候选（2026-11-14）：以封存891为共同基线，合入893的M8诊断、892的普通SSE生命周期与C07容量/采集观察。server.go逐处保留两侧改动，不以任一整文件覆盖另一侧。普通源stream独占pump；replay/subscriber不冒充真实Do，容量entry只在真实adapter callback提交，WroteRequest不增加Do计数。默认capacity/QueryMemo关闭；phases与完整日志边界保持C07契约。旧组件/P06资格不转移；联合源码/CFG须绑定新binary，当前NOT_BUILT且Go/build/gofmt/HTTP/native均NOT_RUN。'

def edits(base,side,label):
    return [{'origin':label,'start':i,'end':j,'replacement':side[a:b],'source_start':a,'source_end':b}
        for tag,i,j,a,b in difflib.SequenceMatcher(None,base,side,autojunk=False).get_opcodes() if tag!='equal']

def overlap(a,b):
    if a['start']==a['end']==b['start']==b['end']:return True
    if a['start']==a['end']:return b['start']<a['start']<b['end']
    if b['start']==b['end']:return a['start']<b['start']<a['end']
    return max(a['start'],b['start'])<min(a['end'],b['end'])

def resolve(name):
    strings={k:(ROOT/'inputs'/k/'overlap'/name).read_bytes().decode('utf-8-sig').replace('\r','').splitlines(True)
        for k in ('891','893','892','c07')}
    assert strings['893']==strings['891'],'893 must be baseline at these shared paths'
    base=strings['891'];changes=edits(base,strings['c07'],'c07')+edits(base,strings['892'],'892')
    for i,a in enumerate(changes):
        for b in changes[i+1:]:
            if not overlap(a,b):continue
            assert a['start']==a['end']==b['start']==b['end'] and name=='docs/interfaces/api.md','unhandled overlapping replacement'
    # Stable C07-then892 order is deliberate for the same changelog insertion.
    changes.sort(key=lambda x:(x['start'],x['end'],0 if x['origin']=='c07' else 1))
    result=[];cursor=0;records=[]
    for change in changes:
        assert change['start']>=cursor
        result.extend(base[cursor:change['start']])
        start=len(result)+1;result.extend(change['replacement'])
        records.append({'origin':change['origin'],'base_zero_based_half_open':[change['start'],change['end']],
            'side_zero_based_half_open':[change['source_start'],change['source_end']],
            'joint_lf_range_before_joint_note':[start,len(result)],
            'replacement_lines':len(change['replacement']),'replacement_sha256':sha(''.join(change['replacement']).encode())})
        cursor=change['end']
    result.extend(base[cursor:]);text=''.join(result)
    if name=='docs/interfaces/api.md':
        assert text.count('## 对外接口\n')==1
        text=text.replace('## 对外接口\n','## 对外接口\n\n'+NOTE+'\n',1)
        records.append({'origin':'INTEGRATOR_AUTHORIZED_INTERFACE_RECONCILIATION','purpose':NOTE,
            'additional_product_code_change':False,'reason':'State combined contract and non-transfer of qualification'})
    assert '<<<<<<<' not in text and '>>>>>>>' not in text
    path=ROOT/'source'/name;path.parent.mkdir(parents=True,exist_ok=True);body=text.encode('utf-8')
    if path.exists():assert path.read_bytes()==body,'do not silently overwrite a prior merge'
    else:path.write_bytes(body)
    for k in ('891','893','892','c07'):
        p=ROOT/'merge-diffs'/(name.replace('/','__')+'__vs_'+k+'.patch');p.parent.mkdir(exist_ok=True)
        p.write_text(''.join(difflib.unified_diff(strings[k],text.splitlines(True),fromfile=k+'/'+name,tofile='joint/'+name,n=4)),encoding='utf-8')
    return {'path':name,'joint_sha256':sha(body),'encoding':'UTF-8 LF; Go inputs already LF, C07 api.md CRLF normalized for this merged file only',
        'common_base':'891;893 exact-equal here','operations':records,'semantic_review_required':True}

def differences(a,b,path=''):
    if isinstance(a,dict) and isinstance(b,dict):
        out=[]
        for k in sorted(set(a)|set(b)):
            p=path+'/'+k.replace('~','~0').replace('/','~1')
            if k not in a:out.append({'pointer':p,'before_state':'ABSENT','after':b[k]})
            elif k not in b:out.append({'pointer':p,'before':a[k],'after_state':'ABSENT'})
            else:out.extend(differences(a[k],b[k],p))
        return out
    if a!=b:return [{'pointer':path or '/','before':a,'after':b}]
    return []

def main():
    records=[resolve(n) for n in ('internal/api/server.go','docs/interfaces/api.md')]
    save('MERGE-OPERATIONS.json',{'state':'REAL_SOURCE_MERGED_NOT_BUILT','records':records,
        'same_site_changelog_rule':'C07 change record followed by892 change record; both retained',
        'no_whole_shared_file_selected_from_one_side':True,'additional_changes':['One explicit joint-interface note in already merged api.md; no extra product path or Go change']})
    criteria=PAR/'routing-performance-lead/capacity-observer-891-review-01/JOINT-M4-INTERFACE-CRITERIA-01.json'
    assert sha(criteria.read_bytes())=='4645816ed52f6bedf1a207ec90f1c257c5a8a1db46b949c7bfa549a822e44c86'
    base_cfg_path=PAR/'e2e/versions/final-replay-guard-v12-891-04/CONFIG-PREPARED.json'
    baseline=load(base_cfg_path);default=copy.deepcopy(baseline)
    default['routing']['capacity_observer']={'enabled':False}
    default['routing']['strategy']='weighted_cost' # explicit existing fallback; weights unchanged
    default['cache']['l3'].setdefault('query_memo',{})['enabled']=False
    default.setdefault('metrics',{}).setdefault('latency_phases',{})['enabled']=False
    save('configs/DEFAULT-CFG.json',default)
    (ROOT/'configs/SOURCE-DEFAULT-EXAMPLE.yaml').write_bytes((ROOT/'source/config/config.example.yaml').read_bytes())
    parsed=yaml.safe_load((ROOT/'configs/SOURCE-DEFAULT-EXAMPLE.yaml').read_text(encoding='utf-8-sig'))
    assert parsed['routing']['strategy']=='weighted_cost'
    previous=PAR/'answer/l3-handler-offon-public-plan-01';handler_before=load(previous/'FULL-CFG-TEMPLATE.json')
    handler=copy.deepcopy(handler_before)
    handler['routing']=copy.deepcopy(default['routing'])
    handler['routing']['capacity_observer']={'enabled':True}
    handler['routing']['log_decisions']=True
    handler['metrics']['latency_phases']={'enabled':False}
    handler['cache']['l3']['query_memo']={'enabled':False}
    save('configs/HANDLER-CFG.json',handler)
    capoff=copy.deepcopy(default);capoff['metrics']['latency_phases']={'enabled':True};capoff['routing']['log_decisions']=True
    capon=copy.deepcopy(capoff);capon['routing']['capacity_observer']['enabled']=True
    save('configs/CAPACITY-FUNCTIONAL-OFF.json',capoff);save('configs/CAPACITY-FUNCTIONAL-ON.json',capon)
    for old in ('CAPACITY-MARGINAL-OFF.json','CAPACITY-MARGINAL-ON.json'):
        obsolete=(ROOT/'configs'/old).resolve()
        assert obsolete.is_relative_to(ROOT.resolve())
        if obsolete.exists():obsolete.unlink() # unsealed mislabeled local artifacts only
    capdiff=differences(capoff,capon)
    assert [x['pointer'] for x in capdiff]==['/routing/capacity_observer/enabled']
    assert all(c['routing']['weights']==baseline['routing']['weights'] for c in (default,handler,capoff,capon))
    assert all(c['cache']['l3']['query_memo']['enabled'] is False for c in (default,handler,capoff,capon))
    save('configs/FIELD-DIFFS.json',{'baseline891_CFG_path':str(base_cfg_path),'baseline891_CFG_sha256':sha(base_cfg_path.read_bytes()),
        'default_vs_891':differences(baseline,default),'handler_vs_default':differences(default,handler),
        'handler_vs_preserved893_only_draft':differences(handler_before,handler),
        'capacity_OFF_vs_default':differences(default,capoff),'capacity_ON_vs_OFF':capdiff,
        'L3_OFF_ON_full_CFG_diff':[],'L3_only_env_diff':{'MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS':['0','1','1','0']},
        'public_regression_weights_exactly_preserved':True,'functional_effective_strategy':'weighted_cost, explicit -routing dynamic; joint actual argv/effective dump NOT_RUN',
        'handler_capacity_ON_phases_OFF_cost_scope':'Whole scalar+capacity is present both L3 arms; no capacity marginal-cost claim',
        'capacity_functional_pair':'phases ON and same log_decisions true both; only capacity factor changes; NOT engineering R0 performance/cost profile'})
    case_files=['PUBLIC-CASE.json','requests/seed.json','requests/probe.json','responses/origin-seed.json','responses/origin-probe.json','ORACLE.json','OBSERVATIONS.json','EXISTING-CONTROL-REFERENCES.json']
    case_refs=[]
    for n in case_files:
        b=(previous/n).read_bytes();p=ROOT/'public-case'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
        case_refs.append({'path':n,'sha256':sha(b)})
    save('configs/PAIRING-CONTRACT.json',{'source_state':'JOINT_NOT_BUILT','joint_binary':None,
        'preserved893_only_plan':{'root':str(previous),'seal_sha256':sha((previous/'PLAN-SEAL.json').read_bytes()),'gateway3b0':'REFERENCE_ONLY_NOT_JOINT'},
        'public_case_files':case_refs,'business_cases':1,'stages_per_arm':['seed','probe'],'arm_order':['01-OFF','02-ON','03-ON','04-OFF'],
        'L3_arms':{'full_CFG':'HANDLER-CFG.json','full_CFG_sha256':sha((ROOT/'configs/HANDLER-CFG.json').read_bytes()),
            'only_env_switch':'MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS=0/1/1/0','fixed_capacity':True,'fixed_phases':False,'fixed_log_decisions':True,
            'same_workload_initial_empty_state_dependencies_reset_visibility_policy':True},
        'capacity_functional_arms':{'order':['OFF','ON','ON','OFF'],'full_CFGs':['CAPACITY-FUNCTIONAL-OFF.json','CAPACITY-FUNCTIONAL-ON.json'],
            'only_CFG_diff':'/routing/capacity_observer/enabled','fixed_phases':True,'fixed_log_decisions':True,'fixed_L3_private_diagnostic_env':'0',
            'engineering_R0_performance_or_cost_attribution_allowed':False},
        'planned_gateway_argv':{'default':['<NEW_JOINT_GATEWAY>','-config',str(ROOT/'configs/DEFAULT-CFG.json'),'-routing','dynamic'],
            'handler':['<SAME_NEW_JOINT_GATEWAY>','-config',str(ROOT/'configs/HANDLER-CFG.json'),'-routing','dynamic','-semantic-shutdown-drain','8s']},
        'actual_joint_argv_or_normalized_CFG_observed':False,'future_E2E_owner_must_record_actual_and_reject_drift':True,
        'prior_client_fixture_scripts':'Reference only; they hard-pin893 binary/source and must not be pointed at joint without E2E-owned separate binding',
        'dependency_scope':'Public normal loopback handler future; fixed origin/embed/rerank and Qdrant protocol Mock, NOT real Qdrant/model qualification',
        'no_performance_or_gate_transfer':True})
    save('CONFIG-BINDINGS.json',{'criteria_path':str(criteria),'criteria_sha256':sha(criteria.read_bytes()),
        'reference891_CFG':{'path':str(base_cfg_path),'sha256':sha(base_cfg_path.read_bytes())},
        'complete_CFGs':{p.name:sha(p.read_bytes()) for p in sorted((ROOT/'configs').glob('*.json'))},
        'default_flags':{'capacity':False,'QueryMemo':False,'phases':False},'normal_CFG_loader_run':False,
        'weights':'Exact891 public run-all CONFIG-PREPARED weights; NOT engineering R0/G0','actual_joint_binary':'NOT_BUILT',
        'source_example':'Unmodified product example copied separately; its environment placeholders are not represented as an already resolved runtime CFG'})
    g0path=WORK/'l3-lifecycle-goal-20261113-01/control-profiles-v13-891-01/G0.json'
    g0raw=g0path.read_bytes();assert sha(g0raw)=='657f04d5f77b2a96c9a0fe123cf46cf7d22249433f81ecedfccef7eacfb59d79';g0=json.loads(g0raw.decode('utf-8-sig'))
    def profile(c):return {'configured_endpoint_count':sum(len(m['endpoints']) for m in c['models']),
        'weights':c['routing']['weights'],'weight_key_count':len(c['routing']['weights']),
        'explicit_decode_guard':c['routing'].get('decode_guard','ABSENT'),
        'effective_defaults_or_actual_argv_observed_by_integrator':False}
    assert baseline['routing']['weights']['queue']==0.10 and g0['routing']['weights']['queue']==0.15
    save('configs/LINEAGE-CORRECTION.json',{'state':'FUNCTIONAL_AND_ENGINEERING_LINES_SEPARATE',
        'functional_default_and_capacity_pair_source':'891-04 public run-all CONFIG-PREPARED; NOT R0 engineering baseline',
        'functional_reference':{'path':str(base_cfg_path),'sha256':sha(base_cfg_path.read_bytes()),**profile(baseline)},
        'engineering_reference':{'path':str(g0path),'sha256':sha(g0raw),**profile(g0)},
        'actual_static_field_diff_public_reference_vs_G0':differences(baseline,g0),
        'same_weighted_cost_name_is_not_profile_equivalence':True,
        'R0_engineering_pairs':'Original L3 engineering owner prepares independently from exact frozen G0 in its existing plan; no engineering CFG silently derived from functional DEFAULT here',
        'engineering_capacity_rule':'Both phase/scalar ON; same log_decisions/other CFG/argv/build/inputs/initial store/reset; only capacity factor',
        'engineering_L3_rule':'Fixed capacity/phases/log and other observers; only diagnostic environment factor; reverse order',
        'cross_configuration_performance_subtraction_prohibited':True})
    config_binding=load(ROOT/'CONFIG-BINDINGS.json')
    config_binding['complete_CFGs']={n:sha((ROOT/'configs'/n).read_bytes()) for n in
        ('DEFAULT-CFG.json','HANDLER-CFG.json','CAPACITY-FUNCTIONAL-OFF.json','CAPACITY-FUNCTIONAL-ON.json')}
    config_binding['lineage_correction_sha256']=sha((ROOT/'configs/LINEAGE-CORRECTION.json').read_bytes())
    config_binding['engineering_R0_profile_generated_here']=False
    save('CONFIG-BINDINGS.json',config_binding)
    print(json.dumps({'merged_paths':[x['path'] for x in records],'assembled_source_files':sum(p.is_file() for p in (ROOT/'source').rglob('*')),
        'default_CFG_sha256':sha((ROOT/'configs/DEFAULT-CFG.json').read_bytes()),'handler_CFG_sha256':sha((ROOT/'configs/HANDLER-CFG.json').read_bytes()),
        'binary':'NOT_BUILT','Go_build_gofmt_HTTP_native':0}))

if __name__=='__main__':main()
