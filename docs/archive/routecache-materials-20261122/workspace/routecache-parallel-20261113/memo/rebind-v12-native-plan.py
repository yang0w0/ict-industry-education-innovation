"""Lightweight offline v12 rebind; never imports/runs the native support code."""
import ast
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parents[1]


def read(p):return json.loads(p.read_text(encoding="utf-8-sig"))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding="utf-8")
def once(s,a,b):
    assert s.count(a)==1,a
    return s.replace(a,b,1)
def function_span(text,signature):
    start=text.index(signature);end=text.find("\nfunc ",start+1)
    return text[start:end if end>=0 else len(text)]


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--out",default="native-plan-v12-02");args=parser.parse_args()
    assert Path(args.out).name==args.out and args.out not in (".","..")
    old=ROOT/"native-plan-v11-03";out=ROOT/args.out;out.mkdir(exist_ok=False)
    for name,want in read(old/"FILES-SHA256.json").items():assert sha(old/name)==want,name
    packet=PROJECT/"routecache-origin-routing-goal-20261113-01/handoff/qualified-final-v12-01"
    q=read(packet/"QUALIFIED.json");source=packet/"source.zip";source_map=read(packet/"FILES-SHA256.json")
    assert q["source_zip_sha256"]==sha(source)=="cee94168d49b1dbe9afa262c215d87419668d36e92fde8a52116f36513cbef51"
    assert q["gateway_sha256"]==sha(packet/"gateway.exe")=="d05564b1e59aecfb18ee092b2a735d7c5897767816e6ca5d6efeb563a885e996"
    assert q["mock_sha256"]==sha(packet/"mock-backend.exe")=="28ea7e8989df5a69216199d68466ab87065b913eb5fc9ffb084a9d7ed676681a"
    previous=read(old/"BINDINGS.json")
    with zipfile.ZipFile(source) as z,zipfile.ZipFile(previous["source_zip"]) as prior:
        assert len(source_map)==888 and all(hashlib.sha256(z.read(n)).hexdigest()==s for n,s in source_map.items())
        core=["internal/cache/key.go","internal/cache/semantic_query_memo.go","internal/cache/semantic_lifecycle.go","internal/cache/semantic_rpc_stats.go","internal/config/config.go","internal/config/semantic_lifecycle.go"]
        assert all(z.read(n)==prior.read(n) for n in core)
        spans={}
        for n,signature in [("internal/cache/semantic.go","func semanticWritebackFingerprint("),("internal/cache/orchestrator.go","func (o *Orchestrator) LookupSemantic("),("internal/cache/orchestrator.go","func (o *Orchestrator) exactGate(")]:
            a=function_span(prior.read(n).decode("utf-8-sig"),signature);b=function_span(z.read(n).decode("utf-8-sig"),signature)
            spans[signature]=a==b
        assert all(spans.values()),spans
    final=PROJECT/"routecache-parallel-20261113/e2e/versions/final-drain-mock-v12-06/FINAL-RECEIPT.json"
    gate=read(final) if final.exists() else {}
    gate_pass=gate.get('status')=='FINAL888_PUBLIC_FUNCTIONAL_PASS' and gate.get('exit_code')==0 and gate.get('all_10_suites_passed') is True and gate.get('source_zip_sha256')==q['source_zip_sha256'] and gate.get('binaries',{}).get('gateway.exe')==q['gateway_sha256'] and gate.get('binaries',{}).get('mock-backend.exe')==q['mock_sha256'] and gate.get('source_all888_post_exact') is True and gate.get('two_binaries_post_exact') is True and gate.get('all_resource_handles_terminal') is True
    bindings=dict(previous)
    bindings.update(status="V12_EXACT_BOUND_FINAL_GATE_VERIFIED_NATIVE_TICKET_NOT_GRANTED" if gate_pass else "V12_EXACT_BOUND_FINAL_PUBLIC_GATE_PENDING_NATIVE_TICKET_NOT_GRANTED",source_zip=str(source),source_zip_sha256=sha(source),source_files=888,
                    gateway=str(packet/"gateway.exe"),binary_sha256=sha(packet/"gateway.exe"),mock=str(packet/"mock-backend.exe"),mock_binary_sha256=sha(packet/"mock-backend.exe"),
                    qualification=str(packet/"QUALIFIED.json"),qualification_sha256=sha(packet/"QUALIFIED.json"),source_map=str(packet/"FILES-SHA256.json"),source_map_sha256=sha(packet/"FILES-SHA256.json"),
                    final_E2E_receipt=str(final),final_E2E_receipt_sha256=sha(final) if gate_pass else None,original_run_all_invocations=gate.get('original_run_all_invocations') if gate_pass else None,
                    final_gate_at_preparation="PASS_EXACT_FINAL888" if gate_pass else "PENDING_OR_INCOMPATIBLE",native_performance="NOT_RUN",
                    unchanged_memo_core_files=core,unchanged_exact_gate_and_fingerprint=spans,old_v11_E2E_inherited=False)
    save(out/"BINDINGS.json",bindings)
    shutil.copytree(old/"controls",out/"controls")
    plan=read(old/"PLAN.json");plan.update(status="V12_OFFLINE_PREPARED_FINAL_GATE_BOUND_WAITING_COORDINATOR_NATIVE_TICKET" if gate_pass else "V12_OFFLINE_PREPARED_PENDING_FINAL_GATE_AND_COORDINATOR_NATIVE_TICKET",source_archive_sha256=bindings["source_zip_sha256"],binary_sha256=bindings["binary_sha256"])
    for field in ["frozen_controls","effective_configs"]:
        for spec in plan[field].values():
            spec["path"]=spec["path"].replace("native-plan-v11-03/",out.name+"/")
            assert sha(ROOT/spec["path"])==spec["sha256"]
    plan["pilot_claim_limits"]={"may_reject_enablement":True,"may_observe_local_reuse_or_cost":True,"may_confirm_repeatable_CPU_P99_gain":False,"may_confirm_formal_40_30":False,"confirmation":"Three independent reversed pairs per comparison, exact source/config, correctness/health/resource evidence. No opportunities does not refute all workloads."}
    plan['confirmation_reuse_constraints']={'pilot_counts_only_if_unchanged':['complete 888 source ZIP','Gateway and Mock binaries','all four complete CFG','original pool and helper/controller bytes','C32/60s dispatch, reset/warm protocol and CPU/RPC sampling boundaries'],'if_candidate_timing_or_config_changed':'Old pilot cannot count. Freeze a new exact plan and request three fresh independent pairs per comparison; confirm8 alone is insufficient.','pilot_plus_confirm8':'One pilot pair plus two newly independent reversed pairs per comparison; each arm uses fresh state.'}
    plan["success_denominators"]={"CPU":"successful complete business HTTP/SSE requests in the measured load window; retrieval-service set gateway/Qdrant/embedding/reranker/judge explicitly named; not LookupSemantic probes or successful RPCs", "RPC":"actual lookup/background client-attempt deltas / same successful business-request count; failed/canceled attempts included; warm excluded by before snapshot, tail separately UNKNOWN if absent", "memo":"positive+negative successful probes / (hits+misses); later cancellation may still count, so not delivered business-hit rate", "remote_CPU_by_lane":"UNKNOWN; no RPC-proportional attribution", "error_rate":"all dispatched requests, separately from success denominator"}
    save(out/"PLAN.json",plan)
    (out/"support").mkdir()
    for name in ["driver.py","benchlib.py"]:shutil.copyfile(old/"support"/name,out/"support"/name)
    execute=(old/"execute.py").read_text(encoding="utf-8")
    execute=once(execute,'default="v11-pilot4-01"','default="v12-pilot4-01"')
    execute=once(execute,'a.name.startswith("v11-"+a.phase+"-")','a.name.startswith("v12-"+a.phase+"-")')
    execute=once(execute,',("final_E2E_receipt","final_E2E_receipt_sha256")','')
    helper='''
def compatible_final_gate(g,b):
    return isinstance(g,dict) and g.get('status')=='FINAL888_PUBLIC_FUNCTIONAL_PASS' and g.get('exit_code')==0 and g.get('all_10_suites_passed') is True and g.get('source_zip_sha256')==b['source_zip_sha256'] and g.get('binaries',{}).get('gateway.exe')==b['binary_sha256'] and g.get('binaries',{}).get('mock-backend.exe')==b['mock_binary_sha256'] and g.get('source_all888_post_exact') is True and g.get('two_binaries_post_exact') is True and g.get('all_resource_handles_terminal') is True

'''
    execute=once(execute,"def main():",helper+"def main():")
    execute=once(execute,"    if not a.execute:","    gate_path=Path(b['final_E2E_receipt'])\n    try:gate=read(gate_path)\n    except (OSError,ValueError):gate=None\n    gate_pass=compatible_final_gate(gate,b)\n    if gate_pass and b.get('final_E2E_receipt_sha256'):gate_pass=sha(gate_path)==b['final_E2E_receipt_sha256']\n    if not a.execute:")
    execute=once(execute,'state="VALIDATED_NOT_RUN",binary_sha256=b["binary_sha256"]','state="BOUND_NOT_RUN",final_gate="PASS" if gate_pass else "PENDING_OR_INCOMPATIBLE",binary_sha256=b["binary_sha256"]')
    execute=once(execute,'    assert a.ticket is not None,"explicit separate native ticket required"','    assert gate_pass,"exact v12 final public gate and true cleanup must pass first"\n    gate_sha256=sha(gate_path)\n    assert a.ticket is not None,"explicit separate native ticket required"')
    execute=once(execute,'dict(ticket=ticket,claimed_unix=time.time(),plan_sha256=sha(PLAN_ROOT/"PLAN.json"))','dict(ticket=ticket,claimed_unix=time.time(),plan_sha256=sha(PLAN_ROOT/"PLAN.json"),final_gate_sha256=gate_sha256)')
    execute=once(execute,'binary_sha256=b["binary_sha256"],log_sha256=sha(log)','binary_sha256=b["binary_sha256"],final_gate_sha256=gate_sha256,log_sha256=sha(log)')
    ticket_helper='''
def validate_ticket(ticket,b,plan,name,phase,now):
    scopes=ticket.get('scope',[])
    if isinstance(scopes,str):scopes=[scopes]
    assert ticket.get('state')=='GRANTED' and scopes==['memo-native-'+name]
    assert ticket.get('granted_by_thread')=='01a1d26f-bfb4-7330-a17d-5cbcddcda329','total coordinator must grant'
    assert ticket.get('owner_thread')=='01a1d356-96c4-7391-b186-323efaafefe2','wrong owner'
    assert ticket.get('single_use') is True and ticket.get('no_concurrent_heavy_jobs') is True
    start=ticket.get('not_before_unix');end=ticket.get('expires_unix')
    assert type(start) in (int,float) and type(end) in (int,float) and __import__('math').isfinite(start) and __import__('math').isfinite(end),'finite ticket window required'
    assert start<=now<=end and start<end,'ticket not current'
    for key in ('source_zip_sha256','binary_sha256','mock_binary_sha256'):
        assert ticket.get(key)==b[key],'ticket '+key+' differs'
    assert ticket.get('plan_sha256')==sha(PLAN_ROOT/'PLAN.json'),'ticket plan changed'
    assert ticket.get('full_cfg_sha256')=={k:v['sha256'] for k,v in plan['effective_configs'].items()},'ticket CFG changed'
    spec=plan['phases'][phase];arms=len(spec['order'])
    assert ticket.get('arm_limit')==arms and ticket.get('concurrency')==spec['concurrency']
    assert ticket.get('dispatch_seconds_per_arm')==spec['dispatch_seconds_per_arm'] and ticket.get('dispatch_seconds_total')==arms*spec['dispatch_seconds_per_arm']

'''
    execute=once(execute,'def main():',ticket_helper+'def main():')
    ticket_start=execute.index('    ticket=read(a.ticket);scopes=')
    ticket_end=execute.index('    import psutil',ticket_start)
    execute=execute[:ticket_start]+'    ticket=read(a.ticket)\n    validate_ticket(ticket,b,plan,a.name,a.phase,time.time())\n'+execute[ticket_end:]
    ast.parse(execute);(out/"execute.py").write_text(execute,encoding="utf-8")
    request=dict(state="REQUESTED_NOT_AUTHORIZED",scope=["memo-native-v12-pilot4-01"],owner_thread="01a1d356-96c4-7391-b186-323efaafefe2",recipient_group_lead="01a1d4a5-9e7a-7651-a8ba-7e789db65f89",required_signer_thread="01a1d26f-bfb4-7330-a17d-5cbcddcda329",not_before_unix=None,expires_unix=None,no_concurrent_heavy_jobs=None,single_use=True,
                 arm_limit=4,concurrency=32,dispatch_seconds_per_arm=60,dispatch_seconds_total=240,requested_window_seconds=1200,strict_gateway_stop_budget_ms=8000,
                 preconditions=["Exact v12 final E2E pass + actual return/clearance", "Coordinator signed fresh scope/owner/time/concurrency ticket relayed by group lead", "All 888 source, Gateway, new Mock, four full cfg and helper SHA still exact"],
                 not_authorized=["Go/build/new service/load before ticket", "Parameter search or private blind-set access", "Formal direct D/G load", "confirm8 under pilot4 ticket"],final_confirmation_requires_separate_scope="memo-native-v12-confirm8-01",confirmation_arm_count=8,confirmation_requested_window_seconds=2100)
    request.update(granted_by_thread=None,source_zip_sha256=bindings['source_zip_sha256'],binary_sha256=bindings['binary_sha256'],mock_binary_sha256=bindings['mock_binary_sha256'],plan_sha256=sha(out/'PLAN.json'),full_cfg_sha256={k:v['sha256'] for k,v in plan['effective_configs'].items()})
    save(out/"NATIVE-TICKET-REQUEST.json",request)
    matrix=dict(source_zip_sha256=bindings['source_zip_sha256'],gateway_sha256=bindings['binary_sha256'],mock_sha256=bindings['mock_binary_sha256'],full_cfg=plan['effective_configs'],pilot4_order=plan['phases']['pilot4']['order'],pairs=[dict(comparison='memo independent',off='guard-only',on='memo-only',pilot_pair_count=1),dict(comparison='frozen Gref combination',off='Gref',on='Gref-memo',pilot_pair_count=1)],only_cfg_difference_within_pair='cache.l3.query_memo.enabled',pilot_can_confirm_repeatable_gain=False,pilot_can_reject_enablement_or_observe_local_reuse=True,confirmation8_order=plan['phases']['confirm8']['order'],full_pool=True,private_blind_read=False)
    save(out/'PAIR-MATRIX.json',matrix)
    save(out/"FILES-SHA256.json",{p.relative_to(out).as_posix():sha(p) for p in out.rglob('*') if p.is_file()})
    print(json.dumps(dict(status="V12_REBOUND_ONLY_NOT_RUN",source=bindings["source_zip_sha256"],gateway=bindings["binary_sha256"],mock=bindings["mock_binary_sha256"],gate=bindings["final_gate_at_preparation"],requested_seconds=1200,cfg_sha256={k:v["sha256"] for k,v in plan['effective_configs'].items()})))


if __name__=="__main__":main()
