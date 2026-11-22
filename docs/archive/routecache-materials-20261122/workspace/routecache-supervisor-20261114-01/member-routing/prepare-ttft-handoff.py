from pathlib import Path
import json,hashlib,difflib,copy
O=Path(__file__).resolve().parent; R=O.parent
parent=R/'member-validation/attempt-02/G0.json'
src=R/'member-validation/attempt-02/source'
sha=lambda b:hashlib.sha256(b).hexdigest()
raw=parent.read_bytes();needle=b'"ttft_normalize_ms": 3000';new=b'"ttft_normalize_ms": 300'
assert raw.count(needle)==1
c=O/'control-ttft3000.json'; b=O/'candidate-ttft300.json'
c.write_bytes(raw); candidate=raw.replace(needle,new,1);b.write_bytes(candidate)
aobj=json.loads(raw.decode('utf-8-sig')); bobj=json.loads(candidate.decode('utf-8-sig'))
def delta(a,b,path=''):
 if isinstance(a,dict) and isinstance(b,dict):
  assert a.keys()==b.keys()
  return [d for k in a for d in delta(a[k],b[k],path+'/'+k.replace('~','~0').replace('/','~1'))]
 if isinstance(a,list) and isinstance(b,list):
  assert len(a)==len(b)
  return [d for i,(x,y) in enumerate(zip(a,b)) for d in delta(x,y,path+'/'+str(i))]
 return [] if a==b else [{'pointer':path,'old':a,'new':b}]
d=delta(aobj,bobj);assert d==[{'pointer':'/routing/ttft_normalize_ms','old':3000,'new':300}]
undo=copy.deepcopy(bobj);undo['routing']['ttft_normalize_ms']=3000;assert undo==aobj
assert len(raw)-len(candidate)==1 and c.read_bytes()==raw
patch=[{'op':'test','path':'/routing/ttft_normalize_ms','value':3000},{'op':'replace','path':'/routing/ttft_normalize_ms','value':300}]
(O/'ttft-normalize.patch.json').write_text(json.dumps(patch,indent=2)+'\n',encoding='utf-8')
(O/'ttft-normalize.diff').write_text(''.join(difflib.unified_diff(raw.decode('utf-8-sig').splitlines(True),candidate.decode('utf-8-sig').splitlines(True),fromfile=c.name,tofile=b.name)),encoding='utf-8')
def ref(f,term):
 for i,l in enumerate((src/f).read_text('utf-8-sig').splitlines(),1):
  if term in l:return {'file':str(src/f),'line':i,'field_or_symbol':term}
 raise ValueError((f,term))
