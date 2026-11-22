"""Read-only formal binding/preflight and native DG/GD/DG arithmetic.

This entry never launches load, edits the owning ledger, or consumes approval.
The current owner controller must issue a new admitted invocation first.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time
from recompute import stats

ROOT = Path(__file__).resolve().parents[1]
OWNER = ROOT.parent / 'routecache-opt-20261103-01a19fb2'

def read(p):
    return json.loads(p.read_text('utf-8-sig'))

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def prepare(args):
    args.out=args.out.resolve();assert args.out.is_relative_to(ROOT)
    ledger = OWNER / 'load-ledger.jsonl'
    admission = read(ROOT / 'analysis/formal-admission.json')
    args.out.mkdir(parents=True, exist_ok=False)
    selected = args.config.resolve()
    build = args.build.resolve()
    assert selected.is_relative_to(ROOT) and build.is_relative_to(ROOT)
    entry = args.source.resolve() / 'tools/final_acceptance/native_reproduce.py'
    assert entry.is_relative_to(ROOT) and entry.is_file()
    result = dict(status='NO_GO_FOR_FORMAL_EXECUTION', at_unix=time.time(),
        role='Executable offline preparation and evaluation bridge, not an admitted load controller',
        bindings=dict(config=str(selected), config_sha256=digest(selected),
            binary=str(build), binary_sha256=digest(build),
            native_reproducer=str(entry), native_reproducer_sha256=digest(entry),
            ledger=str(ledger), ledger_sha256=digest(ledger)),
        order=['D', 'G', 'G', 'D', 'D', 'G'], concurrency=32,
        dispatch_seconds=600, grace_seconds=120,
        minimum_each_pair=dict(TTFT_P99_reduction=.4, all_request_mean_TPOT_reduction=.3),
        stretch_each_pair=dict(TTFT_P99_reduction=.5, all_request_mean_TPOT_reduction=.4),
        missing=admission['missing'], prior_invocation='R13 failed preflight; one-shot grant consumed',
        commands_are_preparation_only=[
            ['<pinned-AIPerf-python>', str(entry), 'unpack', str(args.out / 'frozen-inputs')],
            ['<pinned-AIPerf-python>', str(entry), 'profile', '--role', 'D', '--url', '<direct-1>',
             '--url', '<direct-2>', '--input', str(args.out / 'frozen-inputs/requests.jsonl'),
             '--out', str(args.out / 'dry-D')],
            ['<pinned-AIPerf-python>', str(entry), 'profile', '--role', 'G', '--url', '<gateway>',
             '--input', str(args.out / 'frozen-inputs/requests.jsonl'), '--out', str(args.out / 'dry-G')]],
        exclusions=['Local cache-off round_robin gateway B is not direct D',
                    'Native profile entry alone does not prove formal resource, health, concurrency or approval gates',
                    'No PPU/Qwen execution without an authorized endpoint'],
        next='Reconcile current resources/budget and local-arm-ledger, bind a new qualified controller and fresh valid authorization; run that controller only after every gate passes')
    (args.out / 'PLAN-NO-GO.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(dict(status=result['status'], output=str(args.out / 'PLAN-NO-GO.json'))))

def native(path):
    with path.open(encoding='utf-8-sig') as f:
        samples = [json.loads(x) for x in f if x.strip()]
    assert samples
    ttft, tpot = [], []
    for x in samples:
        m = x['metrics']
        for k, out in [('time_to_first_token', ttft), ('inter_token_latency', tpot)]:
            assert m[k]['unit'] == 'ms' and m[k]['value'] >= 0
            out.append(m[k]['value'])
    return dict(ttft=stats(ttft), tpot=stats(tpot), ttft_samples=ttft, tpot_samples=tpot,
                path=str(path), sha256=digest(path))

def evaluate(args):
    args.out=args.out.resolve();assert args.out.is_relative_to(ROOT)
    binding = read(args.manifest)
    arms = binding['arms']
    assert [a['role'] for a in arms] == ['D','G','G','D','D','G']
    assert all(a['concurrency']==32 and a['dispatch_seconds']==600 for a in arms)
    assert len({a['binary_sha256'] for a in arms if a['role']=='G'})==1
    assert len({a['config_sha256'] for a in arms if a['role']=='G'})==1
    data = [native(Path(a['native_samples'])) for a in arms]
    pairs = []
    for i, j in [(0,1),(3,2),(4,5)]:
        d,g = data[i],data[j]
        tp = g['ttft']['p99']/d['ttft']['p99']
        it = g['tpot']['mean']/d['tpot']['mean']
        pairs.append(dict(D_index=i,G_index=j,D_P99=d['ttft']['p99'],G_P99=g['ttft']['p99'],
            D_mean_TPOT=d['tpot']['mean'],G_mean_TPOT=g['tpot']['mean'],
            TTFT_reduction_pct=100*(1-tp),TPOT_reduction_pct=100*(1-it),
            minimum=tp<=.6 and it<=.7,stretch=tp<=.5 and it<=.6))
    pooled = {}
    for role in ('D','G'):
        group=[d for a,d in zip(arms,data) if a['role']==role]
        pooled[role]=dict(ttft=stats([x for d in group for x in d['ttft_samples']]),
                          tpot=stats([x for d in group for x in d['tpot_samples']]))
    output=dict(scope='Native metric arithmetic only; formal acceptance also requires current owner gate receipts',
        pairs=pairs,all_pairs_minimum=all(x['minimum'] for x in pairs),
        all_pairs_stretch=all(x['stretch'] for x in pairs),pooled=pooled,
        samples=[{k:v for k,v in d.items() if not k.endswith('_samples')} for d in data],
        manifest_sha256=digest(args.manifest),formal_acceptance='NOT_EVALUATED')
    assert not args.out.exists()
    args.out.write_text(json.dumps(output,indent=2),encoding='utf-8')
    print(json.dumps(dict(output=str(args.out),all_pairs_minimum=output['all_pairs_minimum'])))

ap=argparse.ArgumentParser(description=__doc__)
sub=ap.add_subparsers(dest='action',required=True)
p=sub.add_parser('prepare');p.add_argument('--source',type=Path,required=True);p.add_argument('--build',type=Path,required=True)
p.add_argument('--config',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
p=sub.add_parser('evaluate');p.add_argument('manifest',type=Path);p.add_argument('--out',type=Path,required=True)
args=ap.parse_args()
(prepare if args.action=='prepare' else evaluate)(args)
