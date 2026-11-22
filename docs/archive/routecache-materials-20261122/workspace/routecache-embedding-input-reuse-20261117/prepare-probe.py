from pathlib import Path
import shutil

root = Path(__file__).resolve().parent
baseline = root.parent / 'routecache-retest-baseline-89594e7-20261117'
source = (baseline / 'minute_probe.py').read_text(encoding='utf-8')
def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)

replace("parser.add_argument('--repo',required=True,type=Path)", "parser.add_argument('--repo',required=True,type=Path)\nparser.add_argument('--arm',required=True,choices=['baseline','candidate'])")
replace("'comparison_arm':'baseline-89594e7-no-tail-race'", "'comparison_arm':args.arm,'embedding_cold_at_window_start':True,'smoke_prompt':'readiness-only: separate embedding input'")
replace('def one(conn,index,started):', 'def one(conn,index,started,prompt=None):')
replace("'content':plan['prompt']", "'content':plan['prompt'] if prompt is None else prompt")
replace('smoke=one(smoke_conn,-1,time.perf_counter());', "smoke=one(smoke_conn,-1,time.perf_counter(),plan['smoke_prompt']);")
(root / 'minute_probe.py').write_text(source, encoding='utf-8')
for name in ['audit_minute.py', 'build.py']:
    shutil.copy2(baseline / name, root / name)
print('Prepared matched cold-embedding C32 probe; simulator capacity and delays unchanged.')
