"""Compare the sealed original joint selector with the cold candidate disabled."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OLD = ROOT / 'routecache-joint4030-local-20261118'
SEALED = ROOT / 'routecache-joint4030-offline-20261118'
DIAG = ROOT / 'routecache-c64-opening-20261118'

def load(path):
    return json.loads(path.read_bytes())

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def lines(path):
    return [json.loads(s) for s in path.read_bytes().splitlines()]

def inputs():
    s=(DIAG/'opening_test.go').read_text(encoding='utf8').replace('//go:build c64diagnostic','//go:build historicalcontrol').replace('"maps"','')
    i=s.index('var expectedMap map[string]string')
    j=s.index('guards :=',i)
    s=s[:i]+s[j:]
    s=s.replace(' || (mapped && len(guards.SharedGPU) != 4)','')
    s=s.replace('before, after, probe := sched.C64OpeningPreferences(d)', 'before, after, probe := v.ID, v.ID, d.Strategy=="first_token_stale_probe" || d.Strategy=="first_token_cold_probe"')
    s=s.replace('newStats.SharedGPUAlternatives - old.SharedGPUAlternatives','0')
    return s.replace('TestC64OpeningDiagnostic','TestHistoricalControlTrace').replace('[]string{"original", "mapped"}','[]string{"original"}')

def main():
    input_hash=load(OLD/'build-receipt.json')['binary_sha256']
    assert sha(OLD/'gateway-candidate')==input_hash
    orig_manifest=load(OLD/'source-manifest.json')['files']
    yaml_cfg=yaml.safe_load((SEALED/'validation-enforce.yaml').read_bytes())
    yaml_cfg['routing']['first_token_joint'].pop('shared_gpu')
    assert yaml_cfg['routing']['first_token_joint']=={'mode':'enforce'}
    with tempfile.TemporaryDirectory(dir=HERE) as td:
        lab=Path(td)
        old=lab/'historical';old.mkdir()
        with tarfile.open(HERE/'base.tar') as archive: archive.extractall(old,filter='data')
        with tarfile.open(OLD/'source-delta.tar.gz') as archive:
            for member in archive.getmembers():
                if not member.isfile() or member.name in ('source-manifest.json','tracked-changes.patch'):continue
                name=member.name.removeprefix('source/')
                assert name in orig_manifest
                p=old/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(archive.extractfile(member).read())
                assert sha(p)==orig_manifest[name]
        fixture=lab/'fixture.go';fixture.write_text(inputs(),encoding='utf8')
        control_cfg=lab/'cfg.yaml';control_cfg.write_text(yaml.safe_dump(yaml_cfg,sort_keys=False),encoding='utf8')
        env=dict(os.environ,GOWORK='off',GOPROXY='off',GOTOOLCHAIN='go1.27.4',GOFLAGS='',OPENING_CONFIG=str(control_cfg),OPENING_INPUT=str(OLD/'inputs/main.jsonl'))
        traces=[]
        for name,tree in [('historical',old),('candidate_off',HERE/'src')]:
            overlay=lab/(name+'-overlay.json')
            overlay.write_text(json.dumps({'Replace':{str(tree/'cmd/gateway/historical_control_test.go'):str(fixture)}}),encoding='utf8')
            out=lab/(name+'.jsonl')
            subprocess.run(['go','test','-count=1','-overlay',str(overlay),'-tags=historicalcontrol','-run','^TestHistoricalControlTrace$','./cmd/gateway'],env=dict(env,OPENING_TRACE=str(out)),cwd=tree,check=True)
            traces.append(lines(out))
        assert len(traces[0])==len(traces[1])==320 and traces[0]==traces[1]
        ref=[r for r in lines(DIAG/'picks.jsonl') if not r['mapped']]
        assert all(all(row[k]==base[k] for k in row) for row,base in zip(traces[0],ref,strict=True))
        trace_hash=hashlib.sha256(json.dumps(traces[0],sort_keys=True).encode()).hexdigest()
        hand=(HERE/'handoff-tests.log').read_text(encoding='utf-8-sig')
        assert all('--- PASS: '+k+' ' in hand for k in ('TestColdGPUConcurrentHandoff','TestColdGPUPacksEitherSibling'))
        receipt=dict(original_binary_sha256=input_hash,original_source_manifest_sha256=sha(OLD/'source-manifest.json'),candidate_binary_sha256=sha(HERE/'gateway-cold-gpu'),control_config={'mode':'enforce','shared_gpu':'absent','cold_gpu_groups':'absent'},matched_picks=320,scenarios=sorted({r['scenario'] for r in traces[0]}),matched_fields=sorted(traces[0][0]),trace_sha256=trace_hash,historical_public_schema_difference='new joint diagnostic aggregate counter shared_gpu_alternatives and new optional config fields; unchanged existing counters/actual picks/scores/leases in tested controls',reserve_commit_offered=256,reserve_commit_repeats=12,native_slots_reusable=128,above_native_capacity_temporarily_declined=True,dynamic_sibling_reverse_test='passed',scope='local synthetic synchronized workload; no latency or four-level real-model gate is inferred')
        (HERE/'control-equivalence.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf8')
        print('Historical actual picks match:',len(traces[0]),trace_hash)
if __name__=='__main__':main()
