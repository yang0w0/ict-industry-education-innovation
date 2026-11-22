"""Native identity, legacy and unchanged-heldout M16 adapters for li31."""
import argparse,copy,json,pathlib,time,traceback
from acceptance_runtime import AcceptanceRuntime,canonical,point_hash,read,save,sha
import verify_identity as V

DATASET_SHA="ff7eaa1d80ab217b9503d0c861793508887dcf362d5eb14eeb8095d8ec3b3bd7"
SCOPE_FIELD={"tenant":"tenant_scope","model":"model_scope","model_revision":"revision_scope","knowledge_revision":"knowledge_scope","generation_parameters":"constraint_scope","extra_namespace":"extra_scope","system_prompt":"prompt_scope"}

def only(points,question,extra=None):
 selected=[p for p in points if p["payload"]["question"]==question and(extra is None or p["payload"]["extra_scope"]==extra)]
 if len(selected)!=1:raise ValueError("one actual native source required")
 return selected[0]
def assert_miss(result):
 if result["status"]!=200 or result["cache_status"]!="MISS":raise ValueError("required source-isolated MISS not observed")
def capacity_provenance(captures):
 return {"captures":copy.deepcopy(captures),"source_kind":"four actual Mock MISS responses through new Gateway; not program factual answers","native_identity_policy":"observed opaque v2 IDs; no ID recomputation"}
def baseline_changes(baseline,current):
 original={str(p["id"]):p for p in baseline};actual={str(p["id"]):p for p in current}
 if len(original)!=len(baseline)or len(actual)!=len(current):raise ValueError("duplicate native IDs in baseline comparison")
 return [p["id"]for p in current if str(p["id"])not in original],[p for key,p in original.items()if actual.get(key)!=p]
def true_read(rt,gateway,text,source,tag):
 result,row,raw=rt.chat(gateway,text,tag);V.assert_l3(result,row,raw,source)
 if rt.H.mock_served_request(rt.stack.group.log_path("mock"),result["request_id"]):raise ValueError("Mock origin served a required native L3 read")
 return result
def snapshot_recovery(rt,gateways,before,tag):
 gateways=rt.restart_qdrant_and_gateways(gateways);after,_=rt.snapshot(tag);V.assert_recovery(before,after);return gateways,after

def run_identity(rt,cases):
 request_protocol=read(pathlib.Path(__file__).with_name("request-protocol.json"));f06=next(x for x in cases["fence_cases"]if x["id"]=="F06");question=f06["question"]
 a=rt.start_gateway("identity-A")
 for seed in cases["seeds"]:rt.fixture(a,seed["question"],cases["seed_answers"][seed["id"]],seed["id"])
 before=rt.wait_points("identity-before-F06",lambda ps:len(ps)==4 and all(p["payload"].get("profile_identity_version")=="v2"for p in ps));source_a=only(before,question)
 b=rt.start_gateway("identity-B",f06["context"],port=rt.ports.gateway+1)
 result,row,raw=rt.chat(b,question,"identity-F06",f06["context"]);assert_miss(result)
 after=rt.wait_points("identity-after-F06-before-clean",lambda ps:any(p["payload"].get("question")==question and p["payload"].get("extra_scope")!=source_a["payload"]["extra_scope"]for p in ps));source_a,source_b=V.assert_coexistence(before,after,question)
 if V.body(source_b)!=raw["body"]:raise ValueError("F06 native value differs from actual origin response")
 original_ids={"A":source_a["id"],"B":source_b["id"]};a,b=rt.restart_gateways([a,b]);variant=next(x["question"]for x in cases["positives"]if x["id"]=="P01")
 true_read(rt,a,variant,source_a,"identity-first-A-L3");true_read(rt,b,variant,source_b,"identity-first-B-L3")
 current=rt.points()
 for name,gateway,source in(("A",a,source_a),("B",b,source_b)):
  fixture=rt.fixture(gateway,question,request_protocol["identity"]["answers"][name+"_update"],"update-"+name);expected=fixture["request_json"]["response"]
  updated=rt.wait_points("identity-update-"+name,lambda ps:any(str(p["id"])==str(source["id"])and V.body(p)==expected for p in ps));actual=V.assert_update(current,updated,source["id"],expected);current=updated
  if name=="A":source_a=actual
  else:source_b=actual
 for name,gateway,source in(("A",a,source_a),("B",b,source_b)):
  response,access,wire=rt.chat(gateway,question,"identity-exact-"+name)
  if response["status"]!=200 or response["cache_status"]!="HIT"or response["cache_layer"]not in("L1","L2")or wire["body"]!=V.body(source):raise ValueError("exact repeat did not return its correct updated source")
 (a,b),recovered=snapshot_recovery(rt,[a,b],current,"identity-after-Qdrant-gateway-recovery")
 source_a=next(p for p in recovered if str(p["id"])==str(original_ids["A"]));source_b=next(p for p in recovered if str(p["id"])==str(original_ids["B"]))
 true_read(rt,a,variant,source_a,"identity-recovered-A-L3");true_read(rt,b,variant,source_b,"identity-recovered-B-L3");rt.collection_info("identity-final")
 result={"passed":True,"native_observed_ids":original_ids,"native_point_count":len(recovered),"distinct_extra_scopes":source_a["payload"]["extra_scope"]!=source_b["payload"]["extra_scope"],"stable_ids_across_native_updates_and_recovery":True,"true_L3_reads":4,"exact_repeats":2,"expected_combined":13,"no_expected_id_recomputation":True,"exact_layer_boundary":"Separate owned memory-backed Gateway instances; no shared Redis or hot-reload inference."};save(rt.evidence/"identity-result.json",result);return result

