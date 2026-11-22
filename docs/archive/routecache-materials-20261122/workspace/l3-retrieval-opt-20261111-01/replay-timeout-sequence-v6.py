"""One original-order 24400-row diagnostic replay; never qualifies a Gate."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import time

OUT=Path(__file__).resolve().parent
CASE='epoch-v6/timeout-diagnosis/full-sequence'


def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def save(path,value):
    with path.open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',action='store_true');args=parser.parse_args()
    if not args.run:print('PREPARED_ONLY: exactly one diagnostic run; no HTTP');return
    assert not (OUT/CASE).exists(),'never rerun or overwrite the diagnostic sequence'
    import calibrate_v6_warmoff as cal
    import calibrate_v5 as old
    old_rows,_,_,_=old.datasets()
    new_rows,_=cal.fresh_v5_rows(cal.lines(OUT/cal.EXPOSED_V5[0]),cal.lines(OUT/cal.EXPOSED_V5[1]),read(OUT/cal.EXPOSED_V5[2]))
    rows=cal.full_rows(old_rows,new_rows)
    for row in rows:old.validate_row_hashes(row)
    assert [rows[index]['record_id'] for index in (10019,16400,20400)]==[
        '3be31194-0128-5a17-a049-d4a6f46cfad0','d9f77a63-3b11-5c8a-acea-4ebd94679337','d6c5c5e5-176c-5b34-85a4-dcb847538337']
    failed_cfg=read(OUT/'epoch-v6/v6-cal-warmoff-quality/config.json');options=cal.source_role_contracts(cal.FIXED)
    frozen=read(OUT/'epoch-v6/SOURCE-FROZEN.json')
    assert sha(cal.BINARY)==frozen['binary_sha256']=='212c51ec9853343fd34cc3c1df64405a77c3ff3f4617b33f28f8307eb046ca4e'
    deps=read(OUT/'epoch-v6/dependencies-current.json');assert deps['embedding_threads']==deps['rerank_threads']==4 and deps['all_gpu_layers']==0
    import harness as h
    import harness_v6 as v6
    v6.install()
    original_configuration=h.configuration
    assert original_configuration(cal.COLLECTION,readonly=True,**options)==failed_cfg
    assert failed_cfg['metrics']['enabled'] is True
    def observed_configuration(*args,**kwargs):
        cfg=original_configuration(*args,**kwargs)
        cfg.setdefault('metrics',{}).setdefault('latency_phases',{})['enabled']=True
        return cfg
    h.configuration=observed_configuration
    BaseGateway=h.Gateway
    class DiagnosticGateway(BaseGateway):
        def __init__(self,name,cfg,executable=None,diagnostics=False,extra_args=None):
            super().__init__(name,cfg,executable=executable,diagnostics=True,extra_args=extra_args)
    h.Gateway=DiagnosticGateway
    from experiment import run
    from probe_timeout_v6 import log_segments
    logs=sorted(Path(deps['folder']).glob('*.log'));offsets={}
    plan_path=OUT/(CASE+'-PLAN.json')
    save(plan_path,dict(diagnostic_only=True,requests=24400,positives=7600,concurrency=1,run_calls=1,retries=0,
        source_binary_sha256=frozen['binary_sha256'],options=options,original_order_preserved=True,
        observation_only_changes={'MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS':'1','metrics.latency_phases.enabled':True},
        original_failed_config_sha256=sha(OUT/'epoch-v6/v6-cal-warmoff-quality/config.json'),
        no_source_or_GT_or_body_or_parameter_changes=True,future_query_reads=0,Go_commands=0))
    log_segments(logs,offsets,OUT/(CASE+'-providers-before'),tail=True)
    print(json.dumps(dict(state='STARTING_SINGLE_DIAGNOSTIC_REPLAY',requests=len(rows),case=CASE)),flush=True)
    started=time.monotonic();value=None
    try:
        value=run(CASE,cal.COLLECTION,rows,concurrency=1,expected=33000,executable=cal.BINARY,**options)
    finally:
        log_segments(logs,offsets,OUT/(CASE+'-providers-delta'))
    l3=value['cache_after']['semantic_l3']
    save(OUT/(CASE+'-RECEIPT.json'),dict(state='DIAGNOSTIC_SEQUENCE_COMPLETED',qualification=False,requests=len(value['requests']),
        elapsed_seconds=time.monotonic()-started,foreground_failures=l3['failures'],foreground_timeouts=l3['timeouts'],
        run_calls=1,retries=0,original_order_preserved=True,observation_only=True,future_query_reads=0,Go_commands=0))
    print(json.dumps(dict(state='DIAGNOSTIC_SEQUENCE_COMPLETED',case=CASE,requests=len(value['requests']),
        failures=l3['failures'],timeouts=l3['timeouts'],groups=value['groups']['ALL'])),flush=True)


if __name__=='__main__':main()
