"""Small synthetic metric/schema checks; never runtime/source acceptance."""
import copy
from datetime import datetime, timedelta, timezone
from fractions import Fraction
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import time
sys.dont_write_bytecode = True
ROOT = Path(__file__).parent
TOOL = ROOT/'finite-segment-audit.py'
spec = importlib.util.spec_from_file_location('finite_segment', TOOL)
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
checks = []


def check(name, function):
    try:
        ok, error = bool(function()), None
    except Exception as exc:
        ok, error = False, type(exc).__name__ + ': ' + str(exc)
    checks.append(dict(name=name,passed=ok,error=error))


def rejects(function, text=''):
    try:
        function(); return False
    except m.EvidenceGap as exc:
        return text in str(exc)


def fixture(n=100, arm='D', allhit=False):
    per = n*2
    segments = [dict(id=str(k),start=k*30,end=(k+1)*30,planned=per,
                     preregistered_NEW=0 if allhit else n) for k in range(2)]
    trace, rows, indexes = [], [], []
    first = 200000000 if arm=='D' else 80000000
    window = 20000000 if arm=='D' else 10000000
    for k in range(2):
        for j in range(per):
            ident = k*per+j+69; at = k*30000+(j*30000)//per
            kind = 'novel' if not allhit and j%2==0 else 'semantic_rewrite'
            last = first+window*20 if kind=='novel' else first
            trace.append(dict(i=ident,at_ms=at,kind=kind))
            stamp=(datetime(2026,11,1,tzinfo=timezone.utc)+timedelta(milliseconds=at)).isoformat()
            row=dict(trace_index=str(ident),kind=kind,dispatch_granted='true',terminal_class='success',
                     status_code='200',run_id='synthetic',http_started_at='2026-11-01T01:00:00Z',
                     scheduled_at=stamp,response_complete='true',output_units_valid='true',
                     first_content_observed='true',error='',first_content_elapsed_ns=str(first),
                     last_content_elapsed_ns=str(last),dispatch_lag_ns='5000000',
                     total_elapsed_ns=str(last+1000000),completion_tokens='21',
                     client_tpot_state='valid' if kind=='novel' else 'not_applicable')
            rows.append(row)
            indexes.append(dict(trace_index=ident,run_id='synthetic',response_status=200,
                                terminal_class='success',completion_tokens=21,
                                first_content_elapsed_ns=first,last_content_elapsed_ns=last,
                                response_complete=True,output_units_valid=True))
    return trace, rows, indexes, segments


def metrics(data): return m.segment_metrics(*data,60)


d, o = metrics(fixture()), metrics(fixture(arm='O'))
check('exact_threshold_math',lambda:m.comparison(d['0'],o['0'],100)['TTFT_improvement']==Fraction(3,5)
      and m.comparison(d['0'],o['0'],100)['NEW_improvement']==Fraction(1,2))
check('planned_AtMS_not_actual_HTTP_partition',lambda:d['0']['planned']==d['1']['planned']==200)
check('planned_to_first_includes_lag',lambda:d['0']['planned_to_first_ms']['full_population_p99']==205)
check('actual_nearest_rank',lambda:d['0']['NEW_window_ms_per_Mock_workunit']['planned_population_p99_rank']==99
      and d['0']['TTFT_ms']['planned_population_p99_rank']==198)
tiny=[dict(i=1,at_ms=0,kind='novel'),dict(i=2,at_ms=30000,kind='novel')]
segs=[dict(id='a',start=0,end=30,planned=1,preregistered_NEW=1),dict(id='b',start=30,end=60,planned=1,preregistered_NEW=1)]
check('halfopen_segment_boundary',lambda:m.planned_partition(tiny,segs,60)=={1:'a',2:'b'})
for tier,minimum in [('L1',100),('L2',100),('L3',300)]:
    belowD,belowO=metrics(fixture(minimum-1)),metrics(fixture(minimum-1,'O'))
    goodD,goodO=metrics(fixture(minimum)),metrics(fixture(minimum,'O'))
    check(tier+'_below_minimum',lambda D=belowD,O=belowO,n=minimum:m.comparison(D['0'],O['0'],n)['state']=='insufficient_samples')
    check(tier+'_at_minimum',lambda D=goodD,O=goodO,n=minimum:m.comparison(D['0'],O['0'],n)['point_estimate_targets_met'] is True)
