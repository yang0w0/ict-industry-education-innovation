"""Resource-window adapter: existing Diagnostic guards around one owned Go command."""



import argparse,hashlib,json,os,pathlib,shutil,subprocess,sys,time,traceback



ap=argparse.ArgumentParser();ap.add_argument('--repo',required=True);ap.add_argument('--group',required=True);ap.add_argument('--estimate-mib',type=int,required=True);ap.add_argument('--expect-exit',type=int,default=0);ap.add_argument('--expected-text');ap.add_argument('--wall-seconds',type=int,default=600);ap.add_argument('command',nargs=argparse.REMAINDER);a=ap.parse_args()
assert 30<=a.wall_seconds<=1200



repo=pathlib.Path(a.repo).resolve();root=pathlib.Path(__file__).resolve().parents[1];out=root/'validation'/a.group



if out.exists():raise RuntimeError('exclusive command group already exists')



out.mkdir();(out/'runtime').mkdir();(out/'inventory').mkdir();sys.path.insert(0,str(repo/'tests/l3-acceptance'))



def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()



def save(p,d):pathlib.Path(p).write_text(json.dumps(d,ensure_ascii=True,separators=(',',':')),encoding='utf-8')



modules=[repo/'tests/l3-acceptance'/n for n in ['storage_diagnostic.py','semantic_perf.py','client_control.py','l3harness.py','full_payload.py']];module_before={p.relative_to(repo).as_posix():sha(p) for p in modules}



import semantic_perf as S



import storage_diagnostic as D



assert module_before=={p.relative_to(repo).as_posix():sha(p) for p in modules},'budget source changed while importing'



plan={'run_id':'pd31','group':a.group,'compact_inventory':True,'inventory_deltas':True,'early_stop_bytes':805306368,'sample_interval_seconds':.25,'finish_reserve_bytes':67108864,'registered_build_dirs':['temp/go-work','temp/go-cache','temp/go-env'],'estimate_source':'Initial cold Go compile: estimated up to350MiB cache plus128MiB work/test objects, rounded512MiB first window. Later windows use measured cache/stage sizes, original artifacts retained; not a strict transient bound.'}



diag=D.Diagnostic(S,root,out,plan);save(out/'runtime'/D.MARKER,diag.owner)



for rel in plan['registered_build_dirs']:D.owned_target(root,root/rel).mkdir(parents=True,exist_ok=True)



owner=root/'temp/.go-build-owner.json';expected_owner={'run_id':'pd31','owner':'main','registered_build_dirs':plan['registered_build_dirs']}



if owner.exists():assert json.loads(owner.read_text(encoding='utf-8'))==expected_owner



else:save(owner,expected_owner)



command=a.command[1:]if a.command and a.command[0]=='--'else a.command



if not command:raise RuntimeError('Go argv required')



command[0]=shutil.which(command[0])or command[0];go_binary=pathlib.Path(command[0]);assert go_binary.is_file()



env=os.environ.copy();env.update(GOCACHE=str(root/'temp/go-cache'),GOTMPDIR=str(root/'temp/go-work'),TMPDIR=str(root/'temp/go-env'),TEMP=str(root/'temp/go-env'),TMP=str(root/'temp/go-env'),GOFLAGS='-p=2',GOTOOLCHAIN='local',GOPROXY='off',GOSUMDB='off',GOTELEMETRY='off',MAAS_GATEWAY_ARTIFACTS_ROOT=str(root/'temp/go-env/test-artifacts'),MAAS_GATEWAY_PROJECT_ROOT=str(repo))



def go_sources():



 raw=subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard','-z','--','*.go','go.mod','go.sum'],cwd=repo)



 return {p.decode('utf-8'):sha(repo/p.decode('utf-8'))for p in raw.split(b'\0')if p}



sources_before=go_sources();proc=None;error=None;exit_code=None;started=time.time_ns();work_deadline=time.monotonic()+a.wall_seconds-20;diag.begin_build_observation(a.group)
plan['wall_limit_seconds']=a.wall_seconds;plan['close_reserve_seconds']=20



save(out/'execution-identity.json',{'adapter_sha256':sha(__file__),'modules':module_before,'go_binary':str(go_binary),'go_binary_sha256':sha(go_binary),'command':command,'go_sources_before':sources_before,'env':{k:env[k]for k in ['GOCACHE','GOTMPDIR','TMPDIR','TEMP','TMP','GOFLAGS','GOTOOLCHAIN','GOPROXY','GOSUMDB','GOTELEMETRY','MAAS_GATEWAY_ARTIFACTS_ROOT']},'expected_exit_code':a.expect_exit,'expected_text':a.expected_text});save(out/'frozen-plan.json',plan)



