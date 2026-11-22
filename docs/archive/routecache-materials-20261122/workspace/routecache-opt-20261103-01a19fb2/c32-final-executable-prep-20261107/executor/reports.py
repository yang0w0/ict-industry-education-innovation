"""Fail-closed all-phase report. Missing metrics stay NOT_RUN, never zero wins."""
import argparse
import csv
import json
import math
import re
from pathlib import Path, PureWindowsPath

from core import read, require, sha

ORDER = ["c32-p1-d", "c32-p1-g", "c32-p2-g", "c32-p2-d", "c32-p3-d", "c32-p3-g", "c64-d", "c64-g"]
PAIRS = [("c32-p1-d", "c32-p1-g"), ("c32-p2-d", "c32-p2-g"), ("c32-p3-d", "c32-p3-g"), ("c64-d", "c64-g")]
METRICS = [(family + "." + stat, True) for family in ("ttft_ms", "tpot_ms_per_mock_unit") for stat in ("mean", "p50", "p95", "p99")]
METRICS += [("success_rps", False), ("output_mock_units_per_second", False)]
TERMINAL = {"success", "error", "timeout", "cancelled", "not_dispatched"}


def field(value, name):
    for key in name.split("."):
        if not isinstance(value, dict) or key not in value:
            return None
        value = value[key]
    return value


def validate_passing_phase(phase, value):
    """Integrity claims cannot substitute for their complete observations."""
    require(value.get('native_protocol_pass') is True and value.get('remaining_gates')==[], 'Passing phase still has native/integrity gates: '+phase)
    for metric,_ in METRICS:
        number=field(value,metric)
        require(type(number) in (int,float) and math.isfinite(number) and number>=0,'Missing/nonfinite metric '+phase+': '+metric)
    for family in ('ttft_ms','tpot_ms_per_mock_unit'):
        require(value[family]['p50']<=value[family]['p95']<=value[family]['p99'],'Percentile order invalid: '+phase)
    denominators=value.get('denominators')
    require(isinstance(denominators,dict) and set(denominators)==TERMINAL,'All five request terminal denominators required: '+phase)
    require(all(type(n) is int and n>=0 for n in denominators.values()),'Invalid request denominator: '+phase)
    count=value.get('all_rows')
    require(type(count) is int and count>0 and count==sum(denominators.values()),'Full request denominator sum mismatch: '+phase)
    require(value.get('dispatched')==count-denominators['not_dispatched'],'Dispatched request denominator mismatch: '+phase)
    require(denominators['success']==count and all(denominators[k]==0 for k in TERMINAL-{'success'}),'Unexpected request failure/cancel/timeout/not-dispatched: '+phase)
    duration=60 if phase.startswith('c64') else 600
    require(value.get('native_duration_seconds')==duration,'Wrong full native issue duration: '+phase)
    require(math.isclose(value['success_rps'],count/duration,rel_tol=1e-9,abs_tol=1e-12),'Success RPS does not use the full native denominator: '+phase)
    require(value.get('peak_concurrency')==(64 if phase.startswith('c64') else 32),'Actual peak concurrency missing/wrong: '+phase)
    require(value.get('initialization_inference_count')==4,'Four separately accounted initialization calls missing: '+phase)
    refs=value.get('source_receipts')
    require(isinstance(refs,list) and refs and all(isinstance(r,dict) and isinstance(r.get('path'),str) and isinstance(r.get('sha256'),str) and re.fullmatch('[0-9a-f]{64}',r['sha256']) for r in refs),'Passing phase has no complete source receipt identities: '+phase)
    return True


