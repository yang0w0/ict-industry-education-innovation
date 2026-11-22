"""Only signed Job child: narrow real Go product tests, then one gateway build."""
import argparse,json,os,subprocess,sys,time,traceback,shutil
from pathlib import Path

ROOT=Path(__file__).resolve().parent
BASE=ROOT/'controller-kernel'
sys.path.insert(0,str(BASE));sys.path.insert(0,str(BASE/'support'))
from protocol import read,checked,require,sha
from json_persistence import save


def source_exact():
    expected=read(ROOT/'delivery/FILES-SHA256.json')
    files={p.relative_to(ROOT/'source').as_posix() for p in (ROOT/'source').rglob('*') if p.is_file()}
    return files==set(expected) and all(sha(ROOT/'source'/name)==want for name,want in expected.items())


def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--claim',type=Path,required=True);a=p.parse_args()
    import psutil,win32api,win32job
    claim=read(a.claim);parent=psutil.Process(os.getppid())
    require(parent.pid==claim['actor_pid'] and parent.create_time()==claim['actor_create_time'],'signed parent missing')
    require(os.environ.get('CACHE_891_TICKET_SHA')==claim['ticket_sha256'],'ticket context missing')
    require(win32job.IsProcessInJob(win32api.GetCurrentProcess(),None),'Go actor outside owned Job')
    require(a.out.resolve()==Path(claim['output']).resolve() and a.out.resolve().is_relative_to((ROOT/'runs').resolve()),'output escape')
    plan=read(ROOT/'PLAN.json');binding=read(ROOT/'BINDINGS.json')
    end_wall=claim['entry_wall']+plan['limits']['wall_seconds']-plan['limits']['return_reserve_seconds']
    end_mono=claim['entry_monotonic']+plan['limits']['wall_seconds']-plan['limits']['return_reserve_seconds']
    env=dict(os.environ,CGO_ENABLED='0',GOMAXPROCS='2',GOENV='off',GOFLAGS='-mod=readonly -p=1',
        GOTOOLCHAIN='local',GOWORK='off',GOPROXY='off',GOSUMDB='off',GOTELEMETRY='off')
    for name,key in [('gocache','GOCACHE'),('gotmp','GOTMPDIR'),('temp','TEMP'),('gopath','GOPATH')]:
        path=a.out/name;path.mkdir();env[key]=str(path)
    env['TMP']=env['TEMP'];env['GOROOT']=binding['goroot'];env['GOMODCACHE']=str(a.out/'modcache')
    result={'status':'FAIL','commands':[],'built_binaries':{'gateway.exe':None,
        'mock-backend.exe':binding['binaries']['mock-backend.exe']},'public_oracles':'NOT_RUN','no_business_benchmark':True}
    try:
        require(source_exact(),'source changed before Go')
        save(a.out/'BUDGET.json',{'phase':'private-module-cache-copy','expires_unix':min(end_wall,claim['entry_wall']+120),
            'expires_monotonic':min(end_mono,claim['entry_monotonic']+120)})
        shutil.copytree(binding['module_cache_source'],a.out/'modcache')
        actual_files={p.relative_to(a.out/'modcache').as_posix() for p in (a.out/'modcache').rglob('*') if p.is_file()}
        require(actual_files==set(binding['module_cache_files']),'unsealed/missing private module-cache file')
        for name,want in binding['module_cache_files'].items():
            require(sha(a.out/'modcache'/name)==want,'copied module dependency drift: '+name)
        for step in plan['commands']:
            remain=min(end_wall-time.time(),end_mono-time.monotonic())
            require(remain>0,'total budget exhausted before next command')
            timeout=min(step['seconds_max'],remain)
            save(a.out/'BUDGET.json',{'phase':step['name'],'expires_unix':time.time()+timeout,
                'expires_monotonic':time.monotonic()+timeout})
            argv=[str(x).replace('<RUN>',str(a.out)).replace('<SOURCE>',str(ROOT/'source')) for x in step['argv']]
            with (a.out/(step['name']+'.stdout.log')).open('xb') as stdout,(a.out/(step['name']+'.stderr.log')).open('xb') as stderr:
                began=time.monotonic()
                child=subprocess.run(argv,cwd=ROOT/'source',env=env,stdout=stdout,stderr=stderr,
                    timeout=timeout,creationflags=subprocess.CREATE_NO_WINDOW)
            row={'name':step['name'],'argv':argv,'exit_code':child.returncode,'elapsed_seconds':time.monotonic()-began,
                 'checks_pass':child.returncode==0,'source_post_exact':source_exact()}
            result['commands'].append(row);save(a.out/'GO-PROGRESS.json',result)
            require(row['checks_pass'] and row['source_post_exact'],'first Go/source failure; do not continue')
            if step['name']=='public-controls':
                events=[json.loads(x) for x in (a.out/'public-controls.stdout.log').read_text(encoding='utf-8-sig').splitlines() if x.strip()]
                names={x['Test'] for x in events if x.get('Action')=='run' and x.get('Test')}
                require(set(plan['expected_test_tops']).issubset(names),'declared regression top not actually executed')
                leaves={n for n in names if not any(other.startswith(n+'/') for other in names)}
                outcomes={x['Test']:x['Action'] for x in events if x.get('Test') and x.get('Action') in ('pass','fail','skip')}
                require(leaves and all(outcomes.get(n)=='pass' for n in leaves),'missing/failing/skipped real control leaf')
                require(set(plan['expected_new_control_leaves']).issubset(leaves),'new public/expiry oracle not actually executed')
                require(not any(x.get('Action') in ('fail','skip') for x in events),'Go fail/skip retained')
                result['actual_test_summary']={'top':sum('/' not in n for n in names),'leaf_pass':len(leaves),'fail':0,'skip':0}
        result['built_binaries']['gateway.exe']=sha(a.out/'gateway.exe')
        result['public_oracles']='DIRECTED_GO_SCOPE_ONLY; see actual per-leaf raw JSON'
        result['status']='COMPLETE'
    except BaseException:
        result['first_error']=traceback.format_exc();raise
    finally:
        result['source_map_sha256']=sha(ROOT/'delivery/FILES-SHA256.json')
        result['finished_unix']=time.time();save(a.out/'DRIVER-RESULT.json',result)
    return 0


if __name__=='__main__':raise SystemExit(main())
