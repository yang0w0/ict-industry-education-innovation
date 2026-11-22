"""Reuse full native tables; preserve guard context without old lottery claims."""
from pathlib import Path
import gzip
import json
import importlib.util
from decimal import Decimal
import sys
import types

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
BASE = HERE.parent.parent
OLD = BASE/'scheduler-c64-20261105-infra2/report.py'


def load_tables_module():
    source = OLD.read_text('utf-8')
    old = 'BASE=HERE.parent'
    assert source.count(old) == 1
    source = source.replace(old, 'BASE=HERE.parent.parent')
    source = source.replace("ORDER=('B24','S1','S1','B24')", "ORDER=('B24','DG22','DG22','B24')")
    source = source.replace('B24 vs S1', 'B24 vs DG22').replace('B24/S1', 'B24/DG22').replace('B24 / S1', 'B24 / DG22')
    begin = source.index("    prior=Path(plan['prior_failed_activation'])")
    end = source.index("    save(HERE/'SUMMARY.json',summary)", begin)
    source = source[:begin]+"    summary['task_charge_seconds']=summary['round_charge_seconds']\n"+source[end:]
    module = types.ModuleType('_dg22_full_native_report')
    module.__file__ = str(HERE/'report.py')
    exec(compile(source, str(HERE/'report.py')+'::same-native-populations', 'exec'), module.__dict__)
    return module


def export_guard_context(module):
    plan = module.read(HERE/'plan.json')
    campaign = Path(plan['campaign_root'])
    for index in range(1, 5):
        target = HERE/f'arm-{index:02d}'
        if not target.exists():
            continue
        request_index = target/'requests.csv'
        import csv
        with request_index.open(encoding='utf-8-sig', newline='') as f:
            ids = {r['response_request_id'] for r in csv.DictReader(f)}
        output = target/'decode-guard-context.jsonl.gz'
        if output.exists():
            raise FileExistsError('Retain existing guard exports; no silent overwrite')
        seen = set()
        clock_rows = []
        with gzip.open(output, 'xt', encoding='utf-8') as f:
            for row in module.lines(campaign/f'a{index:02d}/batches/c064-gateway/native/gateway.stdout.log'):
                rid = row.get('request_id')
                if row.get('msg') != 'request' or rid not in ids:
                    continue
                seen.add(rid)
                value = {'request_id': rid, 'backend_id': row.get('backend_id'),
                         'handler_enter_unix_ns': row.get('handler_enter_unix_ns'),
                         'gateway_decision_started_elapsed_ms': row.get('gateway_decision_started_elapsed_ms'),
                         'gateway_decision_completed_elapsed_ms': row.get('gateway_decision_completed_elapsed_ms'),
                         'guard': {k: v for k, v in row.items() if k.startswith('decode_guard')},
                         'original_route_evidence': row.get('route_decision_evidence'),
                         'lottery_limit': 'Original S1 lottery support concerns guard.original only; final guard choice is not that lottery draw.'}
                f.write(json.dumps(value, ensure_ascii=False)+'\n')
                entered = row.get('handler_enter_unix_ns')
                begin = row.get('gateway_decision_started_elapsed_ms')
                end = row.get('gateway_decision_completed_elapsed_ms')
                if type(entered) is not int or type(begin) not in (int,float) or type(end) not in (int,float):
                    raise RuntimeError('Actual decision clock missing; retain raw data for offline repair')
                clock_rows.append({'request_id':rid, 'chosen':row.get('backend_id'),
                                   'decision_ns':entered+int(Decimal(str(end))*1000000),
                                   'decision_start_ns':entered+int(Decimal(str(begin))*1000000),
                                   'decision_uncertainty_ns':1000})
        assert seen == ids, 'Incomplete per-request guard/route correlation'
        spec = importlib.util.spec_from_file_location('_dg22_clock_concentration', HERE.parent/'guard-screen.py')
        clock = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(clock)
        summary = clock.concentration(clock_rows, 'chosen', min(r['decision_ns'] for r in clock_rows))
        summary['scope'] = 'Actual observed final node sequence, timestamp order ambiguity retained. No weighted-lottery probability claim for guard final choice.'
        module.save(target/'actual-dispatch-concentration.json', summary)


if __name__ == '__main__':
    module = load_tables_module()
    module.main()
    export_guard_context(module)