def validate_closing_source(phase, value, closing, native_summary, source_documents):
    """Pure identity link to the separately read/hash-checked host closure."""
    require(value.get('phase_id')==phase and isinstance(value.get('session_nonce'),str) and re.fullmatch('[0-9a-f]{32}',value['session_nonce']), 'Passing summary lacks exact phase/session identity: '+phase)
    ref=value.get('closing_receipt')
    require(isinstance(ref,dict) and ref in value.get('source_receipts',[]),'Host closure is absent from source identity chain: '+phase)
    require(isinstance(closing,dict) and closing.get('phase_id')==phase and closing.get('session_nonce')==value['session_nonce'],'Actual host closure belongs to another phase/session: '+phase)
    require(closing.get('state')=='PASS' and all(closing.get(k) is True for k in ('all_owned_closed','worker_exited','stdio_released')),'Host actual closure remains incomplete: '+phase)
    native_ref=closing.get('native_summary_receipt')
    require(isinstance(native_ref,dict) and native_ref in value['source_receipts'],'Host closure has no linked native summary source: '+phase)
    require(isinstance(native_summary,dict) and native_summary.get('integrity_pass') is True,'Actual linked native summary did not pass: '+phase)
    validate_passing_phase(phase,native_summary)
    keys=[metric for metric,_ in METRICS]+['all_rows','dispatched','denominators','native_duration_seconds','peak_concurrency','initialization_inference_count','native_protocol_pass','remaining_gates']
    require(all(field(value,key)==field(native_summary,key) for key in keys),'Reported metrics/denominators differ from actual linked native summary: '+phase)
    bindings=closing.get('native_source_bindings')
    originals=[{'path':ref['path'],'sha256':ref['sha256']} for ref in native_summary['source_receipts']]
    require(isinstance(bindings,list) and 0<len(bindings)==len(originals)<=6,'All native original sources require bounded witnesses: '+phase)
    require([row.get('inner') for row in bindings]==originals,'Native original source binding order/population differs: '+phase)
    require(len({(r['path'],r['sha256']) for r in originals})==len(originals),'Duplicate native original source binding: '+phase)
    for index,row in enumerate(bindings):
        inner=row['inner'];witness_ref=row.get('witness')
        require(isinstance(witness_ref,dict) and {'path':witness_ref.get('path'),'sha256':witness_ref.get('sha256')} in value['source_receipts'] and witness_ref.get('index')==index,'Native source witness is absent or index differs: '+phase)
        bundle=(source_documents or {}).get(witness_ref['path'])
        require(isinstance(bundle,dict) and bundle.get('phase_id')==phase and bundle.get('session_nonce')==value['session_nonce'] and bundle.get('state')=='PASS' and isinstance(bundle.get('witnesses'),list) and len(bundle['witnesses'])==len(originals),'Native witness bundle is incomplete or belongs to another phase/session: '+phase)
        witness=bundle['witnesses'][index]
        require(isinstance(witness,dict) and witness.get('phase_id')==phase and witness.get('session_nonce')==value['session_nonce'],'Native witness belongs to another phase/session: '+phase)
        require(witness.get('state')=='PASS' and witness.get('inner')==inner and witness.get('observed_sha256')==inner['sha256'] and witness.get('after_all_business_closed') is True and witness.get('before_detach') is True,'Original source was not actually hash-witnessed after business closure and before detach: '+phase)
        require(('outer' in row)+('container_binding' in row)==1,'Native source needs exactly one outer/container binding: '+phase)
        if 'outer' in row:
            outer=row['outer']
            require(isinstance(outer,dict) and outer in value['source_receipts'] and outer.get('sha256')==inner['sha256'],'External native source bytes are unbound: '+phase)
            continue
        ref=row['container_binding']
        require(isinstance(ref,dict) and ref.get('kind') in ('data','report'),'Native container kind is unbound: '+phase)
        require({'path':ref.get('path'),'sha256':ref.get('sha256')} in value['source_receipts'],'Native container receipt missing from outer identity chain: '+phase)
        container=(source_documents or {}).get(ref['path'])
        require(isinstance(container,dict) and container.get('phase_id')==phase and container.get('session_nonce')==value['session_nonce'] and container.get('kind')==ref['kind'],'Native container belongs to another phase/session/kind: '+phase)
        require(container.get('detached') is True and container.get('backing_retained') is True and PureWindowsPath(container.get('backing_path','')).is_absolute() and PureWindowsPath(container['backing_path']).suffix.lower()=='.vhd','Native backing is not actually detached and retained: '+phase)
        parts=[part.casefold() for part in PureWindowsPath(inner['path']).parts]
        require(PureWindowsPath(container['backing_path']).name==phase+'-'+ref['kind']+'.vhd' and any(parts[i]==phase and parts[i+1]==ref['kind'] for i in range(len(parts)-1)),'Inner source belongs to another phase/container: '+phase)
        before=container.get('identity_before_detach');after=container.get('identity_after_detach')
        require(isinstance(before,dict) and before==after,'Native fixed backing identity changed at detach: '+phase)
        file_id=before.get('file_id');footer=before.get('fixed_footer',{})
        require(isinstance(file_id,list) and len(file_id)==2 and type(file_id[0]) is int and isinstance(file_id[1],str) and re.fullmatch('[0-9a-f]{32}',file_id[1]),'Native backing FileID is missing: '+phase)
        require(type(before.get('eof_bytes')) is int and type(before.get('allocation_bytes')) is int and before['allocation_bytes']>=before['eof_bytes']>512 and footer.get('disk_type')==2 and footer.get('current_size')==before['eof_bytes']-512 and re.fullmatch('[0-9a-f]{32}',footer.get('unique_id_hex','')) and re.fullmatch('[0-9a-f]{64}',footer.get('footer_sha256','')),'Native fixed backing geometry/footer is missing: '+phase)
    return True


