"""Run the final sealed reserve, then the two authorized one-minute AIPerf arms."""
import argparse
import importlib.util
import json
import subprocess
import sys
import time
import harness as h

def invoke(name,command,allowed=(0,)):
    logfile=h.OUT/'epoch-v5'/(name+'.log');record=h.OUT/'epoch-v5'/(name+'.json')
    assert not record.exists()
    with logfile.open('xb') as stream:
        start=time.monotonic();result=subprocess.run(command,cwd=h.OUT,stdout=stream,stderr=subprocess.STDOUT)
    receipt=dict(command=command,exit_code=result.returncode,seconds=time.monotonic()-start)
    with record.open('x',encoding='utf-8') as stream:json.dump(receipt,stream,indent=2)
    if result.returncode not in allowed:raise RuntimeError(f'{name} failed; inspect retained log')
    return receipt

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',action='store_true');args=parser.parse_args()
    if not args.run:
        print('PREPARED_ONLY; no future inputs or HTTP read');return
    prefix='final-v5';selection='epoch-v5/selected-profile-operating.json';gate='epoch-v5/CALIBRATION-GATE-OPERATING.json'
    command=[sys.executable,'validate_v5.py','--binary','bin/candidate-v5-gateway.exe',
        '--source-freeze','epoch-v5/SOURCE-FROZEN.json','--source-inventory','epoch-v5/source-after.json',
        '--source-root',str(h.ROOT),'--selection',selection,'--gate',gate,'--reserve-dir','fresh-v5',
        '--proof','fresh-v5/semantic-proof.json','--collection','opt_n11000_v4_hnsw32',
        '--parameter-lock','epoch-v5/EVALUATION-INPUT-LOCK.json',
        '--bank-points','opt_n11000_v4_hnsw32-points.json','--bank-manifest','opt_n11000_v4_hnsw32-import-audit.json',
        '--bank-origin-manifest','opt_n11000_v4-import-audit.json','--audit-manifest','fresh-v5/audit-manifest.json',
        '--layout-selection','v4-33k/selection.json','--protocol','epoch-v5/PROTOCOL.json',
        '--runtime-helper','harness_v5.py','--integrity-reader','integrity_reader_v5.py','--prefix',prefix,
        '--bank-anchors','corpus-10k-expanded/anchors.jsonl','--bank-anchors','fresh-v4/anchors.jsonl',
        '--reserve-manifest','fresh-v5/reserve-manifest.json','--run']
    phases=[]
    try:
        phases.append(invoke('final-preflight',command+['--preflight-only']))
        phases.append(invoke('final-validation',command+['--resume'],(0,2)))
        summary=json.loads((h.OUT/(prefix+'-summary.json')).read_text(encoding='utf-8'))
        assert summary['safety_qualified'],'independent safety failed; no acceptance or benchmark retuning'
        phases.append(invoke('final-aiperf',[sys.executable,'aiperf_v5.py','--selection',selection,
            '--collection','opt_n11000_v4_hnsw32','--positive-queries',prefix+'-positive-queries.jsonl',
            '--output','aiperf-final-v5-01','--run']))
        spec=importlib.util.spec_from_file_location('frozen_v5_validator',h.OUT/'validate_v5.py')
        validator=importlib.util.module_from_spec(spec);spec.loader.exec_module(validator)
        import integrity_reader_v5 as reader
        after=validator.fingerprint(reader.scroll('opt_n11000_v4_hnsw32',with_vector=True,base_url=h.Q,expected_count=33000))
        before=summary['bank_before'];assert before==after
        h.save(h.OUT/'epoch-v5/post-aiperf-bank-fingerprint.json',dict(before=before,after=after,unchanged=True))
        assert not (h.OUT/'epoch-v5/FINAL-RESULT.json').exists()
        h.save(h.OUT/'epoch-v5/FINAL-RESULT.json',dict(validation_prefix=prefix,selection=selection,gate=gate,
            aiperf_output='aiperf-final-v5-01',phases=phases,all_requested_phases_complete=True,
            strict_validation_target_reached=summary['target_reached']))
    finally:h.save(h.OUT/'epoch-v5/final-measurement-phases.json',dict(phases=phases))

if __name__=='__main__':main()