# Pure API boundary checks exercise only missing-path classification, no files/processes.



base={'path':str(root/'temp/go-work/go-build1234/b001/importcfg'),'kind':'disappeared','errno':2,'winerror':2,'operation':'file_lstat'}



assert diag.owned_build_disappearance(base)



for patch in [{'path':str(root/'main/not-owned')},{'kind':'other','errno':13,'winerror':5},{'operation':'directory_permission'},{'path':str(root.parent/'outside')},{'path':str(root/'temp/go-work/../escaped')}]:assert not diag.owned_build_disappearance({**base,**patch})



save(out/'build-observation-boundary.json',{'registered_positive':True,'five_unknown_permission_traversal_negatives':True,'source_sha256':module_before['tests/l3-acceptance/storage_diagnostic.py']})



def invoke():



 global proc,exit_code



 with(out/'command.log').open('wb')as log:



  proc=subprocess.Popen(command,cwd=repo,env=env,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NEW_PROCESS_GROUP);diag.register_process('go',proc);observed=D.resource_observation([('go',proc.pid,proc.poll()is None)])



  diag.event('OWNED_COMMAND_STARTED',pid=proc.pid,command=command,process_identity=observed)



  while proc.poll()is None:



   if time.monotonic()>=work_deadline:diag.fail('owned_command_deadline',{'wall_limit_seconds':a.wall_seconds,'close_reserve_seconds':20})
   if diag.first_failure is not None:diag.stop(proc,'go');break



   time.sleep(.1)



  exit_code=proc.wait()



 return exit_code



try:



 diag.sample('before_command',full=True);diag.start_monitor();diag.action('owned_go_command',a.estimate_mib*1048576,invoke,full=False);diag.check()



except BaseException as exc:error=repr(exc);diag.fail('owned_go_window_failed',error);save(out/'exception.json',{'error':error,'traceback':traceback.format_exc()})



finally:



 if proc is not None and not any(x['pid']==proc.pid for x in diag.result['processes']):diag.stop(proc,'go')



 diag.finished.set()



 if diag.monitor:diag.monitor.join(timeout=5)



 if diag.monitor and diag.monitor.is_alive():diag.fail('monitor_exit_unconfirmed')



 try:diag.sample('after_command_stable',full=False);diag.end_build_observation()



 except BaseException as exc:diag.fail('final_measurement_failed',repr(exc))



sources_after=go_sources();raw=(out/'command.log').read_bytes()if(out/'command.log').exists()else b''



try:output=raw.decode('utf-8');encoding='utf-8'



except UnicodeDecodeError:output=raw.decode('gb18030',errors='replace');encoding='gb18030-fallback'



passed=exit_code==a.expect_exit and diag.first_failure is None and sources_before==sources_after and(a.expected_text is None or a.expected_text in output)



result={'passed':passed,'actual_exit_code':exit_code,'expected_exit_code':a.expect_exit,'test_command_succeeded':exit_code==0,'expected_failure_text_observed':a.expected_text is None or a.expected_text in output,'first_failure':diag.first_failure,'started_unix_ns':started,'finished_unix_ns':time.time_ns(),'source_unchanged':sources_before==sources_after,'go_sources_after':sources_after,'budget_modules_before':module_before,'budget_modules_after_observed':{p.relative_to(repo).as_posix():sha(p)for p in modules},'max_observed_logical_bytes':diag.maximum,'max_observed_allocated_bytes':diag.maximum_allocated,'sampling_interval_seconds':diag.interval,'max_sample_gap_seconds':max(((y-x)/1e9 for x,y in zip(diag.sample_times,diag.sample_times[1:])),default=None),'processes':diag.result['processes'],'inventories':diag.result['inventories'],'command_log_sha256':sha(out/'command.log')if(out/'command.log').exists()else None,'command_log_encoding':encoding,'performance_admission':False,'native_gateway_business_and_fixture_requests':0,'strict_peak_guarantee':False};save(out/'result.json',result);print(json.dumps({k:result[k]for k in ['passed','actual_exit_code','expected_exit_code','first_failure','source_unchanged','max_observed_logical_bytes','max_observed_allocated_bytes']},ensure_ascii=True));sys.exit(0 if passed else 1)
