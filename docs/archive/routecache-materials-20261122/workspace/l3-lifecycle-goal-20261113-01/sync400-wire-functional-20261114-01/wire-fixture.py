"""Executable real-gateway wire fixture. run requires a new existing-runner W2 binding."""
import time
ENTRY_WALL,ENTRY_MONO=time.time(),time.monotonic()
import argparse,base64,ctypes,http.client,json,os,socket,subprocess,sys,threading,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from admission import admit,checked,handle_identity,read,require,sha
from fixture_protocol import State,Server,completion,encode
from wire_oracles import read_wire,primary_oracle,stored_answer

def save(p,value):
    with Path(p).open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False)

def connection(port=48990,timeout=2):return http.client.HTTPConnection('127.0.0.1',port,timeout=timeout)
def headers(key):return {'Authorization':'Bearer '+key,'Content-Type':'application/json'}

def http_json(method,path,key,body=None,timeout=2,audit=None):
    conn=connection(timeout=timeout)
    began=time.monotonic_ns();status=None;error=None
    try:
        conn.request(method,path,body=encode(body) if body is not None else None,headers=headers(key))
        response=conn.getresponse();raw=response.read()
        status=response.status;return status,json.loads(raw)
    except BaseException as e:error=type(e).__name__;raise
    finally:
        conn.close()
        if audit:audit('setup_HTTP_attempt',method=method,path=path,status=status,error=error,elapsed_ns=time.monotonic_ns()-began)

def chat_request(cfg,question):
    return {'model':cfg['models'][0]['name'],'messages':[{'role':'user','content':question}],
        'stream':True,'temperature':0,'max_tokens':64}

def hidden_console():
    info=subprocess.STARTUPINFO();info.dwFlags|=subprocess.STARTF_USESHOWWINDOW;info.wShowWindow=0
    return {'creationflags':subprocess.CREATE_NEW_CONSOLE,'startupinfo':info}

SIGNAL_CODE=r'''import ctypes,sys,time
k=ctypes.WinDLL('kernel32',use_last_error=True)
H=ctypes.WINFUNCTYPE(ctypes.c_bool,ctypes.c_uint)
h=H(lambda event:True)
k.FreeConsole()
if not k.AttachConsole(int(sys.argv[1])):sys.exit(2)
k.SetConsoleCtrlHandler(h,True)
ok=k.GenerateConsoleCtrlEvent(1,0)
time.sleep(.15)
k.FreeConsole()
sys.exit(0 if ok else 3)
'''

def stop_gateway(proc,folder):
    began=time.monotonic();closed={'identity':handle_identity(proc._handle),'forced':False,'budget_seconds':8}
    try:
        if proc.poll() is None:
            signaled=subprocess.run([sys.executable,'-I','-B','-c',SIGNAL_CODE,str(proc.pid)],
                stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,timeout=max(.01,8-(time.monotonic()-began)))
            closed['signal_helper_exit']=signaled.returncode
            require(signaled.returncode==0,'owned console signal failed')
        proc.wait(timeout=max(.01,8-(time.monotonic()-began)))
    except BaseException as error:
        closed.update(forced=True,error=type(error).__name__+': '+str(error))
        if proc.poll() is None:proc.kill()
        proc.wait(timeout=2)
    finally:
        closed.update(exit_code=proc.returncode,elapsed_seconds=time.monotonic()-began,
            terminal_identity=handle_identity(proc._handle))
        save(folder/'gateway-closed.json',closed)
    require(closed['exit_code']==0 and not closed['forced'] and closed['elapsed_seconds']<=8,
        'abnormal gateway stop; actual forced/overbudget evidence retained')
    return closed

def wait_until(predicate,seconds,check):
    end=time.monotonic()+seconds
    while True:
        check();result=predicate()
        if result:return result
        require(time.monotonic()<end,'fixture readiness/barrier deadline')
        threading.Event().wait(.025)

