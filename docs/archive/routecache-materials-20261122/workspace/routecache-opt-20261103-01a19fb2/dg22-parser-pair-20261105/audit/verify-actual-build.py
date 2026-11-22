"""Read-only independent check of the completed production O/P build."""
from pathlib import Path
import hashlib
import json
import sys
import psutil

sys.dont_write_bytecode=True
OUT=Path(__file__).resolve().parent
TASK=OUT.parent
PREPARE=TASK/'prepare'
ACTION=PREPARE/'controlled-build-01'


def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))


def sha(p):
    with Path(p).open('rb')as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    receipt=PREPARE/'build-receipt.json';d=read(receipt)
    assert sha(receipt)=='4a2635ff4c91971c6362e7602cbcb7d98dd65720fd63d554fb5e4c618c3399d4'
    assert d['state']=='complete' and not d.get('failure') and d['charged_seconds']==0 and d['no_native_requests']
    manifest=read(d['build_inputs']['path']);assert sha(d['build_inputs']['path'])==d['build_inputs']['sha256']
    assert d['source_before']==d['source_after']==manifest['source']
    source=d['source_before']['production_go_and_module_files']
    for path,digest in source.items():assert sha(path)==digest
    for key in ['compiler_and_standard_library_sha256','overlay_replacement_sha256']:
        for path,digest in manifest[key].items():assert sha(path)==digest
    resolved=ACTION/'resolved-package-inputs.json';resolved_map=read(resolved)['sha256']
    for path,digest in resolved_map.items():assert sha(path)==digest
    expected={'O':'8337d4dfa68ab23ee6bac1430409fa35c4d10c7c7aa32743a36155496aae09e2',
              'P':'2721b8a0a4cd51402139a3f15e0ee435af7f9513516ce1689dece36abadebe9d'}
    binaries=[]
    for variant,row in d['builds'].items():
        p=Path(row['path']);s=p.stat(follow_symlinks=False)
        assert s.st_size==row['bytes'] and sha(p)==row['sha256']==expected[variant] and row['build_exit_code']==0
        overlay=read(row['overlay']['path']);assert sha(row['overlay']['path'])==row['overlay']['sha256']
        assert len(overlay['Replace'])==2 and {Path(path).name for path in overlay['Replace']}=={'semantic_question_fact.go','semantic_embedding_question.go'}
        assert all(not Path(path).name.endswith('_test.go') for path in [*overlay['Replace'],*overlay['Replace'].values()])
        for original,replacement in overlay['Replace'].items():
            assert sha(replacement)==manifest['overlay_replacement_sha256'][replacement]
            if variant=='O':assert sha(original)==sha(replacement)
            else:assert sha(original)!=sha(replacement)
        command=row['command'];assert command['exit_code']==0 and command['env']['CGO_ENABLED']=='0'
        assert command['created_suspended_job_assigned_before_first_instruction'] and command['owned_job_kill_on_controller_handle_close']
        for key in ['GOCACHE','GOTMPDIR','TMP','TEMP','APPDATA','LOCALAPPDATA']:
            assert Path(command['env'][key]).is_relative_to(ACTION/'scratch')
        assert command['env']['GOENV']=='off' and command['env']['GOCACHEPROG']==''
        for key in ['stdout','stderr']:
            assert sha(command[key]['path'])==command[key]['sha256'] and Path(command[key]['path']).stat().st_size==command[key]['bytes']
        binaries.append({'variant':variant,'path':str(p),'bytes':s.st_size,'sha256':row['sha256'],'overlay_sha256':row['overlay']['sha256']})
    commands=[]
    for path in sorted(ACTION.glob('*-command.json')):
        command=read(path);assert command['exit_code']==0
        for key in ['stdout','stderr']:assert sha(command[key]['path'])==command[key]['sha256']
        assert command['created_suspended_job_assigned_before_first_instruction'] and command['owned_job_kill_on_controller_handle_close']
        commands.append({'path':str(path),'sha256':sha(path),'pid':command['pid'],'create_time':command['create_time'],'argv':command['argv'],'exit_code':0})
    assert len(commands)==4
    observations=[]
    for identity in d['owned_PID_creation']:
        try:
            p=psutil.Process(identity['pid']);created=p.create_time()
            assert abs(created-identity['create_time'])>=.001 or not p.is_running(),identity
            state='PID_REUSED_ORIGINAL_EXITED' if abs(created-identity['create_time'])>=.001 else 'ORIGINAL_EXITED'
        except psutil.NoSuchProcess:created=None;state='PID_ABSENT_ORIGINAL_EXITED'
        observations.append(dict(identity,current_creation_time=created,state=state))
    current_matches=[]
    for p in psutil.process_iter(['pid','name','create_time']):
        if (p.info['name']or'').lower() not in {'go.exe','compile.exe','link.exe'}:continue
        try:
            text=' '.join(p.cmdline()).casefold()
            if str(ACTION).casefold() in text:current_matches.append(p.info)
        except psutil.NoSuchProcess:pass
    assert not current_matches
    cleanup=d['cleanup'];assert cleanup['regenerable_scratch_removed_only_after_success']
    mapping=Path(cleanup['mapping']['path']);assert sha(mapping)==cleanup['mapping']['sha256']
    m=read(mapping);root=Path(m['root'])
    assert root==ACTION/'scratch' and not root.exists() and len(m['files'])==cleanup['exact_file_count']==2068
    for row in m['files']:
        p=Path(row['path']);assert p.is_relative_to(root) and row['links']==1 and not p.exists()
    assert not d['failed_scratch_still_present']
    peaks=d['resource_peak'];samples=d['resource_samples']
    assert peaks['action_bytes']<600*1024**2 and peaks['scratch_bytes']<480*1024**2 and peaks['binary_bytes']<=80*1024**2 and peaks['metadata_bytes']<26*1024**2
    for sample in samples:
        for key in peaks:assert sample[key]<=peaks[key]
        assert sample['available_memory_bytes']>=int(7.5*1024**3) and sample['disk_free_bytes']>=32*1024**3+64*1024**2
    baseline=read(TASK/'retained-baseline.json')
    for path,value in baseline['files'].items():assert sha(path)==value['sha256']
    admission=read(ACTION/'admission.json');auth=read(admission['authorization']['path'])
    assert sha(admission['authorization']['path'])==admission['authorization']['sha256'] and auth['charged_before']==d['ledger_after']==56012
    result={'passed':True,'receipt_sha256':sha(receipt),'build_inputs_sha256':d['build_inputs']['sha256'],'binaries':binaries,
        'production_source_count':len(source),'resolved_input_count':len(resolved_map),'compiler_stdlib_count':len(manifest['compiler_and_standard_library_sha256']),
        'all_current_selected_input_sha_match':True,'source_before_after_maps_equal':True,'retained_318_544_169_SHA_unchanged':True,
        'command_receipts':commands,'recorded_owned_PID_creation_checked':len(observations),'process_observations':observations,
        'live_processes_matching_counted_build_ACTION':current_matches,'OS_job_policy_recorded':'KILL_ON_JOB_CLOSE; suspended creation and assignment before resume',
        'exact_all_Job_membership_snapshot':'UNKNOWN: recorded sampled PID identities verified exited; no exhaustive OS Job member snapshot retained',
        'resource_peaks_observed':peaks,'resource_sample_count':len(samples),'resource_peak_scope':'sampled monitor peaks; separate maxima must not be added;650MiB was operational reserve, not a claimed exhaustive peak',
        'cleanup_exact_files_checked':len(m['files']),'cleanup_only_new_counted_scratch':True,
        'module_cache_evidence':'Builder before/after tree identity comparison reported unchanged; all retained resolved module input SHA independently match. Original whole-cache before table was not persisted for independent bytewise replay.',
        'native_requests':0,'charged_seconds':0}
    (OUT/'actual-build-review.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:result[k]for k in ['passed','production_source_count','resolved_input_count','recorded_owned_PID_creation_checked','cleanup_exact_files_checked','native_requests','charged_seconds']}))


if __name__=='__main__':main()
