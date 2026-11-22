"""li31 B-only boundary fixtures; no real L3 or business requests."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

parser=argparse.ArgumentParser();parser.add_argument("--repo",required=True);parser.add_argument("--root",required=True);parser.add_argument("--label",default="native8-boundaries");parser.add_argument("--tests",nargs="*")
args=parser.parse_args();repo=Path(args.repo).absolute();root=Path(args.root).absolute();out=root/"b";temp=out/"unit-temp";temp.mkdir(exist_ok=True)
for name in("TMPDIR","TEMP","TMP"):os.environ[name]=str(temp)
tempfile.tempdir=None;sys.dont_write_bytecode=True;sys.path.insert(0,str(repo/"tests/l3-acceptance"))
import semantic_perf as P

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
files=["storage_diagnostic.py","semantic_perf.py","full_payload.py","test_storage_diagnostic.py","test_semantic_perf.py","test_full_payload.py","test_native_index_proxy.py","l3harness.py","client_control.py"]
files=[repo/"tests/l3-acceptance"/name for name in files]+[repo/"docs/interfaces/tests.md",repo/"tests/l3-acceptance/README.md"]
identity=lambda:{str(path.relative_to(repo)).replace("\\","/"):digest(path)for path in files}
before=identity();observed=[];audit=[];original=tempfile.mkdtemp
def created(*positional,**keywords):
    path=Path(original(*positional,**keywords)).absolute()
    if temp not in path.parents:raise RuntimeError("fixture escaped registered temp")
    observed.append(dict(path=str(path),created_unix_ns=time.time_ns(),exists_observed=path.is_dir()))
    return str(path)
def audited(event,values):
    if event=="tempfile.mkdtemp":audit.append(dict(path=str(values[0]),audit_unix_ns=time.time_ns()))
sys.addaudithook(audited);tempfile.mkdtemp=created
initial=P.storage_inventory(root,"before_python_boundaries")
if initial["logical_bytes"]is None or initial["logical_bytes"]+32*1048576+64*1048576>1073741824:raise RuntimeError("boundary fixture budget refused")
started=time.time_ns();modules=args.tests or["test_native_index_proxy","test_storage_diagnostic","test_semantic_perf","test_full_payload"]
log=out/(args.label+".log")
with log.open("w",encoding="utf-8")as handle:
    suite=unittest.defaultTestLoader.loadTestsFromNames(modules)
    result=unittest.TextTestRunner(stream=handle,verbosity=2).run(suite)
for row in observed:row["exists_after_tests"]=Path(row["path"]).exists()
after=identity();final=P.storage_inventory(root,"after_python_boundaries")
record=dict(schema="li31_python_boundary_execution_v1",label=args.label,command=[sys.executable,*sys.argv],
            business_chats=0,native_fixtures=0,real_l3_processes=0,started_unix_ns=started,ended_unix_ns=time.time_ns(),
            environment={key:os.environ[key]for key in("TMPDIR","TEMP","TMP")},actual_gettempdir=tempfile.gettempdir(),
            temporary_directories=observed,tempfile_audit_events=audit,remaining_temp_entries=sorted(p.name for p in temp.iterdir()),
            source_before=before,source_after=after,source_stable=before==after,test_selection=modules,tests_run=result.testsRun,
            failures=len(result.failures),errors=len(result.errors),skipped=len(result.skipped),
            log_path=str(log),log_sha256=digest(log),budget_estimate_delta_bytes=32*1048576,finish_reserve_bytes=64*1048576,
            before_inventory={k:v for k,v in initial.items()if k!="files"},after_inventory={k:v for k,v in final.items()if k!="files"},
            measurement_note="Deliberate link/reparse negative fixtures are not continuously admitted as production trees; before/after whole-root scans and actual fixture creation/cleanup retained. No instantaneous unit-fixture peak claim.")
passed=result.wasSuccessful()and before==after and not any(row["exists_after_tests"]for row in observed)
record["exit_code"]=0 if passed else 1
(out/(args.label+".json")).write_text(json.dumps(record,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
print(json.dumps({key:record[key]for key in("tests_run","failures","errors","skipped","source_stable","exit_code")},separators=(",",":")))
raise SystemExit(record["exit_code"])
