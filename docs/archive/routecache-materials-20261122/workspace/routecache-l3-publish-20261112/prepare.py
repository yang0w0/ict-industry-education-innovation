import hashlib
import json
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SOURCE = ROOT / 'routecache-final-engineering-20261106'
EVIDENCE = ROOT / 'l3-hit30-20261112-01'
RUN = ROOT / 'l3-retrieval-opt-20261111-01' / 'aiperf-hit30-c64-20261112-01'
qualified = json.loads((EVIDENCE / 'QUALIFIED.json').read_text(encoding='utf-8'))
focus = json.loads((RUN / 'focus.json').read_text(encoding='utf-8'))
assert qualified['all_checks_pass'] and focus['goal_target_reached']


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(repo, *args):
    return subprocess.run(['git', '-C', str(repo), *args], capture_output=True, check=True).stdout


contracts = {'api', 'backend', 'cache', 'collector', 'config', 'estimate', 'gateway',
             'mock-backend', 'prefix', 'ratelimit', 'registry', 'routing'}


def selected(name):
    return (name.startswith(('cmd/', 'internal/', 'services/', 'config/'))
            or name in {'go.mod', 'go.sum'}
            or name in {'docs/interfaces/' + n + '.md' for n in contracts})


report = '''# L3 semantic reuse verification — 2026-11-12

The current executable sources include the previously qualified security fixes,
AST task proofs and optional semantic review integration, plus the record-style
task proof repairs. Complete proofs retain parameter roles and output requirements;
recognized contradictions remain rejected even when followed by unknown wording.
The review mode defaults to shadow; explicit enforce mode retains the existing
score, answer-competition, context, TTL, version, cancellation and Reset fences.

## Frozen Mock result

One current candidate arm: native AIPerf 0.13.0, concurrency 64, dispatch 60 seconds,
grace 120 seconds, four Mock backends. The original full workload bytes and labels,
33,000-vector bank, score threshold 0.7 and margin 0.06 were retained.
The dispatched original prefix contains 1,133 REPEAT and 1,133 NEW requests.
REPEAT means a different wording of the same task, parameters and output requirements.

| Measurement | Result |
| --- | ---: |
| Correct L3 HIT / all dispatched REPEAT | **772 / 1,133 = 68.14%** |
| Correct L3 HIT / all dispatched requests | **772 / 2,266 = 34.07%** |
| Main HTTP errors / wrong reuse / NEW reuse | **0 / 0 / 0** |
| Auxiliary errors / actual judge calls | **0 / 0** |
| Native request throughput | 36.413 requests/s |
| All-request TTFT mean / P95 / P99 | 276.244 / 557.951 / 671.584 ms |
| All-request E2E mean / P95 / P99 | 1715.075 / 3582.444 / 3702.425 ms |
| Correct-HIT E2E mean / P95 / P99 | 96.111 / 171.216 / 257.770 ms |
| Origin-only decode wall time / Mock work unit, mean | 18.166 ms |

All 772 HIT answers match their frozen exact gold answers. Raw SSE, native records,
semantic L3 hits and semantic-hit outcome counters reconcile. Full typed proofs use
the original L3 path without a judge call; the scripted E/D/U judge policy was unchanged.
The remaining three task families (conditional negation, intervals and tiered cost)
recorded no HIT in this run. This is finite exposed-pool evidence, not arbitrary-language
accuracy, a new holdout or real semantic-model/PPU performance.

## Historical comparison, not a new matched acceptance

The previous same-configuration no-L3 Mock baseline is a historical reference.
The current round did not rerun it; the completed closed-loop prefixes differ in length.

| Metric | Historical baseline → current | Change |
| --- | ---: | ---: |
| TTFT mean | 572.760 → 276.244 ms | 51.77% lower |
| TTFT P99 | 1064.078 → 671.584 ms | 36.89% lower |
| E2E P99 | 5570.195 → 3702.425 ms | 33.53% lower |
| All-request average TPOT, Mock work units, HIT replay counted as zero | 22.445 → 11.977 ms | 46.64% lower |
| Origin-only average TPOT, Mock work units | 22.445 → 18.166 ms | 19.07% lower |
| Native request throughput | 19.073 → 36.413 requests/s | 90.91% higher |

The all-request TPOT is the origin-only work-unit mean multiplied by the origin
request count divided by all requests. Replay contributes zero; it does not measure
real model generation speed. Native all-request receive ITL is separately
21.211 → 11.329 ms (46.59% lower), and must not be silently substituted for work-unit TPOT.
Relative to the previous L3-enforce gateway rather than the no-L3 baseline,
TTFT P99 increased 6.10%, E2E P99 fell 2.36%, and request throughput rose 49.01%.
These historical differences are not a causal estimate of this repair.

The project targets are a 40% reduction in TTFT P99 and a 30% reduction in all-request
mean TPOT against a contemporaneous direct baseline. This historical comparison is
3.11 percentage points short on TTFT P99; it cannot establish formal acceptance.

## Validation and identity

The original full Go tests, build, vet and structure checks passed. The first race run
exposed a TTL test fixture expiring before review (no data race); that failure is retained.
Only the test timing changed afterward, then the full directed AST/Reuse ordinary
and race checks passed; production code and gateway binary remained identical.
Eleven HTTP black-box cases passed, including ten actual staged streaming cases
and a legacy streaming-shadow case, E/D/U review behavior, and forced-E hard negatives.
Offline proof coverage is 1,400/2,000 positives; 1,000 same-number adversarial negatives
had no proved signature collision with the checked positive/reference anchors.
Proof coverage is not a network HIT measurement.

Six arm processes and four dependencies closed without force. Final owned PIDs and
fixed listener ports were absent. Both raw runs and initial failures remain in the
local sealed evidence; raw logs, model/database files, executables and machine-specific
runner configurations are excluded from this source publication.
See [published executable-source identity](l3-semantic-hit-20261112/source-identity.json)
for LF-normalized source hashes and original evidence-manifest digests. Existing
deployment scripts, native benchmark tools and their contracts are retained from
each repository's latest main branch.
'''

