"""Create a read-only target-plan preview; never authorize or dispatch a cell."""
import hashlib
import json
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve(strict=True)
repo = Path(sys.argv[2]).resolve(strict=True)
out = Path(sys.argv[3])
if not out.is_absolute() or out.exists() or out.parent.resolve() != Path(__file__).resolve().parent:
    raise ValueError('new output must be within this recovery directory')
sys.path.insert(0, str(repo / 'tests/l3-acceptance'))
import extreme_load_stack as stack
import yaml

def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1048576), b''):
            digest.update(block)
    return digest.hexdigest()
def load(path): return json.loads(Path(path).read_bytes())
def bind(path):
    path = Path(path)
    return {'path': str(path), 'sha256': sha(path), 'bytes': path.stat().st_size}

name = 'f1-l1-cov-05-r1-o'
paths = {'protocol':root/'protocol.json', 'identity':root/'main/controller-identity-v1.json',
         'source_manifest':root/'source-manifest.json', 'window':root/'main/finite-windows'/f'{name}.json',
         'policy':root/'main/finite-policy.json', 'observer_budget':root/'main/observer-budget.json',
         'observer_review':root/'c/observer-budget-review.json', 'bindings':root/'frozen-input-bindings.json'}
protocol, identity, manifest, window, policy = (load(paths[k]) for k in ('protocol','identity','source_manifest','window','policy'))
if (window['name'],window['arm'],window['peak_rps'],window['seconds'],window['scenario'],window['seed']) != (name,'O','24',60,'miss',2026110101):
    raise ValueError('window identity changed')
if sha(paths['source_manifest']) != identity['historical_manifest_sha256']:
    raise ValueError('historical identity mismatch')
for rel, record in identity['changes'].items():
    if sha(repo/rel) != record['new_sha256']: raise ValueError('controller identity drift')
for rel, digest in identity['added'].items():
    if sha(repo/rel) != digest: raise ValueError('controller test drift')
workload_path = Path(window['workload_manifest'])
if sha(workload_path) != window['workload_manifest_sha256']: raise ValueError('workload drift')
workload = load(workload_path)
for item in workload['files'].values():
    if sha(item['path']) != item['sha256']: raise ValueError('input drift')
counts = workload['planned_denominators']
if [counts[k] for k in ('source','warmup','formal','formal_NEW','all_business')] != [4,64,1440,1440,1508]:
    raise ValueError('target denominators changed')
v9 = Path(protocol['v9_root'])/'main/pdh901-plan.json'
base = load(v9)
template_path = Path(base['gateway_template']['path'])
if sha(v9) != protocol['v9_plan_sha256'] or sha(template_path) != base['gateway_template']['sha256']:
    raise ValueError('plan or template drift')
collection = 'extreme_' + name.replace('-', '_')
overrides = stack.gateway_overrides(base,'O',protocol['ports'],collection)
rendered = stack.merged(yaml.safe_load(template_path.read_text(encoding='utf-8')), overrides)
canonical = json.dumps(rendered,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
mock_argv = list(base['mock_argv'])
mock_argv[mock_argv.index('-addr')+1] = '127.0.0.1:'+str(protocol['ports']['mock'])
mock_argv[mock_argv.index('-rng-seed')+1] = '2026110101'
sources = {}
for rel in ('internal/cache/semantic.go','internal/cache/semantic_cache_vectors.go',
            'internal/cache/semantic_stage1.go','internal/cache/semantic_profile_priority.go',
            'tests/l3-acceptance/perf_day_sources.py','tests/l3-acceptance/perf_day_stack.py',
            'tests/l3-acceptance/storage_diagnostic.py','tests/l3-acceptance/extreme_load_stack.py'):
    path = (repo/rel).resolve()
    rows = [r for r in manifest['sources'] if Path(r['path']).resolve() == path]
    if len(rows) != 1 or sha(path) != rows[0]['sha256']: raise ValueError('selected frozen source drift: '+rel)
    sources[rel] = rows[0]['sha256']
source_limits = dict(base['source_limits'],max_requests=1508,max_origins=1508,max_pending=1508,
                     max_sources=6032,max_versions=12064,max_events=145024)
capture_limits = dict(base['capture_limits'],max_events=145024)
assets = {name:{'path': item['path'], 'frozen_sha256':item['sha256'],
                'bytes_at_preview':Path(item['path']).stat().st_size,
                'last_modified_ns':Path(item['path']).stat().st_mtime_ns,
                'current_content_rehashed':False} for name,item in base['assets'].items()}
preview = {'schema':'cov05_o_pre_execution_preview_v1','executable':False,'execution_authorized':False,
 'warning':'Read-only preview, not the final plan; pending signed growth model and review, runtime gates and C admission.',
 'name':name,'candidate_id':policy['candidate_id'],'candidate_fingerprint':policy['candidate_fingerprint'],
 'arm':'O','scenario':'miss','rps':24,'seconds':60,'seed':2026110101,'planned_denominators':counts,
 'workload_manifest':bind(workload_path),'workload_files':workload['files'],
 'protocol_bindings':{k:bind(v) for k,v in paths.items()}, 'v9_plan':bind(v9), 'gateway_template':bind(template_path),
 'gateway_effective_config_sha256_canonical_json':hashlib.sha256(canonical).hexdigest(),
 'gateway_effective_config_basis':'pure gateway_overrides and merged, not runtime-generated config',
 'stage1_config':rendered['cache']['l3'].get('stage1'),
 'mock_argv':mock_argv,'collection':collection,'collection_request':base['collection_request'],
 'source_limits':source_limits,'capture_limits':capture_limits,'observer_cap_bytes':load(paths['observer_budget'])['caps_by_seconds']['60'],
 'limits':{'early_bytes':768*1048576,'hard_bytes':1024*1048576,'audit_reserve_bytes':112*1048576,'finish_reserve_bytes':64*1048576},
 'selected_source_hashes':sources,'assets_frozen_identity_not_revalidated':assets,
 'unresolved':{'growth_model':None,'growth_review':None,'signed_admission':None,'actual_plan_sha256':None,'runtime_config_sha256':None},
 'actions':{'service_starts':0,'business_http':0,'load_dispatches':0,'ledger_writes':0,'asset_rehashes':0}}
with out.open('x', encoding='utf-8') as f: json.dump(preview,f,ensure_ascii=False,indent=2,allow_nan=False)
print(json.dumps({'path':str(out),'sha256':sha(out),'executable':False}))
