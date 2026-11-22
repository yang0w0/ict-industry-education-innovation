"""New report adapter; preserves old frozen report, adds actual HIT evidence."""
from pathlib import Path
from collections import Counter
import importlib.util
import json
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
TASK = HERE.parent
BASE = TASK.parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


core = load('_same_native_report', BASE/'dg22-cache-c30-20261105/reporting/report.py')
verifier = load('_actual_HIT_provenance', TASK/'review/verify-hit-provenance.py')
core.HERE, core.TASK = HERE, TASK
original_guard = core.guard_report
ACTIVE_PLAN = None


def provenance(gate, detail, cost, out):
    hits = [r for r in detail if r['cache_status'] == 'HIT']
    if not hits:
        return {'HIT_count':0,'UNKNOWN':0,'incorrect':0,'verified_correct':0,'all_Do_zero':True,
                'all_answer_provenance_correct':True,'scope':'no actual HIT in this arm; no factual truth claim'}
    index = int(out.name.split('-')[-1])
    campaign = Path(ACTIVE_PLAN['campaign_root'])
    try:
        evidence = verifier.verify_arm(campaign,out.parent,campaign/'data/requests.jsonl',index,out/'HIT-audit')
        records = list(core.lines(out/f'HIT-audit/arm-{index:02d}-HIT-provenance.jsonl.gz'))
        ids = {r['request_id'] for r in records}
        expected = {r['response_request_id'] for r in hits}
        if len(records) != len(hits) or ids != expected:
            raise ValueError('HIT verifier population differs from native whole population')
        counts = evidence['counts']
        core.jsonl(out/'HIT-provenance.jsonl.gz',records)
        return {'HIT_count':len(hits),'UNKNOWN':counts.get('UNKNOWN',0),
                'incorrect':counts.get('INCORRECT_OR_PROTOCOL_FAILURE',0),
                'verified_correct':counts.get('SAFE_REPLAY',0),
                'all_Do_zero':all(r['Do_zero'] for r in records),
                'all_answer_provenance_correct':evidence['all_HIT_replay_provenance_correct'],
                'full_evidence':str(out/'HIT-audit'),
                'fact_answer_truth':'UNKNOWN',
                'scope':'all actual synthetic HITs: equivalent reviewed question/scope, exact content, genuine preceding source and real read at use. Not counterfactual prearrival availability or factual-model accuracy.'}
    except (FileNotFoundError,KeyError,ValueError,AssertionError) as error:
        unknown = [{'request_id':r['response_request_id'],'verdict':'UNKNOWN','reason':repr(error)} for r in hits]
        core.jsonl(out/'HIT-provenance.jsonl.gz',unknown)
        return {'HIT_count':len(hits),'UNKNOWN':len(hits),'incorrect':0,'verified_correct':0,
                'all_Do_zero':all(r.get('Do_calls') == 0 for r in cost['requests'] if r['request_id'] in {h['response_request_id'] for h in hits}),
                'all_answer_provenance_correct':None,'reason':repr(error),'fact_answer_truth':'UNKNOWN'}


def guard_report(logs, detail, variant, cost, out):
    value = original_guard(logs,detail,variant,cost,out)
    rows = list(core.lines(out/'decode-guard-context.jsonl.gz'))
    anchors = sorted({r['guard'].get('AnchorAt') for r in rows if isinstance(r.get('guard'),dict)
                      and r['guard'].get('AnchorAt') and not r['guard']['AnchorAt'].startswith('0001-')})
    cells = {}
    for row in rows:
        ctx = row.get('guard')
        if not isinstance(ctx,dict) or ctx.get('phase') != 'evaluation':
            continue
        def band(length, bounds):
            return next((i for i,bound in enumerate(bounds) if length <= bound),len(bounds))
        prompt, output = ctx.get('PromptTokens'), ctx.get('ExpectedOutput')
        if type(prompt) is not int or type(output) is not int:
            continue
        for n in ctx.get('nodes',[]):
            key = (n.get('instance_id'),band(prompt,[128,512,2048,8192]),band(output,[128,256,1024]),n.get('occupancy_band'))
            record = cells.setdefault(key,{'instance_id':key[0],'prompt_band':key[1],'output_band':key[2],
                                            'occupancy_band':key[3],'FitSamples':0,'CalibrationSamples':0,'witnesses':0})
            for field in ('FitSamples','CalibrationSamples'):
                if type(n.get(field)) is int:
                    record[field] = max(record[field],n[field])
            record['witnesses'] += 1
    value.update(anchor_at=anchors[0] if len(anchors) == 1 else None,observed_anchor_values=anchors,
                 visible_cells=list(cells.values()),
                 witnessed_fit_samples_lower_bound=sum(r['FitSamples'] for r in cells.values()),
                 witnessed_calibration_samples_lower_bound=sum(r['CalibrationSamples'] for r in cells.values()),
                 accepted_fit_observations=None,accepted_calibration_observations=None,
                 accepted_samples_scope='UNKNOWN exact global count: frozen gateway has no HTTP/metrics DecodeGuardSnapshot exposure. Node cell counts are directly logged lower bounds; submitted is callback attempt, not accepted. Initialization excluded.',
                 frozen_gateway_snapshot_HTTP_or_metrics_exposed=False)
    core.save(out/'decode-guard-summary.json',value)
    return value


core.provenance = provenance
core.guard_report = guard_report


if __name__ == '__main__':
    if '--plan' not in sys.argv:
        sys.argv += ['--plan',str(TASK/'runner/plan.json')]
    ACTIVE_PLAN = core.read(Path(sys.argv[sys.argv.index('--plan')+1]))
    core.main()