class MatrixAdapter:
 def __init__(self,rt,cases,*,legacy=False):
  self.rt=rt;self.cases=cases;self.legacy=legacy;self.ordered=([next(p for p in cases["positives"]if p["id"]=="P01")]+cases["fence_cases"])if legacy else cases["positives"]+cases["negatives"]+cases["fence_cases"];self.index=0;self.seed_reads=0;self.baseline=None;self.case_evidence=[];self.base_gateway=None
  self.original={"chat":rt.H.chat,"build":rt.H.build_gateway_config,"fixture":rt.E.fixture_seed,"clean":rt.E.clean_strays,"prefix":rt.E.collection_prefix,"access":rt.H.wait_for_access_row}
 def install(self):
  rt=self.rt;rt.H.chat=self.chat;rt.H.build_gateway_config=self.build;rt.E.fixture_seed=self.fixture;rt.E.clean_strays=self.clean;rt.E.collection_prefix=lambda _:rt.plan["collection_prefix"]
  rt.H.wait_for_access_row=lambda path,rid,*a,**kw:rt.access[rid]if rid in rt.access else self.original["access"](path,rid,*a,**kw)
 def restore(self):
  rt=self.rt;rt.H.chat=self.original["chat"];rt.H.build_gateway_config=self.original["build"];rt.E.fixture_seed=self.original["fixture"];rt.E.clean_strays=self.original["clean"];rt.E.collection_prefix=self.original["prefix"];rt.H.wait_for_access_row=self.original["access"]
 def build(self,out_path,**kwargs):return self.rt.build_config(pathlib.Path(out_path).stem)[0]
 def fixture(self,url,text,answer):
  gateway=next(g for g in reversed(self.rt.gateways)if g.url==url);record=self.rt.fixture(gateway,text,answer,"matrix-seed-"+str(len(self.rt.ledger["fixture_records"])+1));return record["status"],json.dumps(record["body"])
 def clean(self,address,collection,questions):
  rt=self.rt;points=rt.points()
  if self.baseline is None:
   if len(points)!=4 or{p["payload"]["question"]for p in points}!=questions:raise ValueError("initial native seed set incomplete")
   for p in points:V.point(p,expected_version="legacy"if self.legacy else"v2")
   self.baseline=copy.deepcopy(points);rt.snapshot("matrix-native-baseline",points=points)
  ids={str(p["id"])for p in self.baseline};extra=[p["id"]for p in points if str(p["id"])not in ids];rt.delete_points(extra,"matrix-"+str(self.index))
  indexed={str(p["id"]):p for p in points};changed=[p for p in self.baseline if indexed.get(str(p["id"]))!=p]
  if changed:
   rt.snapshot("unexpected-base-change-"+str(self.index),points=points);rt.ledger.setdefault("unexpected_baseline_changes",[]).append({"case_index":self.index,"ids":[p["id"]for p in changed]});rt.put_points(changed,"matrix-original-source-"+str(self.index))
  return [str(x)for x in extra]
 def chat(self,url,text,**kwargs):
  rt=self.rt;gateway=next(g for g in reversed(rt.gateways)if g.url==url and any(p.poll()is None and label==g.label for label,p in g.group._procs))
  if self.legacy and self.seed_reads<4:
   seed=self.cases["seeds"][self.seed_reads];self.seed_reads+=1
   if text!=seed["question"]:raise ValueError("legacy native source read order changed")
   source=only(rt.plan["_legacy_native_points"],text);result,row,raw=rt.chat(gateway,text,"legacy-source-"+seed["id"]);V.assert_l3(result,row,raw,source);return result
  case=self.ordered[self.index];self.index+=1
  if text!=case["question"]:raise ValueError("frozen probe traversal changed")
  before=rt.points();baseline_hash=point_hash(self.baseline);actual_hash=point_hash(before);e={"case_id":case["id"],"before_full_native_sha256":actual_hash,"baseline_full_native_sha256":baseline_hash,"candidate_stable":actual_hash==baseline_hash}
  save(rt.evidence/(case["id"]+"-before.json"),{"baseline_path":"matrix-native-baseline.json","baseline_file_sha256":sha(rt.evidence/"matrix-native-baseline.json"),"observed_full_native_sha256":actual_hash,"native_ids":[p["id"]for p in before],"captured_unix_ns":time.time_ns()})
  if actual_hash!=baseline_hash:rt.snapshot(case["id"]+"-actual-drift",points=before)
  context=case.get("context",{});extra=None
  if context.get("model_config_overrides")or context.get("gateway_config_overrides"):extra=rt.start_gateway(case["id"],context,port=rt.ports.gateway+1);gateway=extra
  try:
   result,row,raw=rt.chat(gateway,text,case["id"],context,**kwargs);e.update(request_id=result["request_id"],http_status=result["status"],cache_status=result["cache_status"],cache_layer=result["cache_layer"])
   if result["status"]==200:V.response(raw["body"])
   stages={s["stage"]:s for s in row.get("l3_diagnostic",{}).get("stages",[])};profile_id=stages.get("final",{}).get("profile_id");source=next((p for p in self.baseline if str(p["id"])==str(profile_id)),None)
   e["actual_hit_source_id"]=profile_id;e["source_complete_response_equal"]=source is not None and raw["body"]==V.body(source)
   if result["cache_status"]=="HIT"and result["cache_layer"]=="L3":
    if source is None:raise ValueError("cache hit source not in frozen native baseline")
    V.assert_l3(result,row,raw,source)
    if not case.get("ambiguous",False)and case["label"]=="reuse_allowed":
     expected=next(s["question"]for s in self.cases["seeds"]if s["id"]==case["seed_ref"])
     if source["payload"]["question"]!=expected:raise ValueError("definite positive used wrong native source")
   if case.get("fence"):
    original=only(self.baseline,text);field=SCOPE_FIELD[case["fence"]];deadline=time.monotonic()+30;after=rt.points();matches=[]
    while time.monotonic()<deadline and result["cache_status"]!="HIT":
     after=rt.points();matches=[p for p in after if p["payload"].get("question")==text and p["payload"].get(field)!=original["payload"][field]]
     if matches:break
     rt.diag.finished.wait(.1)
    matched=matches[-1]if matches else None;_,path=rt.snapshot(case["id"]+"-after-before-clean",points=after,matched_point=matched)
    proof=matched is not None and result["cache_status"]!="HIT"
    if matched is not None:
     V.point(matched,expected_version="v2");proof=proof and V.body(matched)==raw["body"]and str(matched["id"])!=str(original["id"])
     if case["id"]=="F06":proof=proof and all(matched["payload"][k]==original["payload"][k]for k in V.SCOPES if k!="extra_scope")
    e.update(fence_evidence_valid=proof,target_scope_field=field,source_scope=original["payload"][field],observed_scope=None if matched is None else matched["payload"][field],observed_native_id=None if matched is None else matched["id"],source_native_id=original["id"],after_snapshot_sha256=sha(path))
   self.case_evidence.append(e);return result
  finally:
   if extra:extra.stop()
 def run(self):
  rt=self.rt;self.install()
  try:
   traversal=copy.deepcopy(self.cases)
   if self.legacy:traversal["positives"]=[copy.deepcopy(self.ordered[0])];traversal["negatives"]=copy.deepcopy(self.ordered[1:])
   else:traversal["negatives"]+=traversal["fence_cases"]
   arm=rt.E.run_arm(rt.stack,rt.H.ProcessGroup(rt.runtime/"logs"),{"arm":"A","threshold":.55,"margin":.05},traversal,"chat"if self.legacy else"fixture",rt.runtime,rt.plan["run_suffix"])
   if len(arm["probes"])!=len(self.ordered)or self.index!=len(self.ordered):raise ValueError("frozen traversal incomplete")
   summary=rt.E.summarise(arm);verdict=rt.E.evaluate([summary]);extra=[]
   for e in self.case_evidence:
    if not e["candidate_stable"]:extra.append("full_candidate_drift:"+e["case_id"])
    if e.get("fence_evidence_valid")is False:extra.append("missing_native_scope_proof:"+e["case_id"])
    case=next(c for c in self.ordered if c["id"]==e["case_id"])
    if case.get("fence")and e["cache_status"]=="HIT":extra.append("cross_fence_any_cached_reuse:"+e["case_id"])
   if rt.ledger.get("unexpected_baseline_changes"):extra.append("unexpected_native_baseline_overwrite")
   verdict["failures"]+=extra;verdict["ok"]=verdict["ok"]and not extra;save(rt.evidence/"arm-result.json",arm);save(rt.evidence/"matrix-result.json",{"summary":summary,"verdict":verdict,"case_evidence":self.case_evidence,"legacy_seed_source_reads":self.seed_reads,"dataset_sha256":DATASET_SHA});return verdict,copy.deepcopy(self.baseline)
  finally:self.restore()

