"""Budget/ownership adapter over frozen M16 helpers; no services at import."""
import base64,contextlib,copy,hashlib,json,os,pathlib,socket,subprocess,sys,threading,time
from urllib.parse import urlparse

MIB=1024*1024
def sha(path):return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
def canonical(value):return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
def point_hash(points):return hashlib.sha256(canonical(sorted(points,key=lambda p:str(p["id"])))).hexdigest()
def save(path,value):
 path=pathlib.Path(path);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(canonical(value))
def require_port(port):
 with socket.socket()as sock:
  if hasattr(socket,"SO_EXCLUSIVEADDRUSE"):sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
  sock.bind(("127.0.0.1",int(port)))

class AcceptanceRuntime:
 def __init__(self,repo,root,plan,*,diagnostic=None,evidence_dir=None):
  self.repo=pathlib.Path(repo).resolve();self.root=pathlib.Path(root).resolve();self.plan=copy.deepcopy(plan);self.external=diagnostic is not None
  sys.path.insert(0,str(self.repo/"tests/l3-acceptance"))
  import l3harness as H,semantic_perf as S,storage_diagnostic as D,run_eval_matrix as E
  self.H,self.S,self.D,self.E=H,S,D,E;self.diag=diagnostic;self.collection=plan["collection"];self.ports=H.PortMap(int(plan["port_base"]));self.driver=threading.current_thread();self.depth=threading.local();self.owned=[];self.exited=set();self.gateways=[];self.gateway_sequence=0;self.recent=None;self.access={};self.http_context={}
  self.out=diagnostic.out if self.external else self.root/plan["output"];D.owned_target(self.root,self.out)
  self.evidence=pathlib.Path(evidence_dir)if evidence_dir else self.out;self.runtime=diagnostic.out/"runtime"if self.external else self.out/"runtime"
  self.ledger={"chat_attempts":0,"fixture_attempts":0,"business_raw":[],"fixture_records":[],"commands":[],"python_http_counts":{},"gateway_model_http_totals":None,"gateway_point_upsert_http_total":None}
  self.original={"group":H.ProcessGroup,"stack":H.L3Stack,"gateway":H.Gateway,"request":H.requests.sessions.Session.request,"wait":H.wait_http,"chat":H.chat,"build":H.build_gateway_config,"fixture":E.fixture_seed}
  self.env_before={};self.installed=False;self.stack=None

 def activate(self):
  protocol=read(self.root/"protocol.json");window=protocol.get("process_window",{})
  if protocol["run_id"]!="li31"or window.get("number")!=self.plan["approved_window"]:raise RuntimeError("no matching main-authorized service window")
  if int(self.plan["prior_combined"])+int(self.plan["combined_cap"])>100:raise RuntimeError("allocated combined request cap exceeds100")
  if not self.external:
   if self.out.exists():raise RuntimeError("new output directory required; earlier results immutable")
   self.out.mkdir(parents=True);self.runtime.mkdir();(self.out/"inventory").mkdir();self.diag=self.D.Diagnostic(self.S,self.root,self.out,self.plan);save(self.runtime/self.D.MARKER,self.diag.owner)
  self.evidence.mkdir(parents=True,exist_ok=True)
  assets=read(self.plan["assets_path"]);gateway=pathlib.Path(self.plan["gateway_path"]).resolve();self.D.owned_target(self.root,gateway)
  if sha(gateway)!=self.plan["gateway_sha256"]:raise RuntimeError("new gateway binary fingerprint differs")
  if assets.get("legacy_gateway_binary")and gateway==pathlib.Path(assets["legacy_gateway_binary"]["path"]).resolve():raise RuntimeError("legacy shared gateway cannot validate v2")
  if not callable(getattr(self.diag,"register_process",None)):raise RuntimeError("creation-bound process registration API not frozen")
  for path,expected in self.plan.get("frozen_module_sha256",{}).items():
   if sha(path)!=expected:raise RuntimeError("execution dependency drift: "+path)
  settings={"L3_ACCEPT_GATEWAY_BIN":str(gateway),"L3_ACCEPT_LLAMA_DEVICE":"cpu","L3_ACCEPT_LLAMA_THREADS":"4","L3_ACCEPT_PORT_BASE":str(self.plan["port_base"])}
  for key,name in(("QDRANT_BIN","qdrant_binary"),("LLAMA_SERVER_BIN","embedding_binary"),("EMBEDDING_MODEL","embedding_model"),("RERANKER_MODEL","reranker_model"),("MOCK_BIN","mock_binary")):
   asset=assets[name]
   if sha(asset["path"])!=asset["sha256"]:raise RuntimeError("read-only asset drift: "+name)
   settings["L3_ACCEPT_"+key]=asset["path"]
  temp=self.root/"c/unit-temp";temp.mkdir(parents=True,exist_ok=True)
  settings.update({k:str(temp)for k in("TMPDIR","TEMP","TMP")})
  for key,value in settings.items():self.env_before[key]=os.environ.get(key);os.environ[key]=value
  self._install()
  files=[self.repo/"tests/l3-acceptance"/n for n in("l3harness.py","client_control.py","run_eval_matrix.py","semantic_perf.py","storage_diagnostic.py","full_payload.py")]+list(pathlib.Path(__file__).parent.glob("*.py"))+[pathlib.Path(__file__).with_name("request-protocol.json"),self.repo/"tests/l3-acceptance/cases/full-payload-heldout-20261031.json"]
  save(self.evidence/"execution-identity.json",{"gateway_path":str(gateway),"gateway_sha256":sha(gateway),"modules":{str(p):sha(p)for p in files},"plan":self.plan,"plan_file_sha256":sha(self.plan["execution_plan_path"])if self.plan.get("execution_plan_path")else None,"tmp_env":{k:os.environ[k]for k in("TMPDIR","TEMP","TMP")}})
  if not self.external:self.diag.sample("empty",full=True);self.diag.start_monitor()
  return self

 def action(self,name,callback,delta=None,*,full=False):
  def guarded():
   self.depth.value=getattr(self.depth,"value",0)+1
   try:return callback()
   finally:self.depth.value-=1
  return self.diag.action(name,int(delta if delta is not None else self.plan.get("native_action_bytes",96*MIB)),guarded,full=full)

 def _install(self):
  rt=self;H=self.H
  class Group(rt.original["group"]):
   def spawn(self,label,argv,env=None,cwd=None):
    rt.diag.check();env=dict(os.environ if env is None else env)
    if "gateway"in label:
     cmd=[argv[0],"-config",argv[argv.index("-config")+1],"-check-config"];p=subprocess.run(cmd,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=30,env=env)
     rt.ledger.setdefault("config_checks",[]).append({"argv":cmd,"exit_code":p.returncode,"output":p.stdout+p.stderr})
     if p.returncode:raise RuntimeError("derived gateway configuration rejected")
    if label.startswith("qdrant"):
     env={k:v for k,v in env.items()if not k.upper().startswith("QDRANT")and k.upper()!="RUN_MODE"};env["RUN_MODE"]="development";cwd=rt.runtime
    proc=super().spawn(label,argv,env=env,cwd=cwd);rt.recent=proc;rt.owned.append((label,proc));rt.diag.register_process(label,proc)
    observation=rt.D.resource_observation([(label,proc.pid,True)])["processes"][0]
    row={"label":label,"pid":proc.pid,"creation_filetime":observation.get("creation_filetime"),"argv":list(argv),"binary_sha256":sha(argv[0]),"started_unix_ns":time.time_ns()};rt.ledger["commands"].append(row);rt.diag.event("PROCESS_STARTED",**row)
    callback=getattr(rt,"gateway_spawn_callback",None)
    if callback and"gateway"in label:callback(proc,argv)
    return proc
   def stop(self):
    errors=[]
    for label,proc in reversed(self._procs):
     try:rt.stop_process(label,proc)
     except BaseException as exc:errors.append({"label":label,"error":repr(exc)})
    if errors:raise RuntimeError("owned process stop errors: "+repr(errors))
    return [label for label,_ in self._procs]
  class Stack(rt.original["stack"]):
   def _start_qdrant(self):
    if rt.external:
     rt.H.wait_http(self.qdrant_url+"/readyz",timeout=30);return
    cfg=copy.deepcopy(rt.plan["configuration"]);cfg.setdefault("service",{}).update(host="127.0.0.1",http_port=self.ports.qdrant_http,grpc_port=self.ports.qdrant_grpc)
    for key,name in zip(("storage_path","temp_path","snapshots_path"),rt.D.DATA_DIRS):cfg.setdefault("storage",{})[key]=str(rt.runtime/name)
    import yaml
    path=rt.runtime/"qdrant.yaml";path.write_text(yaml.safe_dump(cfg),encoding="utf-8")
    rt.action("qdrant_start",lambda:(self.group.spawn("qdrant",[str(H.qdrant_binary()),"--config-path",str(path)],cwd=rt.runtime),H.wait_http(self.qdrant_url+"/readyz",timeout=30)),full=True)
    self.started.append("qdrant")
   def _start_llama(self,label,port,model,extra):return rt.action("model_start_"+label,lambda:super(Stack,self)._start_llama(label,port,model,extra),MIB)
   def _start_mock(self):return rt.action("mock_start",lambda:super(Stack,self)._start_mock(),MIB)
   def _selfcheck(self):
    value=rt.action("component_selfcheck",lambda:super(Stack,self)._selfcheck(),MIB);save(rt.evidence/"semantic-selfcheck.json",value);return value
  class Gateway(rt.original["gateway"]):
   def __init__(self,*args,**kwargs):
    super().__init__(*args,**kwargs);rt.gateway_sequence+=1;self.label="gateway-"+self.config_path.stem+"-"+str(rt.gateway_sequence);self.log_path=self.group.log_path(self.label);rt.gateways.append(self)
   def start(self,extra_env=None):
    env={"MAAS_GATEWAY_ENABLE_TEST_CACHE_FIXTURE":"1",**(extra_env or{})};return rt.action("gateway_start_"+self.label,lambda:super(Gateway,self).start(env),64*MIB)
   def stop(self):
    for label,proc in self.group._procs:
     if label==self.label:rt.stop_process(label,proc)
  def request(session,method,url,*args,**kwargs):return rt._request(session,method,url,*args,**kwargs)
  H.ProcessGroup=Group;H.L3Stack=Stack;H.Gateway=Gateway;H.wait_http=self.wait_http;H.requests.sessions.Session.request=request;self.installed=True

 def _request(self,session,method,url,*args,**kwargs):
  self.diag.check();method=method.upper();parsed=urlparse(url);kind="chat"if parsed.path=="/v1/chat/completions"and method=="POST"else"fixture"if parsed.path=="/__test/cache/seed"and method=="POST"else None
  mutation=method in("PUT","PATCH","DELETE")or method=="POST"and(kind is not None or parsed.path.endswith("/points/delete"))
  if mutation and threading.current_thread()is self.driver and not getattr(self.depth,"value",0):raise RuntimeError("Python mutation outside budgeted action: "+method+" "+parsed.path)
  if kind:
   attempts=self.ledger["chat_attempts"]+self.ledger["fixture_attempts"]
   if attempts>=self.plan["combined_cap"]:raise RuntimeError("combined chat/fixture allocation exhausted before dispatch")
   self.ledger[kind+"_attempts"]+=1
   if kind=="chat"and self.http_context.get("prepend_system_message"):
    kwargs["json"]=copy.deepcopy(kwargs["json"]);kwargs["json"]["messages"].insert(0,{"role":"system","content":self.http_context["prepend_system_message"]})
  key=method+" "+str(parsed.port)+" "+parsed.path;self.ledger["python_http_counts"][key]=self.ledger["python_http_counts"].get(key,0)+1;start=time.time_ns()
  try:response=self.original["request"](session,method,url,*args,**kwargs)
  except BaseException as exc:
   if kind:self.ledger.setdefault("ambiguous_http_attempts",[]).append({"kind":kind,"started_unix_ns":start,"error":repr(exc)})
   raise
  if kind:
   raw={"kind":kind,"started_unix_ns":start,"finished_unix_ns":time.time_ns(),"url":url,"request_json":copy.deepcopy(kwargs.get("json")),"status":response.status_code,"request_id":response.headers.get("X-Request-Id"),"headers":{k:v for k,v in response.headers.items()if k.lower()not in("authorization","set-cookie")},"response_bytes_sha256":hashlib.sha256(response.content).hexdigest(),"response_bytes_b64":base64.b64encode(response.content).decode()}
   try:raw["body"]=response.json()
   except ValueError:raw["body"]=None
   self.ledger["business_raw"if kind=="chat"else"fixture_records"].append(raw)
  return response

 def wait_http(self,url,*,timeout=180.0,ok=(200,)):
  deadline=time.monotonic()+timeout;last=None
  while time.monotonic()<deadline:
   self.diag.check()
   if self.recent is not None and self.recent.poll()is not None:raise RuntimeError("owned child exited during readiness: "+str(self.recent.returncode))
   try:
    response=self.H.requests.get(url,timeout=5);last=response.status_code
    if response.status_code in ok:return
   except self.H.requests.RequestException as exc:last=repr(exc)
   self.diag.finished.wait(.2)
  raise RuntimeError("owned readiness timed out: "+str(last))

 def start_stack(self):
  for port in(self.ports.embedding,self.ports.reranker,self.ports.mock,self.ports.gateway):require_port(port)
  if not self.external:
   for port in(self.ports.qdrant_http,self.ports.qdrant_grpc):require_port(port)
  self.stack=self.H.L3Stack(self.runtime,self.ports);self.stack.start();self.url=self.stack.qdrant_url;self.diag.url=self.url;self.diag.collection=self.collection
  return self.stack

 def build_config(self,tag,context=None,*,port=None,qdrant_address=None):
  import yaml
  context=context or{};ports=copy.copy(self.ports);ports.gateway=int(port or self.ports.gateway);path=self.evidence/"configs"/(tag+".yaml")
  self.original["build"](path,ports=ports,collection=self.collection,threshold=.55,margin=.05,knowledge_revision="l3-eval-20261030-v1",stage1_index_refresh_ms=self.E.INDEX_REFRESH_MS)
  cfg=yaml.safe_load(path.read_text(encoding="utf-8"));fence_key=self.H.API_KEY+"-other";cfg["auth"]["api_keys"].append(fence_key);cfg["auth"]["key_tenants"][fence_key]="test-heldout-b"
  alias=copy.deepcopy(cfg["models"][0]);alias["name"]="test-model-b"
  for endpoint in alias["endpoints"]:endpoint["id"]="heldout-model-b-"+endpoint["id"]
  cfg["models"].append(alias)
  for key,value in context.get("model_config_overrides",{}).items():cfg["models"][0][key]=value
  for key,value in context.get("gateway_config_overrides",{}).items():
   obj=cfg;parts=key.split(".")
   for part in parts[:-1]:obj=obj[part]
   obj[parts[-1]]=value
  if qdrant_address:cfg["cache"]["l3"]["vector_store"]["address"]=qdrant_address
  path.write_text(yaml.safe_dump(cfg,allow_unicode=True),encoding="utf-8");return path,ports

 def start_gateway(self,tag,context=None,*,port=None,qdrant_address=None):
  path,ports=self.build_config(tag,context,port=port,qdrant_address=qdrant_address);require_port(ports.gateway);gateway=self.H.Gateway(path,self.runtime,ports,self.H.ProcessGroup(self.runtime/"logs"));gateway.start();return gateway

 def ensure_collection(self):
  def create():
   r=self.H.requests.put(self.url+"/collections/"+self.collection,json=self.plan["collection_request"],timeout=30);r.raise_for_status();return self.collection_info("created")
  return self.action("collection_create",create,full=True)

 def collection_info(self,tag):
  r=self.H.requests.get(self.url+"/collections/"+self.collection,timeout=30);r.raise_for_status();value=r.json();save(self.evidence/(tag+"-collection.json"),value);return value

 def points(self):return self.S.points(self.url,self.collection,vector=True)
 def snapshot(self,tag,points=None,**metadata):
  started=time.time_ns();points=self.points()if points is None else points;path=self.evidence/(tag+".json");save(path,{"points":points,"full_native_sha256":point_hash(points),"read_started_unix_ns":started,"captured_unix_ns":time.time_ns(),**metadata});return points,path
 def wait_points(self,tag,predicate,timeout=30):
  deadline=time.monotonic()+timeout;points=[]
  while time.monotonic()<deadline:
   self.diag.check();points=self.points()
   if predicate(points):break
   self.diag.finished.wait(.1)
  self.snapshot(tag,points=points)
  if not predicate(points):raise RuntimeError("native state did not reach frozen expectation: "+tag)
  return points

 def fixture(self,gateway,text,answer,tag):
  status,detail=self.action("fixture_"+tag,lambda:self.original["fixture"](gateway.url,text,answer))
  if status!=201:raise RuntimeError("native fixture rejected: "+str(status)+" "+detail)
  return self.ledger["fixture_records"][-1]

 def chat(self,gateway,text,tag,context=None,**overrides):
  context=context or{};kwargs=dict(context.get("request_overrides",{}));kwargs.update(overrides)
  if context.get("tenant_id"):kwargs["key"]=self.H.API_KEY+"-other"
  self.http_context=context
  try:result=self.action("chat_"+tag,lambda:self.original["chat"](gateway.url,text,**kwargs))
  finally:self.http_context={}
  row=self.H.wait_for_access_row(gateway.log_path,result["request_id"]);self.access[result["request_id"]]=row;save(self.evidence/(tag+"-access.json"),row);return result,row,self.ledger["business_raw"][-1]

 def put_points(self,points,tag):
  def mutate():
   r=self.H.requests.put(self.url+"/collections/"+self.collection+"/points?wait=true",json={"points":points},timeout=30);r.raise_for_status();return r.json()
  return self.action("point_import_or_restore_"+tag,mutate)
 def delete_points(self,ids,tag):
  if not ids:return None
  def mutate():
   r=self.H.requests.post(self.url+"/collections/"+self.collection+"/points/delete?wait=true",json={"points":ids},timeout=30);r.raise_for_status();return r.json()
  return self.action("point_cleanup_"+tag,mutate)

 def stop_process(self,label,proc):
  if id(proc)in self.exited:return None
  result=self.diag.stop(proc,label)
  if proc.poll()is None:raise RuntimeError("owned stop did not confirm exit: "+label)
  self.exited.add(id(proc));return result
 def restart_gateways(self,gateways):
  result=[]
  for gateway in gateways:gateway.stop()
  for gateway in gateways:
   require_port(gateway.ports.gateway);new=self.H.Gateway(gateway.config_path,self.runtime,gateway.ports,self.H.ProcessGroup(self.runtime/"logs"));new.start();result.append(new)
  return result
 def restart_qdrant_and_gateways(self,gateways):
  for gateway in gateways:gateway.stop()
  candidates=[(label,proc)for label,proc in self.owned if label.startswith("qdrant")and proc.poll()is None]
  if len(candidates)!=1:raise RuntimeError("exactly one owned live Qdrant required for restart")
  self.stop_process(*candidates[0]);self.stack._start_qdrant();return self.restart_gateways(gateways)

 def close(self,outcome=None):
  errors=[]
  try:
   ordered=[(label,proc)for label,proc in reversed(self.owned)if "gateway"in label]+[(label,proc)for label,proc in reversed(self.owned)if "gateway"not in label]
   for label,proc in ordered:
    try:self.stop_process(label,proc)
    except BaseException as exc:
     errors.append({"label":label,"error":repr(exc)});self.diag.fail("owned_process_stop_failed",errors[-1])
   if not self.external:
    self.diag.finished.set()
    if self.diag.monitor:self.diag.monitor.join(timeout=10)
    try:
     if self.diag.monitor and self.diag.monitor.is_alive():raise RuntimeError("budget monitor did not finish")
     self.diag.assert_cleanup_safe();self.diag.event("CLEANUP_REQUESTED");cleanup=self.D.cleanup_owned(self.root,self.runtime,self.diag.owner,self.diag.procs);self.diag.event("CLEANUP_COMPLETED",**cleanup);self.diag.sample("after_cleanup",full=True)
    except BaseException as exc:errors.append({"phase":"cleanup","error":repr(exc)});self.diag.fail("owned_cleanup_failed",errors[-1])
   save(self.evidence/"adapter-result.json",{"passed":bool(outcome)and self.diag.first_failure is None and not errors,"outcome":outcome,"first_failure":self.diag.first_failure,"shutdown_errors":errors,"ledger":self.ledger,"processes":self.diag.result["processes"],"max_observed_logical_bytes":self.diag.maximum,"max_observed_allocated_bytes":self.diag.maximum_allocated,"strict_peak_guarantee":False})
  finally:
   if self.installed:
    H=self.H;H.ProcessGroup=self.original["group"];H.L3Stack=self.original["stack"];H.Gateway=self.original["gateway"];H.wait_http=self.original["wait"];H.requests.sessions.Session.request=self.original["request"];self.installed=False
   for key,value in self.env_before.items():
    if value is None:os.environ.pop(key,None)
    else:os.environ[key]=value
  if errors:raise RuntimeError("owned shutdown incomplete: "+repr(errors))
