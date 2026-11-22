from pathlib import Path
import hashlib,json,re,datetime
ROOT=Path(__file__).resolve().parent
CANDIDATE=ROOT.parent.parent/'c32-online-epochs-candidate-20261106'
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
identity_path=CANDIDATE/'source-identity.json'
identity=json.loads(identity_path.read_text(encoding='utf-8-sig'))
checks=[]
for e in identity['source_inputs']:
    p=Path(e['path']);digest=sha(p)
    checks.append({'path':str(p),'bytes':p.stat().st_size,'sha256':digest,'frozen_sha256':e['sha256'],'match':digest==e['sha256'] and p.stat().st_size==e['bytes']})
assert all(e['match'] for e in checks)
binary=identity['binary'];assert sha(binary['path'])==binary['sha256']
old_receipt=CANDIDATE/'validation/race-routing.json'
old_log=CANDIDATE/'validation/race-routing.log'
old=json.loads(old_receipt.read_text(encoding='utf-8-sig'))
assert sha(old_log)==old['log_sha256']
formal=json.loads((ROOT/'candidate-fixed-internal-race.json').read_text(encoding='utf-8'))
clean=json.loads((ROOT/'smoke-final-clean.json').read_text(encoding='utf-8'))
negative=json.loads((ROOT/'smoke-final-negative.json').read_text(encoding='utf-8'))
log=(ROOT/'candidate-fixed-internal-race.log').read_text(encoding='utf-8')
negative_text=(ROOT/'smoke-final-negative.log').read_text(encoding='utf-8')
assert formal['exit_code']==0 and 'WARNING: DATA RACE' not in log
assert clean['exit_code']==0 and negative['exit_code']!=0 and 'WARNING: DATA RACE' in negative_text
process=json.loads((ROOT/'process-check.json').read_text(encoding='utf-8-sig'))
assert process['active_count']==0
result={'schema':'routecache_windows_race_supplement_v1','verdict':'PASS','platform':'windows/amd64','CGO_ENABLED':1,'race_detector_enabled':True,
    'candidate_source_identity_path':str(identity_path),'candidate_source_identity_sha256':sha(identity_path),'source_files_verified':len(checks),'source_matches_freeze':True,
    'candidate_binary':binary,'candidate_normal_binary_unchanged':True,'source_checks':checks,
    'formal_test':formal,'top_level_tests_passed':len(re.findall(r'^--- PASS:',log,re.M)),
    'optional_replay_skipped':bool(re.search(r'^--- SKIP: TestOnlineEpochsHistoricalReplay',log,re.M)),
    'clean_control':clean,'negative_control':negative,'negative_control_DATA_RACE_observed':True,
    'isolated_import_fix':json.loads((ROOT/'private-importlib-receipt.json').read_text(encoding='utf-8')),
    'old_failure_preserved':{'path':str(old_log),'sha256':sha(old_log),'status':'NOT_SUCCESSFULLY_EXECUTED_IN_PREVIOUS_ROUND'},
    'process_cleanup':process,'earlier_probe_PIDs':'Not captured; not reconstructed. Final controls and formal Go process PID/create_time captured.',
    'performance_processes_started':0,'new_charge_seconds':0,
    'space':{'own_race_directory_bytes_before_result_index':sum(p.stat().st_size for p in ROOT.rglob('*') if p.is_file()),
             'shared_cache':str(CANDIDATE/'scratch/go-cache'),'separate_cache_created':False,'shared_cache_increment_bytes':'UNKNOWN: no per-cache start snapshot captured'},
    'limitations':['Executed Windows/amd64 instrumented targeted M7 tests only, not a proof of all interleavings or production absence of races.',
                   'Private import-library repair is scoped to the three observed broken synchronization imports; installed MinGW was not globally upgraded.',
                   'Optional historical replay test was skipped; its earlier offline result is separate and is not reclassified as race-checked.',
                   'External-link experiment produced WinError193 and is not a successful detector execution; successful tests used Go default internal linking.'],
    'primary_sources':['https://go.dev/doc/articles/race_detector','https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-waitonaddress','https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-wakebyaddresssingle'],
    'at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
(ROOT/'race-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
entries=[]
for p in sorted(ROOT.rglob('*')):
    if p.is_file() and p.name not in ('evidence-index.json',):entries.append({'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p)})
(ROOT/'evidence-index.json').write_text(json.dumps({'files':entries,'index_self_excluded':True,'new_charge_seconds':0},ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'verdict':result['verdict'],'source_files_verified':len(checks),'top_level_tests_passed':result['top_level_tests_passed'],
    'race_result_sha256':sha(ROOT/'race-result.json'),'evidence_index_sha256':sha(ROOT/'evidence-index.json'),
    'own_race_directory_bytes':sum(p.stat().st_size for p in ROOT.rglob('*') if p.is_file())}))