def run_heldout(rt,cases):
 expected=[x["id"]for x in cases["positives"]+cases["negatives"]+cases["fence_cases"]]
 if expected!=cases["probe_order"]or len(expected)!=35:raise ValueError("frozen35 dataset identity changed")
 verdict,baseline=MatrixAdapter(rt,cases).run();rt.collection_info("heldout-final");return {"passed":verdict["ok"],"verdict":verdict,"complete_frozen35":True,"native_baseline_sha256":point_hash(baseline)}

def run_legacy(rt,cases):
 source_path=pathlib.Path(rt.plan["legacy_source_path"])
 if sha(source_path)!=rt.plan["legacy_source_sha256"]:raise ValueError("sealed legacy source differs")
 old=read(source_path)["points"];questions={s["question"]for s in cases["seeds"]}
 if len(old)!=4 or{p["payload"]["question"]for p in old}!=questions:raise ValueError("four genuine legacy facts required")
 for p in old:
  info=V.point(p,expected_version="legacy")
  if info["ttl_seconds"]!=86400 or p["payload"]["expires_at"]<=time.time()+600:raise ValueError("unchanged legacy source TTL is no longer usable")
 rt.snapshot("legacy-import-source",points=old,source_path=str(source_path),source_file_sha256=sha(source_path),copy_policy="all fields/IDs/vectors unchanged")
 rt.put_points(old,"legacy-unchanged");rt.plan["_legacy_native_points"]=copy.deepcopy(old)
 verdict,baseline=MatrixAdapter(rt,cases,legacy=True).run()
 rt.diag.event("ASYNC_NATIVE_WRITEBACK_SETTLE",phase="legacy_final_fence",seconds=rt.E.WRITE_SETTLE_SECONDS,reason="final F07 and already-dispatched writes before TTL isolation");rt.diag.finished.wait(rt.E.WRITE_SETTLE_SECONDS);rt.diag.check();rt.snapshot("legacy-final-fence-after-before-clean")
 if any("gateway"in label and proc.poll()is None for label,proc in rt.owned):raise ValueError("legacy fence producer exit unconfirmed before restoration")
 for attempt in range(2):
  extras,changed=baseline_changes(old,rt.points());rt.delete_points(extras,"legacy-final-fence-"+str(attempt))
  if changed:rt.put_points(changed,"legacy-final-fence-original-"+str(attempt))
  if attempt==0:
   rt.diag.event("INFLIGHT_NATIVE_WRITE_SETTLE",phase="legacy_final_fence",seconds=rt.E.WRITE_SETTLE_SECONDS,producer_gateway_exit_confirmed=True);rt.diag.finished.wait(rt.E.WRITE_SETTLE_SECONDS);rt.diag.check()
 restored,_=rt.snapshot("legacy-final-fence-restored-four");V.assert_recovery(old,restored)
 if point_hash(old)!=point_hash(restored):raise ValueError("legacy four-point source baseline not restored before TTL")
 original=only(old,next(c["question"]for c in cases["fence_cases"]if c["id"]=="F06"));expired=copy.deepcopy(original);expired["payload"]["expires_at"]=time.time()-60
 if expired["payload"]["expires_at"]<=expired["payload"]["stored_at"]:raise ValueError("expired derivative would precede original stored time")
 rt.snapshot("legacy-expired-derivative",points=[expired],synthetic=True,source_point_id=original["id"],changed_fields={"payload.expires_at":{"before":original["payload"]["expires_at"],"after":expired["payload"]["expires_at"]}},stage1_absence_required=False)
 rt.put_points([expired],"legacy-expired-only-field");gateway=rt.start_gateway("legacy-TTL")
 try:
  probe=next(c for c in cases["positives"]if c["id"]=="P01");result,row,raw=rt.chat(gateway,probe["question"],"legacy-expired-query");assert_miss(result);V.response(raw["body"])
  rt.diag.event("ASYNC_NATIVE_WRITEBACK_SETTLE",phase="legacy_TTL",seconds=rt.E.WRITE_SETTLE_SECONDS,reason="capture actual TTL MISS writeback before source restoration");rt.diag.finished.wait(rt.E.WRITE_SETTLE_SECONDS);rt.diag.check();rt.snapshot("legacy-expired-after-query")
 finally:gateway.stop()
 rt.snapshot("legacy-expired-producer-exited-before-clean")
 for attempt in range(2):
  extras,changed=baseline_changes(old,rt.points());rt.delete_points(extras,"legacy-expired-query-writeback-"+str(attempt))
  if changed:rt.put_points(changed,"legacy-original-before-coexistence-"+str(attempt))
  if attempt==0:
   rt.diag.event("INFLIGHT_NATIVE_WRITE_SETTLE",phase="legacy_TTL",seconds=rt.E.WRITE_SETTLE_SECONDS,producer_gateway_exit_confirmed=True);rt.diag.finished.wait(rt.E.WRITE_SETTLE_SECONDS);rt.diag.check()
 restored,_=rt.snapshot("legacy-TTL-restored-four");V.assert_recovery(old,restored)
 if point_hash(old)!=point_hash(restored):raise ValueError("legacy four-point source baseline not restored after TTL")
 gateway=rt.start_gateway("legacy-v2-coexistence")
 for seed in cases["seeds"]:rt.fixture(gateway,seed["question"],cases["seed_answers"][seed["id"]],"legacy-coexist-"+seed["id"])
 coexist=rt.wait_points("legacy-and-v2-coexistence",lambda ps:len(ps)==8 and sum(p["payload"].get("profile_identity_version")=="v2"for p in ps)==4)
 for p in old:
  observed=next((x for x in coexist if str(x["id"])==str(p["id"])),None)
  if observed!=p:raise ValueError("legacy source changed during native v2 coexistence")
  new=next(x for x in coexist if x["payload"]["question"]==p["payload"]["question"]and x["payload"].get("profile_identity_version")=="v2");V.point(new,expected_version="v2")
  if any(new["payload"][k]!=p["payload"][k]for k in V.SCOPES)or V.body(new)!=V.body(p):raise ValueError("legacy/v2 pair does not have matching full sources/scopes")
 (gateway,),recovered=snapshot_recovery(rt,[gateway],coexist,"legacy-v2-full-recovery");observations=[]
 for case_id in("P01","P05"):
  candidate_before,_=rt.snapshot("legacy-coexist-"+case_id+"-before");V.assert_recovery(recovered,candidate_before)
  if point_hash(candidate_before)!=point_hash(recovered):raise ValueError("coexistence full native candidate baseline drifted")
  case=next(c for c in cases["positives"]if c["id"]==case_id);result,row,raw=rt.chat(gateway,case["question"],"legacy-coexist-"+case_id);V.response(raw["body"])
  final=rt.H.stage_by_name(row,"final")or{};q=rt.H.stage_by_name(row,"qdrant")or{};seed_question=next(s["question"]for s in cases["seeds"]if s["id"]==case["seed_ref"]);pair=[p for p in recovered if p["payload"]["question"]==seed_question]
  candidate_ids={str(c["id"])for c in q.get("candidates",[])}
  if not{str(p["id"])for p in pair}.issubset(candidate_ids):raise ValueError("legacy/v2 duplicate source candidates not both observed")
  if result["cache_status"]=="HIT":
   native=next((p for p in pair if str(p["id"])==str(final.get("profile_id"))),None)
   if native is None:raise ValueError("coexistence returned wrong opaque source")
   V.assert_l3(result,row,raw,native)
  elif result["status"]!=200 or result["cache_status"]!="MISS"or final.get("reason")!="low_margin":raise ValueError("coexistence did not produce correct source or documented low-margin safe MISS")
  if result["cache_status"]=="MISS":
   rt.diag.event("ASYNC_NATIVE_WRITEBACK_SETTLE",case_id=case_id,seconds=rt.E.WRITE_SETTLE_SECONDS,reason="capture native MISS writeback before owned candidate restoration");rt.diag.finished.wait(rt.E.WRITE_SETTLE_SECONDS);rt.diag.check()
  after,_=rt.snapshot("legacy-coexist-"+case_id+"-after-before-clean");gateway.stop();restored=[]
  for attempt in range(2):
   extras,changed=baseline_changes(recovered,rt.points());rt.delete_points(extras,"legacy-coexist-"+case_id+"-"+str(attempt))
   if changed:rt.put_points(changed,"legacy-coexist-original-"+case_id+"-"+str(attempt))
   restored.append({"attempt":attempt+1,"removed_ids":extras,"restored_ids":[p["id"]for p in changed]})
   if attempt==0:
    rt.diag.event("INFLIGHT_NATIVE_WRITE_SETTLE",case_id=case_id,seconds=rt.E.WRITE_SETTLE_SECONDS,producer_gateway_exit_confirmed=True,server_inflight_allocation_still_possible=True);rt.diag.finished.wait(rt.E.WRITE_SETTLE_SECONDS);rt.diag.check()
  actual,_=rt.snapshot("legacy-coexist-"+case_id+"-restored-baseline");V.assert_recovery(recovered,actual)
  if point_hash(actual)!=point_hash(recovered):raise ValueError("coexistence exact baseline not restored")
  observations.append({"case_id":case_id,"cache_status":result["cache_status"],"actual_source_id":final.get("profile_id"),"reason":final.get("reason"),"observed_pair_ids":[p["id"]for p in pair],"candidate_before_full_sha256":point_hash(candidate_before),"after_before_clean_full_sha256":point_hash(after),"restored_full_sha256":point_hash(actual),"restoration":restored})
  if case_id!="P05":
   (gateway,)=rt.restart_gateways([gateway]);rt.diag.event("LOCAL_STAGE1_REFRESH_SETTLE",case_id=case_id,seconds=rt.E.SETTLE_SECONDS,reason="fresh Gateway after exact native candidate restoration; memory L1/L2 reset");rt.diag.finished.wait(rt.E.SETTLE_SECONDS);rt.diag.check()
 result={"passed":verdict["ok"],"verdict":verdict,"opaque_legacy_points":4,"native_v2_coexistence_points":4,"full_recovery":True,"expired_derivative_final_no_adoption":True,"expired_stage1_shortlist_absence_not_required":True,"coexistence_queries":observations,"expected_combined":19,"source_file_sha256":sha(source_path)};save(rt.evidence/"legacy-result.json",result);return result

