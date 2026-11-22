"""Offline only: bind the final v11 release, full controls and owned native driver."""
import ast
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parents[1]


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text(encoding="utf-8-sig"))
def save(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding="utf-8")
def once(text,before,after):
    assert text.count(before)==1,before
    return text.replace(before,after,1)
def bind_urls(value):
    if isinstance(value,dict):return {k:bind_urls(v) for k,v in value.items()}
    if isinstance(value,list):return [bind_urls(v) for v in value]
    return "http://127.0.0.1:28333" if value=="__OWNED_QDRANT_URL__" else value


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--out",default="native-plan-v11-03");args=parser.parse_args()
    assert Path(args.out).name==args.out and args.out not in (".","..")
    out=ROOT/args.out;out.mkdir(exist_ok=False)
    support=out/"support";support.mkdir();controls=out/"controls";controls.mkdir()
    packet=PROJECT/"routecache-origin-routing-goal-20261113-01/handoff/qualified-minimal-v11-01"
    qualified=read(packet/"QUALIFIED.json")
    assert qualified["source_zip_sha256"]=="19aa363e39ae6f3fe3fc8e27f64799022147b7590a0979b9d2974776810680b4"
    assert qualified["binary_sha256"]=="0f3556c2c24f1bcafff311b8a7f4971e8dd419fa230cde2e4acde09fa49ebeaa"
    assert sha(packet/"source.zip")==qualified["source_zip_sha256"]
    assert sha(packet/"gateway.exe")==qualified["binary_sha256"]
    assert sha(packet/"mock-backend.exe")==qualified["mock_binary_sha256"]
    source_map=read(packet/"FILES-SHA256.json")
    with zipfile.ZipFile(packet/"source.zip") as z:
        assert len(source_map)==883
        assert all(hashlib.sha256(z.read(n)).hexdigest()==s for n,s in source_map.items())
    final=PROJECT/"routecache-parallel-20261113/e2e/versions/final-minimal-v11-05/FINAL-RECEIPT.json"
    gate=read(final)
    assert gate["status"]=="FUNCTIONAL_PASS" and gate["exit_code"]==0
    assert gate["source_zip_sha256"]==qualified["source_zip_sha256"]
    assert gate["all_source_files_exact_after_run"] and gate["all_binaries_exact_after_run"]
    original=PROJECT/"l3-retrieval-opt-20261111-01/aiperf-full-c32-2round-20261113-03/r1/inputs.jsonl"
    assert sha(original)=="62af4a2b35902adcaa381db9625706380421c1c4853c93ed8140a1d5b440bb98"
    bindings=dict(status="FINAL_V11_BOUND_PREPARATION_ONLY_NOT_A_NATIVE_GRANT",source_zip=str(packet/"source.zip"),source_zip_sha256=sha(packet/"source.zip"),source_files=883,
                  gateway=str(packet/"gateway.exe"),binary_sha256=sha(packet/"gateway.exe"),mock=str(packet/"mock-backend.exe"),mock_binary_sha256=sha(packet/"mock-backend.exe"),
                  qualification=str(packet/"QUALIFIED.json"),qualification_sha256=sha(packet/"QUALIFIED.json"),source_map=str(packet/"FILES-SHA256.json"),source_map_sha256=sha(packet/"FILES-SHA256.json"),
                  final_E2E_receipt=str(final),final_E2E_receipt_sha256=sha(final),original_run_all_invocations=gate["original_run_all_invocations"],
                  original_pool=str(original),original_pool_sha256=sha(original),pool_records=65536,pool_bytes=original.stat().st_size,
                  native_performance="NOT_RUN",private_blind_materials="NOT_READ")
    save(out/"BINDINGS.json",bindings)
    memo=dict(enabled=True,capacity=1024,max_bytes=16777216,hit_ttl_ms=500,miss_ttl_ms=100)
    owner="lifecycle-goal-20261113-exclusive"
    parent=read(ROOT/"frozen-controls-v8/FROZEN.json")
    base_configs={}
    for name in ["guard-only","Gref"]:
        record=parent["profiles"][name];p=ROOT/"frozen-controls-v8"/record["path"]
        assert sha(p)==record["sha256"]
        config=bind_urls(read(p));eviction=config["cache"]["l3"]["eviction"]
        if not eviction.get("enabled"):eviction.update(owner=owner,exclusive_collection=True,publication_wait=False)
        config["cache"]["l3"]["query_memo"]=dict(memo,enabled=False)
        save(controls/(name+"-base.json"),config);base_configs[name]=config
    effective={}
    for name in ["guard-only","memo-only","Gref","Gref-memo"]:
        control="Gref" if name.startswith("Gref") else "guard-only"
        config=json.loads(json.dumps(base_configs[control]));config["cache"]["l3"]["query_memo"]=dict(memo,enabled=name in ["memo-only","Gref-memo"])
        path=controls/(name+".json");save(path,config);effective[name]=dict(path=str(path.relative_to(ROOT)).replace("\\","/"),sha256=sha(path))
    for off,on in [("guard-only","memo-only"),("Gref","Gref-memo")]:
        a=read(ROOT/effective[on]["path"]);a["cache"]["l3"]["query_memo"]["enabled"]=False
        assert a==read(ROOT/effective[off]["path"])
    plan=dict(status="OFFLINE_PREPARED_NATIVE_TICKET_REQUIRED",source_archive_sha256=bindings["source_zip_sha256"],binary_sha256=bindings["binary_sha256"],owner=owner,query_memo=memo,
              frozen_controls={name:dict(path=str((controls/(name+"-base.json")).relative_to(ROOT)).replace("\\","/"),sha256=sha(controls/(name+"-base.json"))) for name in base_configs},effective_configs=effective,
              parent_control_manifest_sha256=sha(ROOT/"frozen-controls-v8/FROZEN.json"),
              phases={"pilot4":dict(order=["guard-only","memo-only","Gref","Gref-memo"],purpose="One pair per comparison, opportunity/health diagnosis only, not repeated acceptance",dispatch_seconds_per_arm=60,concurrency=32),
                      "confirm8":dict(order=["Gref-memo","Gref","memo-only","guard-only","guard-only","memo-only","Gref","Gref-memo"],purpose="Only after independent additional grant; completes 3 reversed pairs per comparison together with unchanged pilot4",dispatch_seconds_per_arm=60,concurrency=32)},
              runtime_ports=[28090,28181,28182,28333,28334,29111,29112,29113,29114,29115],original_pool_unchanged=True,
              resource_scope="RPC lookup/background actual client attempts; service CPU by role and load-window bounds per successful business request; remote lane CPU UNKNOWN; zero replay TPOT preserved",
              expected_time_minutes=dict(pilot4=20,confirm8=35,hard_ETAs_are_not_grants=True),
              identifiability="Full-pool duplicate excess46.948%, but minimum exact revisit4000 rows and first4000 unique. Actual timestamps/exact-cache/memo probe/invalidations decide opportunity.")
    save(out/"PLAN.json",plan)
    old=ROOT/"native-support-v8-02"
    text=(old/"driver.py").read_text(encoding="utf-8")
    text=once(text,"MEMO_ROOT=Path(__file__).resolve().parents[1]","MEMO_ROOT=Path(__file__).resolve().parents[2]")
    text=once(text,"plan=json.loads((MEMO_ROOT/'PROTOCOL.json').read_text(encoding='utf-8'))","plan=json.loads(Path(__import__('os').environ['MEMO_PLAN_FILE']).read_text(encoding='utf-8'))")
    text=once(text,"assert a.sha(a.GATEWAY)==check['binary_sha256']","assert a.sha(a.GATEWAY)==check['binary_sha256']\na.MOCK=Path(__import__('os').environ['MEMO_MOCK'])\nassert a.sha(a.MOCK)==check['mock_binary_sha256']")
    text=once(text,"            l3['query_memo']=dict(plan['query_memo'],enabled=name in ('memo-only','Gref-memo'))","            l3['query_memo']=dict(plan['query_memo'],enabled=name in ('memo-only','Gref-memo'))\n            effective_spec=plan['effective_configs'][name]\n            assert a.sha(MEMO_ROOT/effective_spec['path'])==effective_spec['sha256']\n            assert configs['gateway']==a.read(MEMO_ROOT/effective_spec['path'])")
    text=once(text,"    for number,name in enumerate(order,1):","    for number,name in enumerate(order,1):\n        ticket=json.loads(Path(__import__('os').environ['MEMO_NATIVE_TICKET']).read_text(encoding='utf-8-sig'))\n        assert time.time()<=ticket.get('expires_unix',float('inf')),'native ticket expired before next arm'")
    # Strict warm success, without changing any gateway/model query budget.
    old_ready="terminal and (not enabled or lifecycle.get('ready'))"
    text=once(text,old_ready,"terminal and result==('disabled' if disabled else 'ready') and not stats.get('vectorwarm_errors',0) and (not enabled or lifecycle.get('ready'))")
    # Supplement the periodic sampler with a guaranteed pre-load/live-pre-close
    # snapshot, so a fast shutdown cannot erase the outer CPU boundary.
    hook='''
active_sampler=None
original_cpu_sample=Sampler.sample
def interval_cpu_sample(self):
    began=time.monotonic_ns()
    value=original_cpu_sample(self)
    value['cpu_sample_begin_ns']=began
    value['cpu_sample_end_ns']=time.monotonic_ns()
    return value
Sampler.sample=interval_cpu_sample
sampler_enter=Sampler.__enter__
sampler_exit=Sampler.__exit__
def enter_owned_sampler(self):
    global active_sampler
    active_sampler=self
    return sampler_enter(self)
def exit_owned_sampler(self,*args):
    global active_sampler
    try:return sampler_exit(self,*args)
    finally:active_sampler=None
Sampler.__enter__=enter_owned_sampler
Sampler.__exit__=exit_owned_sampler
def capture_cpu_boundary(kind):
    if active_sampler is not None:
        sample=active_sampler.sample();sample['boundary']=kind
        with active_sampler.path.with_name('cpu-boundaries.jsonl').open('a',encoding='utf-8') as stream:stream.write(json.dumps(sample)+'\\n')
original_profile_command=a.aiperf_command
def boundary_command(folder):
    capture_cpu_boundary('before_load')
    return original_profile_command(folder)
a.aiperf_command=boundary_command
original_gateway_close=a.Gateway.close
def boundary_close(self):
    capture_cpu_boundary('before_gateway_close')
    return original_gateway_close(self)
a.Gateway.close=boundary_close
'''
    text=once(text,"dependencies=[];results=[]",hook+"\ndependencies=[];results=[]")
    ast.parse(text);(support/"driver.py").write_text(text,encoding="utf-8")
    helper=(old/"benchlib.py").read_text(encoding="utf-8")
    helper=once(helper,"parents[3]/'l3-lifecycle-goal-20261113-01'","parents[4]/'l3-lifecycle-goal-20261113-01'")
    ast.parse(helper);(support/"benchlib.py").write_text(helper,encoding="utf-8")
    shutil.copyfile(ROOT/"v11_execute_template.py",out/"execute.py")
    files={p.relative_to(out).as_posix():sha(p) for p in out.rglob('*') if p.is_file()}
    save(out/"FILES-SHA256.json",files)
    print(json.dumps(dict(status="PREPARED_ONLY",source=bindings["source_zip_sha256"],gateway=bindings["binary_sha256"],full_config_sha256=effective,planned_files=len(files))))


if __name__=="__main__":main()
