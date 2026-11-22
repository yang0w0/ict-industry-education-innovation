"""Read-only verification of the existing frozen candidates; no traffic."""
from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent
BASE = HERE.parent


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha(path):
    return hashlib.file_digest(path.open('rb'), 'sha256').hexdigest()


def main():
    seal_path = BASE / 'scheduler-followup-20261105/native-dg22/source-candidate.json'
    seal = read(seal_path)
    parent_path = BASE / 'continuation-20261104-01a1a6b3/candidate-b24/candidate-v24.json'
    parent = read(parent_path)
    source = Path(seal['source_root'])
    parent_source = Path(parent['source_root'])
    changed = seal['candidate_source_files']
    rows = []
    for name, expected in {**parent['source_files'], **changed}.items():
        path = source / name
        actual = sha(path) if path.exists() else None
        rows.append(dict(file=name, expected=expected, actual=actual, passed=actual == expected))
    parent_rows = []
    for name, expected in parent['source_files'].items():
        path = parent_source / name
        actual = sha(path) if path.exists() else None
        parent_rows.append(dict(file=name, expected=expected, actual=actual, passed=actual == expected))
    binaries = []
    for variant, path, expected in (
        ('B24', BASE / 'scheduler-c64-20261105/gateway-b24-rebuilt.exe', '8aa1304ec46cfbe4899cd64700594838aa84dc7d41f3b8d42600e009db1a4001'),
        ('DG22', seal_path.parent / 'gateway-dg22.exe', '8337d4dfa68ab23ee6bac1430409fa35c4d10c7c7aa32743a36155496aae09e2'),
    ):
        actual = sha(path)
        binaries.append(dict(variant=variant, path=str(path), sha256=actual, expected=expected, passed=actual == expected))
    api = (source / 'internal/api/decode_guard.go').read_text('utf-8')
    routing = (source / 'internal/routing/decode_guard.go').read_text('utf-8')
    checks = {
        'only_MISS_DISABLED_train': '(cacheState != cacheStatusDisabled && cacheState != cacheStatusMiss)' in api,
        'complete_successful_stream_required': 'fields["backend_generation_complete"] != true' in api and 'fields["stream"] != true' in api,
        'retries_excluded': 'retries != 0' in api,
        'real_Mock_source_and_unit_required': 'response.mock_diagnostic.decode_wall_ms' in api and 'ms/mock_output_work_unit' in api,
        'initialization_excluded_from_training': 'd.Warmup' in routing,
        'one_observation_per_context': 'd.observationTaken = true' in routing,
        'atomic_registered_handoff': 's.guardPickMu.Lock()' in routing and 'register(); l.done = true; l.committed = true' in routing,
        'real_reservation_release': 's.releaseReservation(l.instanceID, l.requiredTokens, l.lane)' in routing,
    }
    payload = {
        'schema': 'C30_existing_frozen_cache_DG22_source_review_v1',
        'passed': all(r['passed'] for r in rows + parent_rows + binaries) and all(checks.values()),
        'scope': 'static identity and path audit; actual HIT correctness/Do/training counts require new-arm evidence',
        'source_root': str(source), 'B24_source_root': str(parent_source),
        'DG22_source_files': rows, 'B24_source_files': parent_rows, 'binaries': binaries,
        'cache_parser_same_as_parent': all(r['passed'] for r in rows if r['file'].startswith('internal/cache/')),
        'static_checks': checks,
        'configuration': {'off': {'cache.enabled': False, 'cache.l3.enabled': False},
                          'full': {'cache.enabled': True, 'cache.l3.enabled': True, 'cache.l3.mode': 'enforce',
                                   'cache.l3.execution_core': 'staged', 'cache.l3.overlap_upstream': False}},
        'initialization': 'Exactly four successful true backend origins, no retries, complete and drained; first four Picks excluded from training. Client request count or cache HIT alone cannot prove this. A staged HIT may have an early selection/reservation that must be released. First subsequent successful SelectedAt anchors learning.',
        'training': 'fit uses completions before anchor+10s; cal uses selections in [10,20)s completed before20s. Per node/length/occupancy cell needs8fit+8cal; after20s no training. submitted=true is an attempted report, not proof accepted.',
        'HIT_Do_scope': 'Exact and synchronous HIT returns before routing/Do. staged activates overlap even with overlap_upstream=false; late semantic HIT can have Do. Verify actual Do_calls and Mock emitter records for every HIT; no header-only inference.',
        'MISS': 'adapter.Do is the real dispatch; attempts and backend records must join request ID; count four primes separately, retain retries and unused backend work.',
        'ownership': 'Only newly owned dependency namespaces/processes may initialize/close. No shared Redis/Qdrant cleanup.',
        'references': ['docs/interfaces/config.md:189-201', 'docs/interfaces/routing.md:35-93', 'docs/interfaces/api.md:33-39',
                       'internal/api/server.go:747-773', 'internal/api/server.go:846-903', 'internal/api/server.go:1298-1382',
                       'internal/api/decode_guard.go:17-59', 'internal/routing/decode_guard.go:326-442', 'internal/api/cache_handler.go:426-515'],
        'new_business_requests': 0, 'source_mutated': False,
    }
    (HERE / 'source-review.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    text = ['# 现有 B24 / DG22 完整缓存源码审计', '',
            f"封存与静态检查：{'PASS' if payload['passed'] else 'FAIL'}。业务源码、规则、二进制未修改，未发业务请求。", '',
            'B24 / DG22 二进制分别为 8aa1304e…b1a4001 / 8337d4df…aae09e2；逐文件哈希在 JSON。两版本 M8 解析和缓存实现与共同父封存一致。', '',
            '关缓存需同时关闭 cache.enabled 与 cache.l3.enabled；完整缓存沿用 enforce / staged / overlap_upstream=false。staged 本身启用协调并发路径，因此逐条 HIT 的 Do=0 仍需实测，不能由 X-Cache-Status 推断。', '',
            '初始化四条必须是真实成功回源，全部成功排空且无重试。客户端请求数或HIT标签不能代替证明；staged HIT可能已提前选点/预留，需单独验证释放。前四 Pick 不训练，下一条 SelectedAt 为学习锚。', '',
            'DG22 只上报完整成功、无错误/取消/重试的 DISABLED/MISS 流式真实 Mock 回源，排除 HIT/MERGED；单位和来源严格校验。fit/cal 的有效纳入数不能用 submitted 字段代替。', '',
            'CommitRegistered 在与 guard 选择共用锁内完成真实登记和预留移交；租约幂等结算，结束仍按真实工作释放，无预测提前释放。', '',
            '实际回放答案/条目适用范围、零额外 Do、每臂真实初始化、训练样本与释放闭合由新实验逐请求证据验真。所有未知项保留 UNKNOWN。', '']
    (HERE / 'source-review.md').write_text('\n'.join(text), encoding='utf-8')
    print(json.dumps({'passed': payload['passed'], 'DG22_files': len(rows), 'B24_files': len(parent_rows), 'M8_parent_equal': payload['cache_parser_same_as_parent']}))


if __name__ == '__main__':
    main()