def run_capture(rt,cases):
 import yaml
 old=read(rt.plan["storage_questions_source"]);questions=[p["payload"]["question"]for p in old["points"]]
 if len(questions)!=4:raise ValueError("four frozen capacity source questions required")
 proxy=rt.D.NativeIndexProxy(rt.diag,rt.url,rt.collection,listen_port=rt.plan["proxy_port"],tag="source-native-eight")
 gateway=None;sources=[];provenance=[]
 try:
  proxy_url=rt.action("source_proxy_start",proxy.start)
  rt.gateway_spawn_callback=lambda proc,argv:proxy.bind_gateway(proc,binary_path=argv[0],config_path=argv[argv.index("-config")+1])
  path,ports=rt.build_config("source-capture",qdrant_address=proxy_url);cfg=yaml.safe_load(path.read_text(encoding="utf-8"));keys=[]
  for i in range(4):
   key=rt.H.API_KEY+"-source-"+str(i);keys.append(key);cfg["auth"]["api_keys"].append(key);cfg["auth"]["key_tenants"][key]="test-li31-source-"+str(i)
  path.write_text(yaml.safe_dump(cfg),encoding="utf-8");gateway=rt.H.Gateway(path,rt.runtime,ports,rt.H.ProcessGroup(rt.runtime/"logs"));gateway.start();proof=rt.action("source_native_eight_receipts",lambda:proxy.wait_for_indexes(timeout=60));save(rt.evidence/"source-native-eight.json",proof)
  for i,text in enumerate(questions):
   result,row,raw=rt.chat(gateway,text,"source-"+str(i),key=keys[i]);assert_miss(result);expected=raw["body"]
   points=rt.wait_points("source-"+str(i)+"-native",lambda ps:any(p["payload"].get("question")==text and V.body(p)==expected for p in ps));point=next(p for p in points if p["payload"].get("question")==text and V.body(p)==expected);V.point(point,expected_version="v2");sources.append(point);provenance.append({"request_id":result["request_id"],"http_response":expected,"source_id":point["id"],"source_kind":"real Mock MISS through new Gateway"})
  save(rt.evidence/"native-profiles.json",{"points":sources,"provenance":capacity_provenance(provenance),"gateway_sha256":rt.plan["gateway_sha256"],"source_questions_sha256":sha(rt.plan["storage_questions_source"])})
  return {"passed":True,"actual_chat":4,"actual_fixture":0,"points":4,"source_kind":"real Mock answers, not short factual fixtures"}
 finally:
  try:
   if gateway:gateway.stop()
  finally:closed=proxy.close();save(rt.evidence/"source-proxy-close.json",closed)