failed=fixture(arm='O');failed[1][0].update(terminal_class='error',status_code='503',response_complete='false')
failed[2][0].update(terminal_class='error',response_status=503);fr=metrics(failed)
check('503_full_denominator',lambda:fr['0']['planned']==200 and fr['0']['failures']==1 and fr['0']['complete_success']==199
      and fr['0']['TTFT_ms']['full_population_p99'] is None)
check('failed_population_no_ratio',lambda:m.comparison(d['0'],fr['0'],100)['TTFT_improvement'] is None)
check('failure_stays_in_original_segment',lambda:fr['1']['failures']==0 and fr['0']['failure_categories']['rejected_503']==1)
un=fixture(arm='O');un[1][0].update(dispatch_granted='false',http_started_at='',terminal_class='not_dispatched',status_code='0');un[2].pop(0);ur=metrics(un)
check('undispatched_not_dropped',lambda:ur['0']['planned']==200 and ur['0']['failures']==1
      and ur['0']['failure_categories']['undispatched']==1 and ur['0']['NEW_window_ms_per_Mock_workunit']['missing']==1)
dup=fixture();dup[1].append(copy.deepcopy(dup[1][0]));check('duplicate_csv_rejected',lambda:rejects(lambda:metrics(dup)))
mi=fixture();mi[2].pop(0);check('missing_success_index_rejected',lambda:rejects(lambda:metrics(mi)))
naD,naO=metrics(fixture(allhit=True)),metrics(fixture(arm='O',allhit=True))
check('allHIT_NEW_NA_never_zero',lambda:m.comparison(naD['0'],naO['0'],100)['state']=='NEW_not_applicable'
      and m.comparison(naD['0'],naO['0'],100)['NEW_improvement'] is None)
bad=fixture();bad[1][0]['completion_tokens']='1';bad[2][0]['completion_tokens']=1
check('NEW_units_one_rejected',lambda:rejects(lambda:metrics(bad)))
wrong=copy.deepcopy(segs);wrong[0]['planned']=2
check('preregistered_segment_population_required',lambda:rejects(lambda:m.planned_partition(tiny,wrong,60)))


class MissingCoverage:
    def document(self, reference):
        name=reference['path']; arm=name[0]
        if name.endswith('plan'): return dict(arm=arm,run_id=arm)
        return dict(schema='extreme_load_independent_audit_v1',experiment_valid=True,
                    auditor_sha256=m.TRUSTED_AUDITOR,arm=arm,run_id=arm,plan_sha256=arm*64,
                    source_ledger=dict(valid=True),runtime_gates=dict(closed=True),
                    native_sources=dict(valid=True),phases=dict(formal=dict(raw_sha256='a'*64)))
    def bytes(self,*args): raise RuntimeError('CSV/index must not be opened before original SHA coverage')


pair=dict(tier='L1',seconds=60,**{a:dict(audit=dict(path=a+'audit',sha256='a'*64),
                                      plan=dict(path=a+'plan',sha256=a*64)) for a in ('D','O')})
check('missing_original_CSV_index_SHA_gaps_before_read',lambda:rejects(lambda:m.derive(pair,MissingCoverage()),'csv_sha256 coverage'))
report=dict(schema='finite_segment_small_fixture_validation_v1',passed=all(x['passed'] for x in checks),
            checks=checks,tool_sha256=hashlib.sha256(TOOL.read_bytes()).hexdigest(),
            synthetic_only=True,actual_dynamic_runtime_qualification=False,
            business_HTTP=0,services_started=0,business_raw_decompressions=0,created_unix_ns=time.time_ns())
output=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'finite-segment-audit-selftest-result.json'
with output.open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps(dict(passed=report['passed'],checks=len(checks),failures=[x for x in checks if not x['passed']],tool_sha256=report['tool_sha256'])))
raise SystemExit(0 if report['passed'] else 1)