def run_leaf(policy,case,cfg_ref,gateway,output,check_total):
    began=time.monotonic();leaf=output/policy/case['id'];leaf.mkdir(parents=True,exist_ok=False)
    cfg=read(checked(cfg_ref));main,other=cfg['auth']['api_keys'][:2];admin=cfg['auth']['admin_api_keys'][0]
    model=cfg['models'][0]['name'];st=State(case,leaf)
    try:server=Server(('127.0.0.1',48991),st)
    except BaseException:st.stream.close();raise
    serving=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.05});serving.start()
    proc=None;log=None;client=None;wire=None;replay=None;first_error=None;closed=None
    result={'root':'Sync400WireGate','policy':policy,'case':case['id'],'status':'FAIL',
        'functional_only':True,'performance_gain':'NOT_CLAIMED','Observer_nil':'UNKNOWN_NOT_EXPOSED_BY_HTTP; diag0 alone does not prove it'}
    def check():
        check_total();require(time.monotonic()-began<20,'per-leaf20s total including cleanup exceeded')
        if proc is not None:require(proc.poll() is None,'gateway exited before completion')
    try:
        runtime_cfg=leaf/'config.json';runtime_cfg.write_bytes(checked(cfg_ref).read_bytes())
        require(sha(runtime_cfg)==cfg_ref['sha256'],'actual full CFG bytes differ')
        env={k:v for k,v in os.environ.items() if not k.upper().startswith(('QDRANT__','LLAMA_ARG_','MAAS_GATEWAY_'))}
        env.update(GOMAXPROCS='2',MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE='1',MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS='0',
            NO_PROXY='127.0.0.1,localhost,::1',no_proxy='127.0.0.1,localhost,::1',HF_HUB_OFFLINE='1')
        argv=[str(gateway),'-config',str(runtime_cfg),'-semantic-shutdown-drain','8s']
        log=(leaf/'gateway.log').open('xb')
        proc=subprocess.Popen(argv,cwd=leaf,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,**hidden_console())
        save(leaf/'actual-start.json',{'actual_argv':argv,'executable_sha256':sha(gateway),'full_config_sha256':sha(runtime_cfg),
            'identity':handle_identity(proc._handle),'required_environment':{k:env[k] for k in ('GOMAXPROCS','MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE','MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS','NO_PROXY','HF_HUB_OFFLINE')},
            'complete_environment_sha256':__import__('hashlib').sha256(encode(dict(sorted(env.items())))).hexdigest(),
            'policy':policy,'configured_sync_budget_ms':cfg['cache']['l3']['sync_budget_ms'],
            'configured_query_budget_ms':cfg['cache']['l3']['query_budget_ms'],'actual_effective_budget_proof':'Per-request ordinary log checked after real wire request, not merely configured value.'})
        result['actual_environment_sha256']=__import__('hashlib').sha256(encode(dict(sorted(env.items())))).hexdigest()
        result['actual_full_config_sha256']=sha(runtime_cfg)
        def initial_ready():
            try:
                status,stats=http_json('GET','/debug/cache',main,timeout=.3,audit=st.event)
                sem=stats.get('semantic_l3',{})
                return stats if status==200 and sem.get('enabled') and sem.get('stage1_index',{}).get('ready') is True \
                    and sem.get('vectorwarm_result')=='ready' and sem.get('vectorwarm_errors',0)==0 else None
            except (OSError,http.client.HTTPException):return None
        save(leaf/'initial-debug.json',wait_until(initial_ready,4,check))
        seed=chat_request(cfg,case['seed_question']);seed['stream']=False
        status,receipt=http_json('POST','/__test/cache/seed',other if case['seed_tenant']=='other' else main,
            {'request':seed,'response':completion(case['cached_answer'],model,'fixture-cache'),
             'content_type':'application/json','store_semantic':True},audit=st.event)
        require(status==201 and receipt.get('stored') is True,'public semantic seed was not accepted')
        save(leaf/'seed-receipt.json',receipt)
        def profiled():
            status,stats=http_json('GET','/debug/cache',main,timeout=.3,audit=st.event);sem=stats.get('semantic_l3',{})
            index=sem.get('stage1_index',{})
            return stats if status==200 and sem.get('stores',0)>=1 and index.get('ready') is True \
                and index.get('entries',0)>=1 and sem.get('vectorwarm_result')=='ready' and not sem.get('vectorwarm_errors',0) and st.points else None
        ready=wait_until(profiled,3,check);save(leaf/'profile-ready.json',ready)
        with st.lock:
            initial_ids=set(st.points);st.armed=True
        save(leaf/'published-anchors.json',{'ids':sorted(initial_ids),'source':'Real gateway publicStore/StoreSemantic/profile HTTP PUT; no hand-crafted cache lookup result or copied query scopes.'})
        payload=chat_request(cfg,case['query_question']);payload_bytes=encode(payload);client=connection(timeout=3)
        (leaf/'primary-request.http-body.json').write_bytes(payload_bytes)
        started=time.monotonic_ns();client.request('POST','/v1/chat/completions',body=payload_bytes,headers=headers(main))
        save(leaf/'primary-request-timing.json',{'http_start_monotonic_ns':started,'request_sent_monotonic_ns':time.monotonic_ns(),
            'path':'/v1/chat/completions','method':'POST','stream':payload['stream'],
            'body_sha256':__import__('hashlib').sha256(payload_bytes).hexdigest(),'authorization_role':'main_test_tenant'})
        if case['kind'] in ('reset','cancel'):
            wait_until(lambda:st.query_entered.is_set() and st.headers.is_set(),2,check)
            if case['kind']=='reset':
                status,reset=http_json('POST','/debug/cache?action=reset',admin,audit=st.event)
                require(status==200 and reset.get('ok') is True,'actual admin Reset failed')
                st.event('actual_Reset_completed');save(leaf/'reset-receipt.json',reset)
            else:
                client.close();client=None;event=st.event('actual_client_connection_closed')
                save(leaf/'intentional-cancel.json',{'closed_monotonic_ns':event['monotonic_ns'],
                    'response_headers':'NOT_OBSERVED','response_body':'NOT_OBSERVED','complete_delivery':False,'expected_handler_status':499})
            st.release.set()
        if client is not None:
            response=client.getresponse();wire=read_wire(response,started);client.close();client=None
            (leaf/'primary-wire.sse').write_bytes(wire.pop('body'));save(leaf/'primary-wire.json',wire)
            # MISS completion must publish a complete exact entry, demonstrated by a second real wire read.
            if case['expected'][policy]=='MISS':
                replay_client=connection(timeout=2)
                try:
                    replay_start=time.monotonic_ns();replay_client.request('POST','/v1/chat/completions',body=payload_bytes,headers=headers(main))
                    save(leaf/'exact-replay-request-timing.json',{'http_start_monotonic_ns':replay_start,
                        'request_sent_monotonic_ns':time.monotonic_ns(),'same_body_sha256':__import__('hashlib').sha256(payload_bytes).hexdigest(),'stream':True})
                    replay=read_wire(replay_client.getresponse(),replay_start)
                finally:replay_client.close()
                (leaf/'exact-replay-wire.sse').write_bytes(replay.pop('body'));save(leaf/'exact-replay-wire.json',replay)
                h={k.lower():v for k,v in replay['headers'].items()}
                require(replay['status']==200 and replay['complete'] and replay['answer']==wire['answer']
                    and h.get('x-cache-status')=='HIT' and h.get('x-cache-layer') in ('L1','L2'),
                    'complete fallback exact write/replay not proven; do not accept a L3/header-only substitute')
        check();result.update(status='WIRE_COMPLETE_PENDING_CLEANUP',initial_anchors=len(initial_ids),
            expected=case['expected'][policy],actual_primary_wire=wire,actual_exact_replay=replay)
    except BaseException:
        first_error=traceback.format_exc();result['first_error']=first_error
    finally:
        if client is not None:client.close()
        # Dependencies stay alive while gateway joins all semantic work inside its8s stop.
        st.release.set()
        if proc is not None:
            try:closed=stop_gateway(proc,leaf)
            except BaseException:result['cleanup_error']=traceback.format_exc()
        if log is not None:log.close()
        st.stop.set();st.release.set();st.query_finished.set();st.headers.set()
        server.shutdown();serving.join(1);server.server_close()
        end=time.monotonic()+1
        while st.active and time.monotonic()<end:threading.Event().wait(.02)
        result.update(dependency_handlers_remaining=st.active,dependency_server_joined=not serving.is_alive(),
            fixture_protocol_errors=st.errors,gateway_closure=closed,elapsed_seconds=time.monotonic()-began)
        st.stream.close()
    if not first_error and not result.get('cleanup_error'):
        try:
            rows=[]
            for line in (leaf/'gateway.log').read_text(encoding='utf-8-sig').splitlines():
                try:value=json.loads(line)
                except ValueError:continue
                if isinstance(value,dict):rows.append(value)
            primary=[x for x in rows if x.get('request_execution_staged_overlap') is True]
            require(len(primary)==1,'expected one exact full primary access row; duplicates/missing retained')
            row=primary[0];primary_oracle(case,policy,wire,row,st.events)
            if case['kind']=='reset':require(row.get('semantic_timeout') is not True,'Reset case only established timeout fallback, not safe Reset before lookup completion')
            for point in st.armed_upserts:
                require(case['expected'][policy]!='CANCEL','cancelled request published semantic content')
                require(stored_answer(point)==wire['answer'],'late cached result or incomplete content published instead of the actual delivered answer')
            drain=[x for x in rows if x.get('msg')=='semantic_shutdown_drained']
            require(drain and all(x.get('worker_joined') is True and x.get('drain_budget_ms')==8000
                and x.get('elapsed_ms',8001)<=8000 and x.get('active_work_after_join')==0 and x.get('pending_semantic_tasks')==0
                and x.get('forced_cancel') is False and x.get('profile_failures_during_drain',0)==0 for x in drain),'actual semantic join/drain not proven')
            require(not st.errors and st.active==0 and not serving.is_alive() and result['elapsed_seconds']<=20,
                'dependency/thread/leaf resource failure')
            result.update(status='PASS',actual_lookup_and_final_selection=row,
                business_attempts=1+int(replay is not None),business_complete_successes=int(wire is not None)+int(replay is not None),
                intentional_client_cancellations=int(case['kind']=='cancel'),
                setup_HTTP_attempts=[x for x in st.events if x['event']=='setup_HTTP_attempt'],
                semantic_upserts_after_arm=len(st.armed_upserts),drain=drain,
                gateway_anchor_recall='UNKNOWN when no private stage evidence; Mock supplied/sent IDs do not prove gateway received them.',
                first_proven_internal_rejection='UNKNOWN; selected lookup semantic_reason recorded separately, finalMISS is not a stage/global-recall proof.',
                final_delivery='Measured same-request complete wire bytes, content/status/cachelayer/accesslogID. Cancel case records intentional close and499 instead of success.',
                configured_holds_are_performance='NO; controlled dependency causal fixture only')
        except BaseException:result['oracle_error']=traceback.format_exc();result['status']='FAIL'
    else:result['status']='FAIL'
    save(leaf/'RESULT.json',result)
    require(result['status']=='PASS','wire leaf failed: '+str(leaf/'RESULT.json'))
    return {'policy':policy,'case':case['id'],'status':'PASS','result':str(leaf/'RESULT.json'),'result_sha256':sha(leaf/'RESULT.json'),
        'environment_sha256':result['actual_environment_sha256'],'full_config_sha256':result['actual_full_config_sha256'],
        'business_attempts':result['business_attempts'],'business_complete_successes':result['business_complete_successes'],
        'intentional_client_cancellations':result['intentional_client_cancellations']}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['inspect','run'])
    parser.add_argument('--binding',type=Path);parser.add_argument('--binding-sha256');args=parser.parse_args()
    if args.action=='inspect':
        print(json.dumps({'state':'OFFLINE_FIXTURE_NO_EXECUTION','cases':len(read(ROOT/'CASES.json')['cases']),
            'public_prerequisite':'90002 W1R2 PASS+actualreturn bound; NOT a400 functional PASS',
            'fixture':'Real gateway binary+normalHTTP+publicseed+controllednetworkdependencies; no typed lookup result/Gooverlay',
            'entry_admitted':False}));return 0
    require(args.binding and args.binding_sha256,'new existing-W2 runner binding and external SHA required')
    binding,static,output,wall_end,mono_end,identity=admit(args.binding,args.binding_sha256,ENTRY_WALL,ENTRY_MONO)
    output.mkdir(parents=True,exist_ok=False);save(output/'ADMISSION.json',{'binding_sha256':args.binding_sha256,'identity':identity,
        'entry_wall':ENTRY_WALL,'entry_monotonic':ENTRY_MONO,'work_expires_unix':wall_end,'work_expires_monotonic':mono_end,
        'final_outer_return':'PENDING_E2E_ACTUAL_EXIT_FINALIZER_AND_COORDINATOR_CONSUMPTION'})
    request=read(ROOT/'REQUEST.json');cases=read(ROOT/'CASES.json')['cases'];results=[]
    overall={'status':'FAIL','leaves':results,'source_zip_sha256':static['source_zip_sha256'],
        'binaries':{'gateway.exe':static['gateway']['sha256']},'goal_complete':False,'native_performance':'NOT_RUN'}
    def check():
        require(time.time()<wall_end and time.monotonic()<mono_end,'fixture total/outer phase budget exhausted')
        files=[p for p in output.rglob('*') if p.is_file()]
        require(all(p.resolve().is_relative_to(output.resolve()) for p in files),'owned output path escape')
        require(sum(p.stat().st_size for p in files)<=512*1024**2,'fixture disk512MiB cap exceeded')
        require(sum(p.stat().st_size for p in files if p.suffix in ('.log','.jsonl','.sse'))<=32*1024**2,'fixture log32MiB cap exceeded')
    try:
        for policy in ('CONTROL','EXPERIMENT'):
            for case in cases:
                check();require(min(wall_end-time.time(),mono_end-time.monotonic())>=20,'insufficient complete leaf cleanup budget; no next dispatch')
                results.append(run_leaf(policy,case,static['configs'][policy],checked(static['gateway']),output,check))
        require(len(results)==16 and all(x['status']=='PASS' for x in results),'exact16 wire leaves incomplete')
        require(len({x['environment_sha256'] for x in results})==1,'policy/case ambient environment changed')
        require(sum(x['business_attempts'] for x in results)==26 and sum(x['business_complete_successes'] for x in results)==24
            and sum(x['intentional_client_cancellations'] for x in results)==2,'actual full business denominators differ')
        for name,digest in read(ROOT/'FIXTURE-FILES-SHA256.json').items():
            target=(ROOT/name).resolve();require(target.is_relative_to(ROOT.resolve()) and sha(target)==digest,'fixture inputs/code changed during execution')
        overall.update(status='PASS_FUNCTIONAL_ONLY_PENDING_OUTER_RETURN',fixture_request_sha256=sha(ROOT/'REQUEST.json'),
            public_prerequisite='W1R2_90002_PASS_CONSUMED',actual_cleanup='16owned gateway exits+all dependency handler threads complete; exactJob0/actor/finalizer exit proven only by outer runner.',
            factor='/cache/l3/sync_budget_ms1000vs400',performance_benefit='UNKNOWN',adoption='NONE')
    except BaseException:overall['first_error']=traceback.format_exc()
    finally:
        overall['elapsed_seconds']=time.monotonic()-ENTRY_MONO;save(output/'FIXTURE-RESULT.json',overall)
    return 0 if overall['status']=='PASS_FUNCTIONAL_ONLY_PENDING_OUTER_RETURN' else 1

if __name__=='__main__':raise SystemExit(main())