def report(phase_results, closing_sources=None, native_sources=None, source_documents=None):
    require(set(phase_results).issubset(ORDER), "Unexpected phase results")
    phase_results={phase:value for phase,value in phase_results.items() if value is not None}
    for phase,value in phase_results.items():
        require(isinstance(value,dict),'Phase result must be an object or missing: '+phase)
        if value.get('integrity_pass') is True:
            validate_passing_phase(phase,value)
            validate_closing_source(phase,value,(closing_sources or {}).get(phase),(native_sources or {}).get(phase),source_documents)
    rows, pairs = [], []
    for d, g in PAIRS:
        baseline, gateway = phase_results.get(d), phase_results.get(g)
        complete = bool(baseline and gateway and baseline.get("integrity_pass") is True and gateway.get("integrity_pass") is True)
        numbers = {}
        for metric, lower_better in METRICS:
            bv, gv = field(baseline, metric), field(gateway, metric)
            improvement = ((bv - gv) if lower_better else (gv - bv)) / bv * 100 if complete and type(bv) in (int,float) and bv > 0 and type(gv) in (int,float) else None
            rows.append(dict(pair=d+"/"+g, metric=metric, baseline=bv, gateway=gv, improvement_percent=improvement, state="EVALUATED" if improvement is not None else "NOT_EVALUATED"))
            numbers[metric] = improvement
        target = None if not complete or any(numbers[k] is None for k in ("ttft_ms.p99", "tpot_ms_per_mock_unit.mean")) else numbers["ttft_ms.p99"] >= 40 and numbers["tpot_ms_per_mock_unit.mean"] >= 30
        pairs.append({"D": d, "G": g, "integrity": "PASS" if complete else "NOT_EVALUATED",
                      "numeric_40_30": "NOT_EVALUATED" if target is None else "PASS" if target else "FAIL",
                      "numeric_is_release_gate": not d.startswith("c64"),
                      "all_native_denominators_D": baseline.get("denominators") if baseline else None,
                      "all_native_denominators_G": gateway.get("denominators") if gateway else None})
    c32_pass = all(p["integrity"] == "PASS" and p["numeric_40_30"] == "PASS" for p in pairs[:3])
    c64_pass = pairs[3]["integrity"] == "PASS"
    return {"state": "PERFORMANCE_SERIES_PASS_ONLY" if c32_pass and c64_pass else "NOT_ACCEPTED",
            "project_complete": False, "pairs": pairs, "metrics": rows,
            "phase_results": {p: phase_results.get(p) or {"state":"NOT_RUN"} for p in ORDER},
            "limitations": ["C64 is a 60-second capacity/runtime/integrity test", "Three independent Mock pairs do not prove arbitrary cross-run stability", "TPOT includes HIT single-frame zeros in ms/Mock work unit; not real generation speed"]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--inputs',type=Path)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    inputs=read(a.inputs) if a.inputs else {}
    closing_sources={};native_sources={};source_documents={};metadata_bytes=0
    def read_metadata(ref):
        nonlocal metadata_bytes
        size=Path(ref['path']).stat().st_size
        require(size<=256*1024,'Single report metadata record exceeds256KiB')
        metadata_bytes+=size
        require(metadata_bytes<=8*1024**2,'Report metadata records exceed8MiB')
        return read(ref['path'])
    # Accepted inputs must identify exact source receipts; no merging attempts.
    for phase,v in inputs.items():
        require(phase in ORDER, 'Unregistered phase')
        if v is None:continue
        if v.get('integrity_pass') is True:
            refs=v.get('source_receipts',[])
            require(refs, 'Passing metrics have no source evidence')
            for ref in refs:
                require(sha(ref['path'])==ref['sha256'],'Source receipt drift')
            closing=v.get('closing_receipt')
            require(isinstance(closing,dict) and closing in refs,'Passing phase has no hash-checked host closure')
            closing_sources[phase]=read_metadata(closing)
            native_ref=closing_sources[phase].get('native_summary_receipt')
            require(isinstance(native_ref,dict) and native_ref in refs,'Host closure has no hash-checked native summary source')
            native_sources[phase]=read_metadata(native_ref)
            for row in closing_sources[phase].get('native_source_bindings',[]):
                for key in ('witness','container_binding'):
                    if key not in row:continue
                    ref=row[key]
                    require({'path':ref.get('path'),'sha256':ref.get('sha256')} in refs,'Native metadata is not in the hash-checked outer chain')
                    if ref['path'] not in source_documents:source_documents[ref['path']]=read_metadata(ref)
    value=report(inputs,closing_sources,native_sources,source_documents)
    a.out.mkdir(parents=True,exist_ok=False)
    (a.out/'report.json').write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
    with (a.out/'metrics.csv').open('x',newline='',encoding='utf8') as f:
        writer=csv.DictWriter(f,fieldnames=['pair','metric','baseline','gateway','improvement_percent','state']);writer.writeheader();writer.writerows(value['metrics'])
    print(value['state'])


if __name__=='__main__':main()
