"""Seal all attempts, incremental source delta and final resource closure."""
import difflib
import importlib.util
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(BASE))
import psutil
from helpers import save, sha, utc
from report import read

spec = importlib.util.spec_from_file_location('_queue_seal_runtime', HERE / 'run-forward-admitted-v3.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.run.verify_frozen()
receipt = read(HERE / 'frozen-result.json')
parent = read(BASE / 'continuation-20261104-01a1a6b3/candidate-b24/candidate-v24.json')
old_source = Path(parent['source_root'])
source = module.module.module.original.SOURCE
assert all(sha(old_source / name) == digest for name, digest in parent['source_files'].items())
names = ('internal/cache/semantic.go', 'internal/cache/semantic_stage1.go',
         'internal/cache/semantic_observation.go', 'internal/cache/semantic_metadata_proof.go',
         'internal/cache/semantic_stage1_target_test.go', 'docs/interfaces/cache.md')
diff = []
for name in names:
    before = (old_source / name).read_text('utf-8').splitlines(keepends=True) if name in parent['source_files'] else []
    after = (source / name).read_text('utf-8').splitlines(keepends=True)
    diff.extend(difflib.unified_diff(before, after, fromfile='a/' + name if before else '/dev/null', tofile='b/' + name))
(HERE / 'B24-to-B25.patch').write_text(''.join(diff), encoding='utf-8', newline='\n')
attempts = []
for experiment in ('q25/a01', 'q25/a02', 'q25/a03', 'q25r2/a03', 'q25r2/a04', 'q25f3/a01', 'q25f3/a02', 'q25f2/a01'):
    root = BASE / experiment
    batch = root / 'batches/c064-gateway'
    paths = {'protocol': root / 'protocol.json', 'result': root / 'result.json', 'admission': root / 'admission.json',
             'CLI': batch / 'launch.json', 'window': batch / 'window.json', 'resources': batch / 'resources.jsonl',
             'native_JSON': batch / 'artifacts/profile_export_aiperf.json',
             'native_CSV': batch / 'artifacts/profile_export_aiperf.csv',
             'raw_requests': batch / 'artifacts/profile_export_raw.jsonl.gz',
             'HTTP_trace_gz': batch / 'artifacts/profile_export.jsonl.gz',
             'partial_HTTP_trace': batch / 'artifacts/profile_export.jsonl'}
    attempts.append({'experiment': experiment, 'load_precharged_seconds': 0 if experiment == 'q25f2/a01' else 250,
        'valid_performance': experiment not in ('q25/a03', 'q25f2/a01'),
        'paths': {k: {'path': str(p), 'sha256': sha(p)} if p.exists() else None for k, p in paths.items()},
        'missing_export_semantics': 'None means unavailable, never a zero metric; partial/denied attempts are not performance arms'})
save(HERE / 'attempt-index.json', attempts)
alive = []
for experiment in ('q25/a01', 'q25/a02', 'q25/a03', 'q25r2/a03', 'q25r2/a04', 'q25f3/a01', 'q25f3/a02'):
    closed = read(BASE / experiment / 'c064/nt/role-closed.json')
    assert closed['closed'] and not closed.get('surviving_owned_pids') and not closed.get('error')
    for identity in closed['processes']:
        try:
            p = psutil.Process(identity['pid'])
            if abs(p.create_time() - identity['create_time']) < .001 and p.is_running():
                alive.append(identity)
        except psutil.NoSuchProcess:
            pass
assert alive == []
inventory = module.run.inventory(module.run.frozen_roots(BASE / 'constraints-audit.json'))
assert inventory['errors'] == [] and inventory['gate_bytes'] < 24 * 1024**3
save(HERE / 'post-close-resources.json', {'at_utc': utc(), 'surviving_owned_producers': alive,
     'inventory': inventory, 'available_memory_bytes': psutil.virtual_memory().available,
     'free_disk_bytes': psutil.disk_usage(BASE.anchor).free,
     'dispatch_owner': read(BASE / 'dispatch-owner.json'), 'original_B24_46_sources_still_match': True,
     'MC_and_other_apps_intervened': False})
note = '''
## 执行偏差与证据保留

q25/a03在约45.19秒因Qdrant压实删除payload_index临时六位.log文件触发库存默认拒绝，不是资源阈值越界；半臂不用于性能比较，250秒不退。修订只允许扫描前见证的正规临时文件消失、所有父目录身份不变时在原三次/45秒边界内完整重扫；不接受不完整库存。反序与补正序一致启用，首组结果仍单列保留。原生日志、阶段采样、指标导出与网关输入配置未改。

q25f2/a01在发压前因库存加预测超24GiB早停门被拒绝，新增计费0；纠正继承的四臂预测为实际两臂，并仅归档此前五个已闭合臂的两类校验JSON。原文件SHA、独占句柄与gzip回解校验、恢复映射完整；阈值不变，原始AIPerf导出不变。[归档恢复映射](previous-closed-JSON-restore-map.json)。

[全部尝试索引](attempt-index.json)包含失败/拒绝的真实CLI、时间、原始文件与缺测；[最终资源闭合](post-close-resources.json)核实七次发压的归属生产者均已退出、原B24的46份封存源码仍一致。完整编译Go源码与缓存契约快照共343份见candidate-source.zip；相对B24的唯一机制六文件补丁见[B24-to-B25.patch](B24-to-B25.patch)。这些候选代码只封存在隔离工作树供审查，未并入当前B24。
'''
with (HERE / 'RESULT.md').open('a', encoding='utf-8') as f:
    f.write(note)
save(HERE / 'publication-manifest.json', {'at_utc': utc(), 'retained': 'B24', 'candidate_retained': False,
    'files': {str(HERE / name): sha(HERE / name) for name in ('RESULT.md', 'frozen-result.json', 'CURRENT.json',
        'attempt-index.json', 'post-close-resources.json', 'B24-to-B25.patch', 'candidate-source.zip',
        'complete-metrics.html', 'evidence-index.json', 'SUMMARY.json', 'mechanism-evidence.json')}})
print({'all_attempts': len(attempts), 'active_owned_producers': 0,
       'global_inventory_bytes': inventory['gate_bytes'], 'retained': 'B24',
       'incremental_candidate_files': len(names), 'unreserved_seconds': receipt['unreserved_remaining_seconds']})