refs=[ref('internal/routing/scheduler.go',x) for x in ['TTFTNormalizeMS float64','if cfg.TTFTNormalizeMS <= 0','TTFTNormalizeMS:           c.TTFTNormalizeMS','ttftNorm := scfg.TTFTNormalizeMS','b.TTFTNorm = clamp01','ttftCost := w.EWMATTFT','if sum := w.Sum(); sum > 0','epsilon := cfg.TieEpsilon']]
refs += [ref('docs/interfaces/config.md','`Load`'),ref('docs/interfaces/routing.md','NewScheduler(sc Config')]
receipt={
 'status':'READY_FOR_MEMBER_VALIDATION_ACTUAL_CHECK_CONFIG_AND_SERIAL_ABBA_ONLY',
 'authorization':{'decision_file':str(R/'iteration-02-decision.json'),'decision_sha256':sha((R/'iteration-02-decision.json').read_bytes()),'type':'private reversible engineering configuration; not production defaults'},
 'parent_CFG':{'path':str(parent),'sha256':sha(raw),'bytes':len(raw)},
 'control_A':{'path':str(c),'sha256':sha(c.read_bytes()),'bytes':len(raw),'byte_identical_to_parent':True,'ttft_normalize_ms':3000},
 'candidate_B':{'path':str(b),'sha256':sha(candidate),'bytes':len(candidate),'ttft_normalize_ms':300},
 'JSONPointer_differences':d,
 'minimal_change_proof':{'one_exact_text_replacement':True,'removed_one_ascii_zero_byte_only':True,'restoring_one_value_restores_full_semantic_parent':True,'no_other_semantic_difference':True,'json_patch':str(O/'ttft-normalize.patch.json'),'unified_diff':str(O/'ttft-normalize.diff')},
 'parameter_explanation':{'purpose':'Test whether TTFT normalization suppresses fast/slow latency separation in existing weighted_cost ranking. Hypothesis only.','effective_M7_path':['M0 existing routing.ttft_normalize_ms numeric field -> M12 existing routing.Config.TTFTNormalizeMS binding (owning assembly confirmation/runtime validation belongs executor)','NewScheduler keeps positive300 (<=0 would default3000)','scoreConfigFrom copies c.TTFTNormalizeMS into immutable score snapshot','scoreWith uses ttftNorm=scfg.TTFTNormalizeMS then TTFTNorm=clamp01(ttft/ttftNorm)','effective output-class EWMATTFT weight multiplies TTFTNorm; original weight-sum normalization/tie/guard/atomic reserve stay active'],'getter_note':'No new getter added; M7 owns existing Config scalar -> scoreConfigFrom snapshot -> scoreWith consumer. Does not depend on top-level weight override applicability.','clipping':'>=300ms all clip to1; under300 slope10x, >=300ms not10x and loses slow-vs-slower distinction.','example_only':{'fast200_slow400_prior_TTFT_score_gap_if_weight_point2_sum1':.2*(400-200)/3000,'candidate_gap':.2*(1-200/300)},'tie':'weighted_cost epsilon remains absolute.02 after normalized cost; unchanged. No prediction_guard/strategy changes.','not_capacity_proof':True},
 'M0_validation':{'existing_schema':'Parent G0 already contains /routing/ttft_normalize_ms numeric3000; candidate type remains integer with positive300. No new field or schema.','static_M7':'positive300 is retained; finite numeric value no constructor fallback.','M0_contract':'Only M0 interface was read; full legacy ttft_normalize scalar bounds are not exhaustively enumerated there. No cross-module implementation read. Do not label full Load/Validate PASS before actual execution.','actual_check_config':'NOT_RUN_BY_ROUTING; member-validation must run same frozen90002 gateway -config each runtime A/B -check-config before loads, preserve actual argv/env/stdout/stderr/exitcode. Require both accepted or stop without loading.'},
 'executor_contract':{'sole_executor':'member-validation','order':['A1','B1','B2','A2'],'conditions_source':str(R/'iteration-02-decision.json'),'runtime_relocations':'Do not edit these sealed A/B files. Generate isolated per-arm runtime configs via identical relocation rules for listen/endpoints/dependency/cache directories/ports, record every pointer old/new in controller manifest. With relocations normalized, A/B semantic diff must remain exactly the one pointer. Any other policy/timeouts/weights/cache/Mock/input/logging/timing change stops intake.','identical_factors':['same90002 binary and buildinfo','same frozen workload/labels and4 excludedprime','C32 60s dispatch120s grace','cache1000 andQueryMemoOFF','fresh identical bank and restarted Mock/dependency state','same gateway/native logging/timing','same Mock delay/output/work-unit/capacity parameters'],'first_pair_gate':'After complete A1/B1 stop expansion on any correctness failure, guardrail failure or P99 screen failure per decision; no within-arm instruction changes.','formal':'Not formal two-Mock600s result; old attempt02 D only historical engineering reference'},
 'references':refs,
 'validation':{'ran':['Python JSON parse','recursive full-document semantic diff','byte-identical control comparison','exact one-byte deletion check','restore-value full semantic equality','SHA256 manifest and unified diff generation'],'Go_check_config_HTTP_services_load':'NOT_RUN','product_source_changes':0,'production_default_changes':0,'weight20_candidate_generated':False},
 'changed_files':[str(O/x) for x in ['prepare_ttft_handoff.py','control-ttft3000.json','candidate-ttft300.json','ttft-normalize.patch.json','ttft-normalize.diff','config-handoff.json']]
}
(O/'config-handoff.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');json.loads((O/'config-handoff.json').read_text('utf-8'))
print(json.dumps({'status':receipt['status'],'parent_sha256':sha(raw),'candidate_sha256':sha(candidate),'diff':d,'validation':'PASS_OFFLINE_ONLY'},ensure_ascii=False))
