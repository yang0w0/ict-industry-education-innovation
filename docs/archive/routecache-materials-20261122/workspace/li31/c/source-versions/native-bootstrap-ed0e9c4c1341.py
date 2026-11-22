"""D.run hook: real new-Gateway maintenance of an empty owned collection."""
import importlib.util,pathlib

FIELDS=("entry_kind","tenant_scope","model_scope","revision_scope","knowledge_scope","constraint_scope","extra_scope","prompt_scope")

def bootstrap(diag,stage):
 if stage not in("initial","recreated"):raise RuntimeError("unknown native bootstrap stage")
 cfg=diag.plan["native_index_bootstrap"];runtime_path=pathlib.Path(__file__).with_name("acceptance_runtime.py")
 import hashlib
 if hashlib.sha256(runtime_path.read_bytes()).hexdigest()!=cfg["runtime_sha256"]:raise RuntimeError("bootstrap runtime dependency identity differs")
 spec=importlib.util.spec_from_file_location("li31_acceptance_runtime",runtime_path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 plan=dict(diag.plan);plan.update(collection=diag.collection,port_base=int(diag.plan["http_port"]),combined_cap=0,prior_combined=int(cfg["prior_combined"]),assets_path=cfg["assets_path"],gateway_path=cfg["gateway_path"],gateway_sha256=cfg["gateway_sha256"])
 evidence=diag.out/("native-bootstrap-"+stage);rt=module.AcceptanceRuntime(cfg["repo_root"],diag.root,plan,diagnostic=diag,evidence_dir=evidence);proxy=None;report=None;closed=None
 try:
  rt.activate()
  if diag.url.rstrip("/")!="http://127.0.0.1:"+str(plan["port_base"]):raise RuntimeError("bootstrap actual Qdrant endpoint differs from registered port")
  module.require_port(cfg["proxy_port"])
  proxy=rt.D.NativeIndexProxy(diag,diag.url,diag.collection,listen_port=int(cfg["proxy_port"]),tag="native-index-"+stage,timeout=10,max_body_bytes=8388608)
  proxy_url=rt.action("native_proxy_start_"+stage,proxy.start,module.MIB)
  rt.start_stack()
  def bind(proc,argv):proxy.bind_gateway(proc,binary_path=argv[0],config_path=argv[argv.index("-config")+1])
  rt.gateway_spawn_callback=bind
  gateway=rt.start_gateway("native-index-"+stage,qdrant_address=proxy_url)
  report=rt.action("native_index_receipts_"+stage,lambda:proxy.wait_for_indexes(FIELDS,timeout=int(cfg.get("deadline_seconds",60))))
  module.save(evidence/"native-eight-index-result.json",report)
  info=rt.collection_info("native-eight-empty")
  if info["result"]["points_count"]!=0:raise RuntimeError("native maintenance unexpectedly wrote points")
  if rt.ledger["chat_attempts"]or rt.ledger["fixture_attempts"]:raise RuntimeError("zero-business bootstrap issued chat or fixture")
 except BaseException as exc:
  diag.fail("native_index_bootstrap_failed",repr(exc));raise
 finally:
  try:rt.close(outcome=report)
  finally:
   if proxy is not None:closed=proxy.close()
 if not closed:raise RuntimeError("native index proxy closure evidence missing")
 return {**closed,"business_chat_requests":0,"native_fixture_requests":0,"adapter_evidence_path":str(evidence.relative_to(diag.out)),"stage":stage,"real_gateway_only":True}
