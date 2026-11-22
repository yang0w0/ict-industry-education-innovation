"""Derive the runner from closed, read-only evidence; preserve lineage hashes."""
import ast,hashlib,importlib.util,json
from pathlib import Path
R=Path(__file__).resolve().parent
P=R.parent/'routecache-cache-stability-20261115-01'
assert not (R/'manifest.json').exists()
runner=(P/'run.py').read_text(encoding='utf-8-sig')
start=runner.index('        for name,port,model,flags in [')
end=runner.index('        vector=request(',start)
runner=runner[:start]+'''        name,port,model='embedding',19481,'bge-small-zh-v1.5-f16.gguf'
        p=self.start(name,[assets/'llamacpp/llama-server.exe','-m',assets/'models'/model,'--host','127.0.0.1',
            '--port',port,'--no-webui','-t','4','-ngl','0','--embedding','-c','2048','-np','8'])
        self.ready(port,'/health',p)
        runtime=json.loads((R/'reranker-runtime.json').read_text(encoding='utf-8'))
        args=runtime['args']
        assert args[args.index('-t')+1]==args[args.index('-tb')+1]==args[args.index('-np')+1]=='16'
        assert args[args.index('-c')+1]=='4096'
        p=self.start('reranker',[runtime['executable'],*args]);self.ready(runtime['port'],'/health',p)
        self.write('reranker-runtime-observed.json',dict(pid=p.pid,args=psutil.Process(p.pid).cmdline(),profile=runtime))
'''+runner[end:]
runner=runner.replace("self.arm['name']=='M2'","self.arm.get('module')=='M2'")
runner=runner.replace("    for arm in manifest['arms']:\n        args=[str(gateway_for(arm))", "    for arm in manifest['arms']:\n        if arm['mode']=='direct':continue\n        args=[str(gateway_for(arm))",1)
needle="def assert_manifest(manifest):\n"
runner=runner.replace(needle,needle+"    assert sha(R/'protocol.json')==manifest['protocol_sha256'],'protocol changed'\n    assert sha(R/'reranker-runtime.json')==manifest['reranker_runtime_sha256'],'runtime changed'\n",1)
runner=runner[:runner.index('def main():')]+'''def main():
    parser=argparse.ArgumentParser();parser.add_argument('--only',nargs='*');parser.add_argument('--preflight-only',action='store_true');opts=parser.parse_args()
    manifest=json.loads((R/'manifest.json').read_text(encoding='utf-8'))
    assert_manifest(manifest)
    assert free_ports()==PORTS,'occupied experiment ports: do not stop external processes'
    assert psutil.virtual_memory().available>6*2**30,'insufficient free memory'
    checks=preflight(manifest)
    if opts.preflight_only:print('PREFLIGHT PASS',checks,flush=True);return
    assert not opts.only,'partial selection not admitted in the frozen full campaign'
    import analyze
    labels={x['session_id']:x for x in analyze.lines(LABELS)};inputs=list(analyze.lines(INPUT))
    global_lock=W/'routecache-performance-runtime.lock.json'
    lock=R/'runtime.lock.json';started=time.monotonic();complete=False
    owner=dict(pid=os.getpid(),created_unix=time.time(),root=str(R),request='2026-11-15 rigorous module and overall 16-thread benchmark')
    with global_lock.open('x',encoding='utf-8') as stream:json.dump(owner,stream)
    try:
        with lock.open('x',encoding='utf-8') as stream:json.dump(owner,stream)
        save('runtime-admission.json',dict(owner=owner,ports_free=free_ports(),memory_available_bytes=psutil.virtual_memory().available,
            protocol_sha256=manifest['protocol_sha256'],candidate_sha256=sha(gateway_for({})),preflight=checks))
        for i,arm in enumerate(manifest['arms'],1):
            receipt=R/'runs'/arm['name']/'receipt.json'
            if receipt.exists():raise RuntimeError('existing window preserved; no silent reuse or retry: '+arm['name'])
            assert_manifest(manifest)
            save('progress.json',dict(state='RUNNING',index=i,planned=len(manifest['arms']),current=arm['name'],completed=i-1,elapsed_seconds=time.monotonic()-started))
            print('WINDOW '+str(i)+'/'+str(len(manifest['arms']))+' '+arm['name'],flush=True)
            if not Arm(arm).execute():raise RuntimeError('window runtime failed: '+arm['name'])
            begin=time.monotonic();s,rows=analyze.analyze_arm(arm,labels,inputs)
            save('latest-window.json',dict(name=arm['name'],n=s['requests'],p99=s['raw_wire_ttft_ms']['p99'],
                tpot=s['all']['tpot_ms']['mean'],origin_tpot=s['origin']['tpot_ms']['mean'],rps=s['native_request_rps'],
                cache_paths=s['cache_paths'],audit=s['status'],errors=s['errors'],new_reuse=s['audit'].get('new_reused'),analysis_seconds=time.monotonic()-begin))
            print('RESULT '+json.dumps(json.loads((R/'latest-window.json').read_text(encoding='utf-8')),ensure_ascii=False),flush=True)
            if s['status']!='PASS':raise RuntimeError('request audit failed; raw records retained: '+arm['name'])
            save('progress.json',dict(state='RUNNING',last_complete=arm['name'],completed=i,planned=len(manifest['arms']),elapsed_seconds=time.monotonic()-started))
        complete=True
        save('closed.json',dict(all_ports_free=free_ports()==PORTS,elapsed_seconds=time.monotonic()-started,completed=len(manifest['arms'])))
    except BaseException:
        save('runtime-failure.json',dict(error=traceback.format_exc(),elapsed_seconds=time.monotonic()-started,ports_free=free_ports()))
        raise
    finally:
        if lock.exists() and json.loads(lock.read_text(encoding='utf-8')).get('pid')==os.getpid():lock.unlink()
        if global_lock.exists() and json.loads(global_lock.read_text(encoding='utf-8')).get('pid')==os.getpid():global_lock.unlink()
        save('runtime-ended.json',dict(complete=complete,elapsed_seconds=time.monotonic()-started,ports_free=free_ports()))
    for script in ['analyze.py','paired_stats.py','verify.py','report.py']:
        result=subprocess.run([sys.executable,str(R/script)],cwd=R,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        (R/(script+'.log')).write_bytes(result.stdout)
        print(script+' EXIT '+str(result.returncode),flush=True)
        if result.returncode:raise RuntimeError('offline stage failed; see retained log: '+script)
    save('finished.json',dict(status='COMPLETE',groups=len(manifest['arms']),elapsed_seconds=time.monotonic()-started,
        all_ports_free=free_ports()==PORTS,evidence_status=json.loads((R/'verification.json').read_text(encoding='utf-8'))['status']))
    print('CAMPAIGN COMPLETE',flush=True)

if __name__=='__main__':main()
'''
(R/'run.py').write_text(runner,encoding='utf-8')
analyzer=(P/'analyze_offline_v2.py').read_text(encoding='utf-8-sig')
assert 'math.ceil(len(data)*p/100)' in analyzer
analyzer=analyzer.replace('math.ceil(len(data)*p/100)','((len(data)*p+99)//100)')
(R/'analyze.py').write_text(analyzer,encoding='utf-8')
for file in ['prepare.py','run.py','analyze.py','paired_stats.py','verify.py','report.py']:
    ast.parse((R/file).read_text(encoding='utf-8'),filename=file)
(R/'harness-lineage.json').write_text(json.dumps(dict(parent=str(P),parent_runner_sha256=hashlib.sha256((P/'run.py').read_bytes()).hexdigest(),
    parent_analyzer_sha256=hashlib.sha256((P/'analyze_offline_v2.py').read_bytes()).hexdigest(),
    changes=['new frozen 72-window protocol','rerank t16/tb16/np16/c4096','direct preflight skipped','exclusive runtime ownership','audit every closed window',
    'exact rational NR ranks; no floating ceil off-by-one','new paired statistics, integrity verification and report']),indent=2),encoding='utf-8')
print('HARNESS AST, dependency, lineage PASS; no service started')
