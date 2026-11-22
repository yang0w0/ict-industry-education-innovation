"""Offline single-test delta proof and artifact sealing; never invokes Go."""
from pathlib import Path
import ast
import datetime
import difflib
import hashlib
import json
import re
import zipfile

ROOT=Path(__file__).resolve().parent
PARENT=ROOT.parent/'joint-candidate-891-893-892-c07-01'
WORK=ROOT.parents[2]
TARGET='internal/routing/amplification_guard_test.go'
sha=lambda b:hashlib.sha256(b).hexdigest()

def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def save(n,v):
    p=ROOT/n;assert p.resolve().is_relative_to(ROOT.resolve());p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def main():
    parent_map=load(PARENT/'delivery/FILES-SHA256.json');parent_binding=load(ROOT/'PARENT-BINDING.json')
    assert sha((PARENT/'delivery/FILES-SHA256.json').read_bytes())==parent_binding['parent_source_map_sha256']
    bodies={p.relative_to(ROOT/'source').as_posix():p.read_bytes() for p in (ROOT/'source').rglob('*') if p.is_file()}
    mapping={n:sha(b) for n,b in sorted(bodies.items())}
    assert len(mapping)==900 and set(mapping)==set(parent_map)
    delta=[n for n in sorted(mapping) if mapping[n]!=parent_map[n]];assert delta==[TARGET]
    for n,want in parent_map.items():assert sha((PARENT/'source'/n).read_bytes())==want
    for field,file in [('parent_source_zip_sha256','delivery/source.zip'),('parent_receipt_sha256','FINAL-CANDIDATE-RECEIPT.json'),('parent_seal_sha256','CANDIDATE-SEAL.json')]:
        assert sha((PARENT/file).read_bytes())==parent_binding[field]
    cfgs=[]
    for entry in parent_binding['full_CFGs']:
        n=entry['name'];a=(PARENT/'configs'/n).read_bytes();b=(ROOT/'configs'/n).read_bytes()
        assert a==b and sha(b)==entry['sha256'];cfgs.append({'name':n,'sha256':sha(b),'parent_byte_exact':True})
        assert load(ROOT/'configs'/n)['cache']['l3']['query_memo']['enabled'] is False
    old=(PARENT/'source'/TARGET).read_text(encoding='utf-8-sig');new=bodies[TARGET].decode('utf-8-sig')
    old_roots=re.findall(r'^func (Test\w+)\(',old,re.M);new_roots=re.findall(r'^func (Test\w+)\(',new,re.M)
    assert old_roots==new_roots and len(new_roots)==4
    messages=re.findall(r't\.(?:Fatalf|Fatal|Errorf|Error)\(\s*("(?:[^"\\]|\\.)*")',old)
    assert len(messages)==11 and all(s in new for s in messages)
    blocks=[m.group(0) for m in re.finditer(r'^(\t+)if [^\n]+ \{\n.*?^\1\}',old,re.M|re.S) if re.search(r't\.(Fatal|Error)',m.group(0))]
    assert len(blocks)==11 and all(block in new for block in blocks)
    cfg_old=old[old.index('func ampGuardCfg'):old.index('// seedTailWindow')]
    cfg_new=new[new.index('func ampGuardCfg'):new.index('// seedTailWindow')]
    assert cfg_old==cfg_new
    assert old.count('for i := 0; i < 4; i++')==new.count('for i := 0; i < 4; i++')==2
    assert new.count('assertAmplificationTailReading(t, cv,')==2
    assert 'time.Sleep(' not in new and 'SetRecentTPOTForTest(' not in new
    assert 'v.Signals.RecentTPOTMS = make([]float64, n)' in new
    assert 'ticket.Advance(int64(i + 1))' in new and 't.Cleanup(ticket.Finish)' in new
    save('ASSERTION-PRESERVATION.json',{'scope':'Static source comparisons, not executed assertions',
        'original_top_names_unchanged':old_roots,'original_assertion_messages_retained':messages,
        'original_assertion_if_blocks_retained':len(blocks),'ampGuardCfg_byte_identical':True,
        'ampGuardCfg_sha256':sha(cfg_old.encode()),'four_observation_window_loop_count_unchanged':2,
        'syntactic_seed_call_sites':3,'real_WorkTicket_chain':'BeginWork4096 -> StartDecode -> Advance1..4; remaining tokens/active decode/concurrency asserted',
        'actual_tail_reading_checks':'All enabled four-window observations require finite1/12 and baseline10;1e-9 numeric equality tolerance only',
        'snapshot_only':'Fresh v.Signals.RecentTPOTMS array; no actual instance tail setter or production clock',
        'truth_table':[{'inflight':8,'tail':12,'above_knee':True,'worse_than8_5':True,'expected_guard':True},
            {'inflight':4,'tail':12,'above_knee':False,'worse_than8_5':True,'expected_guard':False},
            {'inflight':8,'tail':1,'above_knee':True,'worse_than8_5':False,'expected_guard':False},
            {'inflight':4,'tail':1,'above_knee':False,'worse_than8_5':False,'expected_guard':False}],
        'guard_disabled_and_default_knee_assertions':'Original blocks retained',
        'targeted_static_denominator':{'top':4,'leaves':6,'old_leaves':5,'added_leaf':'RequiresBoth double-false'},
        'Go_execution':'NOT_RUN'})
    patch=''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='900-01/'+TARGET,tofile='900-02/'+TARGET,n=4))
    (ROOT/'TEST-INPUT-FIX.patch').write_text(patch,encoding='utf-8')
    refs=[]
    specs=[('internal/registry/workload.go',124,159),('internal/registry/workload.go',177,234),
        ('internal/registry/registry.go',506,559),('internal/routing/control.go',1118,1198),
        ('internal/routing/control.go',1294,1302),('internal/routing/control.go',1492,1513)]
    for n,start,end in specs:
        b=bodies[n];lines=b.decode('utf-8-sig').split('\n');assert 1<=start<=end<=len(lines)
        refs.append({'path':n,'sha256':sha(b),'start':start,'end':end,'line_convention':'1-based LF',
            'unchanged_from_900_01':sha(b)==parent_map[n]})
    save('SOURCE-EVIDENCE.json',refs)
    base891=load(WORK/'routecache-parallel-20261113/e2e/versions/final-replay-guard-v12-891-04/FILES-SHA256.json')
    assert parent_map[TARGET]==base891[TARGET]
    assert parent_map['internal/routing/control.go']==base891['internal/routing/control.go']
    save('SOURCE-DELTA.json',{'parent_revision':'900-01','source_files':900,'unchanged_from_parent':899,
        'modified':[{'path':TARGET,'before_sha256':parent_map[TARGET],'after_sha256':mapping[TARGET],'kind':'DETERMINISTIC_TEST_INPUT_ONLY'}],
        'added':[],'deleted':[],'production_logic_paths_changed':[],'new_production_clock_or_test_interface':False,
        'baseline891_relation':{'unchanged':sum(mapping[n]==base891[n] for n in base891),
            'modified':sum(mapping[n]!=base891[n] for n in base891),'added':len(set(mapping)-set(base891))},
        'CFG_files':cfgs,'server_sha256_unchanged':mapping['internal/api/server.go'],'api_doc_sha256_unchanged':mapping['docs/interfaces/api.md']})
    save('W1-FAIL-BOUNDARY.json',{'source':'Coordinator/cache-lead supplied facts; raw W1 not re-audited or rewritten here',
        'status':'PUBLIC_FAIL_STOPPED_NOT_RUNNING_NOT_PASS','failed_test':'TestAmplificationGuardRequiresBothConditions/并发越拐点但尾延迟正常',
        'reported_actual_tail_ms':22.750,'baseline_ms':10,'trigger_ratio':0.85,'threshold_ms':8.5,'inflight':8,'knee':6,
        'interpretation':'Actual two predicates both true; guard activation consistent with actual inputs; wall-clock fixture is not fixed1ms',
        'test_and_control_parent_bytes_equal891':True,'production_or_merge_defect_proven':False,
        'parent_gateway':{'known_prefix':'9e','status':'BUILT_PUBLIC_FAIL_NOT_QUALIFIED','full_sha256':'NOT_PROVIDED_HERE'},
        'SDK13_four_signal_later_public':'NOT_RUN','reported_original_actor_exit_code':1,'reported_Job_active':0,
        'reported_ports_free':True,'actual_exit_finalize_owner':'Validation/E2E, not this artifact task',
        'current_ticket_rerun_or_reuse':False,'revision02_tests_and_build':'NOT_RUN'})
    save('delivery/FILES-SHA256.json',mapping)
    archive=ROOT/'delivery/source.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=4) as z:
        for n,b in sorted(bodies.items()):
            info=zipfile.ZipInfo(n,date_time=(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16;z.writestr(info,b)
    with zipfile.ZipFile(archive) as z:
        assert set(z.namelist())==set(mapping)
        for n,want in mapping.items():assert sha(z.read(n))==want
    save('SOURCE-MAP.json',{'state':'FROZEN_900_02_SINGLE_TEST_FIX_NOT_BUILT_NOT_TESTED','source_files':900,
        'source_map_sha256':sha((ROOT/'delivery/FILES-SHA256.json').read_bytes()),'source_zip_sha256':sha(archive.read_bytes()),
        'parent_source_map_sha256':parent_binding['parent_source_map_sha256'],'parent_source_zip_sha256':parent_binding['parent_source_zip_sha256'],
        'files':[{'path':n,'sha256':mapping[n],'bytes':len(bodies[n]),'origin':'900_02_TEST_INPUT_FIX' if n==TARGET else 'EXACT_900_01_BYTES',
            'parent_sha256':parent_map[n]} for n in mapping],'new_binary_sha256':None})
    ast.parse(Path(__file__).read_text(encoding='utf-8'))
    save('ARTIFACT-VALIDATION.json',{'status':'OFFLINE_ARTIFACT_CHECKS_PASS_NOT_GO_RESULT','source_tree_map_zip_files':900,
        'exact_single_test_delta':True,'other899_exact':True,'four_CFGs_parent_byte_exact':True,
        'original11_assertion_blocks_retained':True,'original_threshold_cfg_identical':True,'no_sleep_or_instance_tail_write':True,
        'real_WorkTicket_calls_and_counter_assertions_present':True,'four_window_loops_preserved':True,
        'Python_sealing_script_AST':'PASS','Go_build_test_gofmt_native_HTTP_services':0})
    save('FINAL-CANDIDATE-RECEIPT.json',{'state':'FROZEN_900_02_DETERMINISTIC_TEST_INPUT_ONLY_NEW_QUALIFICATION_PENDING',
        'created_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'source_files':900,'product_delta_files':1,
        'changed_test':TARGET,'changed_test_sha256':mapping[TARGET],
        'source_zip':{'path':str(archive),'sha256':sha(archive.read_bytes())},
        'source_map':{'path':str(ROOT/'delivery/FILES-SHA256.json'),'sha256':sha((ROOT/'delivery/FILES-SHA256.json').read_bytes())},
        'provenance_map_sha256':sha((ROOT/'SOURCE-MAP.json').read_bytes()),'parent_binding_sha256':sha((ROOT/'PARENT-BINDING.json').read_bytes()),
        'assertion_preservation_sha256':sha((ROOT/'ASSERTION-PRESERVATION.json').read_bytes()),'four_CFGs':cfgs,
        'mechanism':'New allocated local InstanceView tail window after real WorkTicket progression; no live Signals setter',
        'original_W1':'PUBLIC_FAIL_PRESERVED; 9e not PASS; later SDK13/signals/public NOT_RUN',
        'new_binary':{'status':'NOT_BUILT','sha256':None},'new_go_targeted_public_build_gofmt':'NOT_RUN',
        'next_validation_order':'Fresh ticket: targeted routing guard first, then full public; exact scope/controller by E2E',
        'parent_900_01_or_old_failure_or_tickets_modified_or_reused':False,
        'all_production_paths_and_four_CFG_bytes_unchanged':True,
        'P06_capacity_previous_reviews':'Historical references only; no qualification transfer; new source binding by E2E',
        'controller_writer':'Original E2E only','product_writer':'Original sole integrator90d',
        'recipients':['01a1d4a5-9e7a-7651-a8ba-7e789db65f89','01a1d4a5-a285-7a91-ba62-c3b0d6c07853','01a1d356-9a61-7e83-856d-6fbbf3f7fe90']})
    for p in ROOT.rglob('*.json'):load(p)
    index={p.relative_to(ROOT).as_posix():sha(p.read_bytes()) for p in sorted(ROOT.rglob('*')) if p.is_file()
        and not (p.parent==ROOT and p.name in ('FILES-SHA256.json','CANDIDATE-SEAL.json'))}
    save('FILES-SHA256.json',index)
    save('CANDIDATE-SEAL.json',{'kind':'900_02_ARTIFACT_ONLY_NOT_RUNTIME_PASS',
        'receipt_sha256':sha((ROOT/'FINAL-CANDIDATE-RECEIPT.json').read_bytes()),'index_sha256':sha((ROOT/'FILES-SHA256.json').read_bytes()),
        'source_zip_sha256':sha(archive.read_bytes()),'source_map_sha256':sha((ROOT/'delivery/FILES-SHA256.json').read_bytes()),'indexed_files':len(index)})
    for n,want in index.items():assert sha((ROOT/n).read_bytes())==want
    print(json.dumps({'source_files':900,'single_test_delta':TARGET,'new_test_sha256':mapping[TARGET],
        'source_zip_sha256':sha(archive.read_bytes()),'source_map_sha256':sha((ROOT/'delivery/FILES-SHA256.json').read_bytes()),
        'receipt_sha256':sha((ROOT/'FINAL-CANDIDATE-RECEIPT.json').read_bytes()),'index_sha256':sha((ROOT/'FILES-SHA256.json').read_bytes()),
        'seal_sha256':sha((ROOT/'CANDIDATE-SEAL.json').read_bytes()),'indexed_files':len(index),'Go_gofmt_or_ticket_rerun':0}))

if __name__=='__main__':main()
