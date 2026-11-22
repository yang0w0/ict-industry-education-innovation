"""Read-only C64 resource-stop and original PID/creation-time closure audit."""
from collections import Counter
import hashlib
import json
from pathlib import Path
from archive_replace import original_process_state,sha
from admission import LIMITS

BASE=Path(__file__).resolve().parent
ROOT=BASE/'matrix-001'
THRESHOLD=LIMITS['memory_floor_bytes']+LIMITS['next_action_memory_reserve_bytes']


def read(path):return json.loads(Path(path).read_text('utf-8'))
def records(path):return [json.loads(line) for line in Path(path).read_text('utf-8').splitlines() if line.strip()]
def identity(p):return p['pid'],p['create_time']


def main():
    target=ROOT/'c064-resource-stop-independent-v1.json'
    assert not target.exists()
    ledger=(BASE/'load-ledger.jsonl').read_bytes();checkpoint=read(ROOT/'checkpoint-c064-v4.json')
    assert checkpoint['state']=='incomplete' and checkpoint['completed_windows']==1 and checkpoint['expected_windows']==2
    assert checkpoint['new_activated_windows']==2 and checkpoint['formal_pairs_completed']==0
    source={str(ROOT/'checkpoint-c064-v4.json'):sha(ROOT/'checkpoint-c064-v4.json')}
    arms={};all_owned=set();controller_ids=set()
    for role,state in (('direct','nc'),('gateway','nt')):
        batch=ROOT/'batches'/f'c064-{role}';window=read(batch/'window.json')
        launch=read(batch/'launch.json');argv=launch['argv']
        flags={flag:argv[argv.index(flag)+1] for flag in ('--concurrency','--workers-max','--record-processors','--benchmark-duration','--benchmark-grace-period')}
        assert flags=={'--concurrency':'64','--workers-max':'16','--record-processors':'4','--benchmark-duration':'60','--benchmark-grace-period':'120'}
        assert window['owned_children_still_alive']==[]
        if role=='direct':assert window['state']=='complete' and window['exit_code']==0
        else:assert window['state']=='failed' and 'inherited_live_memory_floor_plus_next_action_reserve' in window['failure']
        samples=records(batch/'resources.jsonl');assert samples
        root_pid=window['aiperf_pid'];root_ctimes={p['create_time'] for s in samples for p in s['processes'] if p['pid']==root_pid}
        assert len(root_ctimes)==1;root_created=next(iter(root_ctimes))
        snapshots=[];duplicates=0;all_arm=set()
        for sample in samples:
            unique={}
            for process in sample['processes']:
                key=identity(process)
                if key in unique:duplicates+=1
                unique[key]=process
                if process['role']=='controller_capture':controller_ids.add(key)
                else:all_arm.add(key)
            groups={name:[] for name in ('controller','backend_named','preexisting_default_role','post_native_launch_default_role')}
            for process in unique.values():
                if process['role']=='controller_capture':group='controller'
                elif process['role']!='aiperf_client':group='backend_named'
                elif process['create_time']<root_created:group='preexisting_default_role'
                else:group='post_native_launch_default_role'
                groups[group].append(process)
            snapshots.append({'at_utc':sample['at_utc'],'elapsed_seconds':sample['elapsed_seconds'],
                'available_memory_bytes':sample['available_memory_bytes'],'mock_running':sample.get('mock_running'),
                'sampled_roles':dict(Counter(p['role'] for p in unique.values())),
                'groups':{name:{'count':len(items),'rss_sum_bytes':sum(p['rss'] for p in items)} for name,items in groups.items()},
                'total_unique_owned_and_controller_RSS_sum_bytes':sum(p['rss'] for p in unique.values()),
                'native_root_RSS_bytes':unique.get((root_pid,root_created),{}).get('rss'),
                'inventory_errors':sample['inventory_errors']})
        closed=read(ROOT/'c064'/state/'role-closed.json')
        assert closed['closed'] is True and closed['error'] is None and closed['surviving_owned_pids']==[]
        lifecycle=records(ROOT/'c064'/state/'lifecycle.jsonl')
        starts=[p for p in lifecycle if p.get('event')=='PROCESS_STARTED']
        assert {(p['name'],p['pid'],p['create_time']) for p in starts}=={(p['name'],p['pid'],p['create_time']) for p in closed['processes']}
        assert lifecycle[-1]['event']=='STACK_CLOSED'
        for process in starts:
            assert process['name'] in ('mock','gateway','qdrant','embedding','reranker')
            stopped=[p for p in lifecycle if p.get('event')=='PROCESS_STOPPED' and identity(p)==identity(process)]
            assert len(stopped)==1 and stopped[0]['surviving_owned_pids']==stopped[0]['unknown_owned_pids']==[]
            all_arm.add(identity(process))
        observed=[]
        for pid,created in sorted(all_arm):
            now=original_process_state(pid,created)
            assert now['state'] in ('original_exited','pid_absent_original_exited','pid_reused_original_exited')
            observed.append({'pid':pid,'create_time':created,'current_original_state':now})
        all_owned.update(all_arm)
        breaches=[s for s in snapshots if s['available_memory_bytes']<THRESHOLD]
        if role=='gateway':
            assert len(breaches)==1 and breaches[0]==snapshots[-1]
            assert snapshots[-1]['available_memory_bytes']==7656587264 and snapshots[-1]['mock_running']==63
        else:assert not breaches
        terminal=read(batch/'native/closed.json')
        assert all(not p['surviving_owned_pids'] and not p['unknown_owned_pids'] for p in terminal['process_exits'])
        for path in (batch/'resources.jsonl',batch/'launch.json',batch/'window.json',batch/'native/closed.json',ROOT/'c064'/state/'role-closed.json',ROOT/'c064'/state/'lifecycle.jsonl'):
            source[str(path)]=sha(path)
        arms[role]={'launch_flags':flags,'window_state':window['state'],'root_pid':root_pid,'root_create_time':root_created,
            'samples':snapshots,'original_closed_identities':observed,'backend_named_processes':closed['processes'],
            'duplicate_identity_occurrences_deduplicated':duplicates,
            'minimum_available_memory_bytes':min(s['available_memory_bytes'] for s in snapshots),
            'peak_postlaunch_default_role_RSS_sum_bytes':max(s['groups']['post_native_launch_default_role']['rss_sum_bytes'] for s in snapshots),
            'peak_postlaunch_default_role_identity_count':max(s['groups']['post_native_launch_default_role']['count'] for s in snapshots),
            'memory_breach_count':len(breaches)}
    for name,digest in source.items():assert sha(Path(name))==digest
    assert (BASE/'load-ledger.jsonl').read_bytes()==ledger
    result={'accepted_resource_stop_audit':True,'scope':'closed_C64_partial_pair_resource_stop_only_no_performance_score',
        'checkpoint_state_preserved':'incomplete1/2','activated_arms':2,'charge_retained_seconds':500,'current_campaign_charge_seconds':36262,
        'formal_pairs_added':0,'live_memory_threshold_bytes':THRESHOLD,
        'stop_available_memory_bytes':7656587264,'below_threshold_bytes':THRESHOLD-7656587264,
        'arms':arms,'all_distinct_noncontroller_sampled_or_backend_identities_closed':len(all_owned),
        'controller_capture_identities_excluded_from_shutdown':[{'pid':pid,'create_time':ct} for pid,ct in sorted(controller_ids)],
        'RSS_scope':'Per snapshot RSS summed over unique(pid,create_time); RSS is working-set accounting, not PSS/commit or additive physical-memory attribution. Native root/launcher counts are not worker counts.',
        'label_limitation':'Sampler labels all unrecognized native/Stack descendant PIDs aiperf_client. Preexisting default-role processes are older than native root and cannot be its children. Postlaunch group is a native-launch population proxy; individual worker/orchestrator/backend-child classification and RSS per worker remain unknown.',
        'external_processes':'External qemu processes are outside this round ownership and were neither stopped nor modified. Their historic RSS and causal contribution are unmeasured in original samples.',
        'supported_next_step':'A new prospective BOTH-arm C64 protocol may reduce native workers-max16 to8 while retaining RP4/C64/backend capacity and Mock curve. It reduces configured worker-process upper bound; actual service/worker identity count, exact saved RSS/available-memory margin and performance effect require fresh guarded measurement. Both arms must start independently; completed old D cannot be paired with new O.',
        'unsupported_inference':'Do not attribute the entire available-memory drop to Gateway or external qemu, equate PID count with workers, lower memory safeguards, or call resource-stopped O a complete performance window.',
        'performance_metrics':None,'request_error_cancel_counts_for_failed_O':None,
        'source_sha256':source,'auditor_sha256':sha(Path(__file__)),'ledger_sha256_unchanged':hashlib.sha256(ledger).hexdigest(),
        'new_load_service_process_stop_or_global_inventory':False}
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'accepted_resource_stop_audit':True,'review_sha256':sha(target),'closed_identities':len(all_owned),
        'threshold':THRESHOLD,'shortfall':THRESHOLD-7656587264,
        'D':{k:arms['direct'][k] for k in ('minimum_available_memory_bytes','peak_postlaunch_default_role_RSS_sum_bytes','peak_postlaunch_default_role_identity_count')},
        'O':{k:arms['gateway'][k] for k in ('minimum_available_memory_bytes','peak_postlaunch_default_role_RSS_sum_bytes','peak_postlaunch_default_role_identity_count')}}))


if __name__=='__main__':main()
