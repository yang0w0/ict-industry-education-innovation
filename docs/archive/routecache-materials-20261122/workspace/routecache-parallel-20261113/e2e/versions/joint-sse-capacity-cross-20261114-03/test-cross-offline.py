"""Synthetic provenance/artifact controls. No Go/compiler/Job/services invoked."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import copy,json,os,sys,tempfile
from prepare import ROOT,sha,save
from cross_artifact_gate import evaluate
from go_json_gate import evaluate as evaluate_events
import test_binary_receipt_wrapper as wrapper
checks=[]
AUDIT=ROOT/'audits/cross-offline-01';assert not AUDIT.exists();AUDIT.mkdir(parents=True)

def artifacts(root):
    product='1'*64;composition='2'*64
    cfg={'gateway_config':{'Routing':{'CapacityObserver':{'Enabled':True},'LogDecisions':False},'Metrics':{'LatencyPhases':{'Enabled':False}}},'scheduler_config':{n:{'Enabled':False} for n in ['Queue','InputIsolation','OutputPools','DecodeGuard']},'capacity_registry_enabled':True,'cache_installed':False,'collector_started':False,'synthetic_scrapes':0,'transport_callbacks_injected':0}
    link={'expected_Do':1,'generated_Do':1,'linked_Do':1,'missing_Do':0,'opaque_entry_token':'UNKNOWN_NOT_EXPOSED','sample_status':'UNKNOWN_NO_COLLECTOR','sample_valid':False,'sample_unknown':'missing_sample'}
    names=['JOINT-CAP-ORD01','JOINT-CAP-ORD02-WRITE-CANCEL'];data={}
    for name in names:
        events=[{'kind':'release.entry'} for _ in range(4)]+[{'kind':'cross.actual_configuration','fields':copy.deepcopy(cfg)},{'kind':'cross.missing_sample_assertion','fields':{'missing_sample_retained':True,'numeric_placeholders_are_measurements':False}},{'kind':'cross.linked_denominators','fields':copy.deepcopy(link)}]
        data[name+'.json']={'case':name,'status':'EVIDENCE_READY_NO_PRIOR_VIOLATIONS','violations':[],'candidate_manifest_sha256':product,'fixture_manifest_sha256':composition,'events':events}
    data['JOINT-CAP-CROSS-LINK.json']={'status':'CROSS_LINKED_NO_PRIOR_VIOLATIONS','candidate_manifest_sha256':product,'fixture_manifest_sha256':composition,
      **{n:2 for n in ['expected_Do','generated_Do','captured_entries','expected_case_artifacts','written_case_artifacts','linked_Do']},'missing_linked_Do':0,'all_subcases_joined':True,'distinct_ctx_trace_and_lineage':True,'join_evidence_status':'REAL_ACTORS_JOINED_REGISTRATION_SEALED','actual_teardown_proofs':{n:{'joined':True} for n in names},'entries':[{'opaque_token':'UNKNOWN_NOT_EXPOSED'} for _ in names],'transport_callbacks_injected':0,'collector_started':False,'original_P06_qualification_transferred':False}
    return data,product,composition
def write_data(path,data):
    path.mkdir()
    for n,v in data.items():save(path/n,v)
data,product,composition=artifacts(AUDIT)
write_data(AUDIT/'positive-artifacts',data);assert evaluate(AUDIT/'positive-artifacts',product,composition)['release_entry_count']==8
checks.append('positive synthetic 2case8entry+summary accepted')
for label,mutate in [
 ('wrong product',lambda d:d['JOINT-CAP-ORD01.json'].update(candidate_manifest_sha256='0'*64)),
 ('missing release',lambda d:d['JOINT-CAP-ORD01.json']['events'].pop(0)),
 ('unjoined actor',lambda d:d['JOINT-CAP-CROSS-LINK.json']['actual_teardown_proofs']['JOINT-CAP-ORD01'].update(joined=False)),
 ('context masquerades as token',lambda d:d['JOINT-CAP-CROSS-LINK.json']['entries'][0].update(opaque_token='ctx-address')),
 ('fake sample',lambda d:d['JOINT-CAP-ORD01.json']['events'][-1]['fields'].update(sample_valid=True)),
 ('wrong actual CFG',lambda d:d['JOINT-CAP-ORD01.json']['events'][4]['fields']['scheduler_config']['Queue'].update(Enabled=True)),
]:
    bad=copy.deepcopy(data);mutate(bad);path=AUDIT/label;write_data(path,bad)
    try:evaluate(path,product,composition)
    except AssertionError:checks.append('rejected: '+label)
    else:raise AssertionError(label+' accepted')
package='maas-smart-gateway/internal/api';root='TestJointCapacityOrdinaryDoCleanup';names=[root,root+'/completion',root+'/write_failure']
rows=[{'Package':package,'Action':'start'}]
for n in names:rows.extend([{'Package':package,'Test':n,'Action':'run'},{'Package':package,'Test':n,'Action':'pass'}])
rows.append({'Package':package,'Action':'pass'})
assert evaluate_events(rows,package,[root],names[1:])['state']=='PASS'
for label,bad in [('extra original P06 root',rows+[{'Package':package,'Test':'TestOrdinaryLifecycleORD01','Action':'run'}]),('missing cancellation leaf',[r for r in rows if r.get('Test')!=names[2]]),('duplicate terminal',rows+[{'Package':package,'Test':root,'Action':'pass'}]),('skipped case',[dict(r,Action='skip') if r.get('Test')==names[1] and r['Action']=='pass' else r for r in rows])]:
    assert evaluate_events(bad,package,[root],names[1:])['state']=='FAIL';checks.append('rejected JSON: '+label)

def wrapper_case(label,info_rc=0,test_rc=0,foreign=False,wrong_run=False):
    case=AUDIT/label;case.mkdir();(case/'bin').mkdir();(case/'runs/cross-01').mkdir(parents=True)
    save(case/'SIMULATION.json',{'simulation_only':True,'native':'MOCKED_NOT_RUN'})
    go=case/'go-SYNTHETIC.exe';go.write_bytes(b'MZ_SYNTHETIC_NEVER_EXECUTED')
    binary=case/('foreign.test.exe' if foreign else 'runtime/gotmp/go-build-SYNTHETIC/api.test.exe');binary.parent.mkdir(parents=True,exist_ok=True);binary.write_bytes(b'MZ_SYNTHETIC_TEST_NEVER_EXECUTED')
    save(case/'SOURCE-IDENTITY.json',{'simulation_only':True});save(case/'COMPOSITION.json',{'simulation_only':True})
    req={'go_executable':str(go),'toolchain_pins':{str(go):sha(go)},'product_source_map_sha256':'1'*64,'composition_sha256':sha(case/'COMPOSITION.json')}
    save(case/'MACHINE-REQUEST-CROSS.json',req)
    args=['script',str(binary),'-test.run='+('^WRONG$' if wrong_run else '^TestJointCapacityOrdinaryDoCleanup$'),'-test.count=1','-test.v=test2json','-test.timeout=1m30s','-test.paniconexit0']
    calls=[]
    def fake_run(argv,**kwargs):
        calls.append(argv)
        if argv[0]==str(go):kwargs['stdout'].write(b'SYNTHETIC_BUILDINFO_NOT_NATIVE');return SimpleNamespace(returncode=info_rc)
        assert kwargs['stdout'] is sys.stdout and kwargs['stderr'] is sys.stderr,'SUT streams not explicitly connected'
        return SimpleNamespace(returncode=test_rc)
    with patch.object(wrapper,'ROOT',case),patch.object(sys,'argv',args),patch.object(wrapper.subprocess,'run',side_effect=fake_run),patch.dict(os.environ,{'RC_ORD_CANDIDATE_MANIFEST_SHA256':req['product_source_map_sha256'],'RC_ORD_FIXTURE_MANIFEST_SHA256':req['composition_sha256']}):
        if foreign or wrong_run or info_rc:
            try:wrapper.main()
            except AssertionError:pass
            else:raise AssertionError('invalid wrapper input accepted')
            assert len(calls)==(1 if info_rc else 0)
        else:
            assert wrapper.main()==test_rc and len(calls)==2
            try:wrapper.main()
            except FileExistsError:pass
            else:raise AssertionError('second test invocation admitted')
            assert len(calls)==2
    checks.append('wrapper synthetic: '+label)
for args in [('positive retained binary',),('native failure preserved',0,1),('buildinfo failure stops test',1),('foreign binary refused',0,0,True),('wrong selector refused',0,0,False,True)]:wrapper_case(*args)
save(ROOT/'CROSS-OFFLINE-CONTROLS.json',{'status':'PASS_SYNTHETIC_ONLY','checks':checks,'check_count':len(checks),'actual_Go_build_Job_services_HTTP':'NOT_RUN','actual_bin_and_runs_empty':not any((ROOT/'bin').iterdir()) and not any((ROOT/'runs').iterdir())})
print(json.dumps({'status':'PASS','controls':len(checks),'native':'NOT_RUN'}))