core_names = [name for name in sorted(qualified['source_sha256']) if selected(name)]
source_identity = {
    'scope': 'Qualified cmd/internal/services/config source files and owning contracts; existing unrelated deployment/tooling files retained.',
    'hash_policy': 'sha256 of LF-normalized source bytes, matching Git text storage',
    'source_files': {name: sha((SOURCE / name).read_bytes().replace(b'\r\n', b'\n')) for name in core_names},
    'tested_gateway_sha256': qualified['binary_sha256'],
    'qualification_manifest_sha256': sha((EVIDENCE / 'QUALIFIED.json').read_bytes()),
    'local_delivery_seal_sha256': sha((EVIDENCE / 'delivery-sha256.json').read_bytes()),
    'local_run_seal_sha256': sha((RUN / 'delivery-sha256.json').read_bytes()),
    'local_evidence_ids': [EVIDENCE.name, RUN.name],
    'bank_fingerprint': json.loads((RUN / 'bank-before.json').read_text(encoding='utf-8')),
    'correct_l3_hits': focus['correct_l3_hits'],
    'repeat_requests': focus['repeat'],
    'all_requests': focus['dispatched'],
    'formal_matched_acceptance': False,
}

for label in ['ch15', 'yang']:
    preflight = json.loads((HERE / (label + '-preflight.json')).read_text(encoding='utf-8'))
    repo = Path(preflight['repo'])
    assert git(repo, 'rev-parse', 'HEAD').decode().strip() == preflight['head']
    assert not git(repo, 'status', '--porcelain')
    copied = []
    for row in preflight['differences']:
        name = row['path']
        if selected(name):
            data = (SOURCE / name).read_bytes()
            assert sha(data) == qualified['source_sha256'][name], name
            target = repo / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            copied.append(name)
    report_name = 'docs/experiments/l3-semantic-hit-20261112.md'
    identity_name = 'docs/experiments/l3-semantic-hit-20261112/source-identity.json'
    (repo / report_name).parent.mkdir(parents=True, exist_ok=True)
    (repo / report_name).write_text(report, encoding='utf-8')
    (repo / identity_name).parent.mkdir(parents=True, exist_ok=True)
    (repo / identity_name).write_text(json.dumps(source_identity, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    readme = repo / 'README.md'
    original = readme.read_text(encoding='utf-8')
    lines = original.splitlines(keepends=True)
    lines.insert(1, '\n> 2026-11-12: executable sources include the qualified L3 semantic proof/reuse repairs. '
                 '[Current Mock verification and limits](docs/experiments/l3-semantic-hit-20261112.md): '
                 '68.14% of REPEAT / 34.07% of all requests are correct L3 HITs; '
                 'this is not contemporaneous formal performance acceptance. Older results below retain their historical scope.\n')
    readme.write_text(''.join(lines), encoding='utf-8')
    changed = sorted(copied + [report_name, identity_name, 'README.md'])
    assert all((repo / name).read_bytes().replace(b'\r\n', b'\n') == (SOURCE / name).read_bytes().replace(b'\r\n', b'\n') for name in core_names)
    result = {'repo': str(repo), 'base_head': preflight['head'], 'files_to_stage': changed,
              'qualified_file_count_verified': len(core_names),
              'files_sha256': {name: sha((repo / name).read_bytes().replace(b'\r\n', b'\n')) for name in changed}}
    (HERE / (label + '-prepared.json')).write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'repo': label, 'changed': len(changed), 'qualified_files_verified': len(core_names)}))