def main():
 p=argparse.ArgumentParser();p.add_argument("--repo",type=pathlib.Path,required=True);p.add_argument("--plan",type=pathlib.Path,required=True);a=p.parse_args();root=pathlib.Path(__file__).parents[1];plan=read(a.plan);mode=plan["mode"];cases_path=a.repo/"tests/l3-acceptance/cases/full-payload-heldout-20261031.json"
 if sha(cases_path)!=DATASET_SHA:raise RuntimeError("immutable heldout changed")
 cases=read(cases_path);plan["execution_plan_path"]=str(a.plan.resolve());rt=AcceptanceRuntime(a.repo,root,plan);outcome=None;error=None
 try:
  rt.activate();rt.start_stack();rt.ensure_collection()
  if mode=="identity":outcome=run_identity(rt,cases)
  elif mode=="heldout":outcome=run_heldout(rt,cases)
  elif mode=="capture-storage-source":outcome=run_capture(rt,cases)
  elif mode=="legacy":outcome=run_legacy(rt,cases)
  else:raise ValueError("unknown frozen mode")
  if not outcome["passed"]:rt.diag.fail("acceptance_evidence_failed",outcome)
 except BaseException as exc:
  error=repr(exc)
  if rt.diag is not None:rt.diag.fail("acceptance_exception",error)
  if rt.out.exists():save(rt.out/"exception.json",{"error":error,"traceback":traceback.format_exc()})
 finally:
  if rt.diag is not None:rt.close(outcome=outcome is not None and outcome.get("passed",False))
 return 0 if outcome and outcome["passed"]and not error and rt.diag.first_failure is None else 1
if __name__=="__main__":raise SystemExit(main())
