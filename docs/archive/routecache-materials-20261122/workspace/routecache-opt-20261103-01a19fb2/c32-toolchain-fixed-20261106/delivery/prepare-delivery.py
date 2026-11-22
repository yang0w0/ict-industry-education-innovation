"""Publish a small allowlisted review package; never stages, commits or pushes."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

PACKAGE = 'deliverables/routecache-c32-toolchain-fixed-20261106'
SOURCE_FILES = (
    'observer/rc_native_end_observer/__init__.py',
    'observer/rc_native_end_observer/observer.py',
    'observer/rc_native_end_observer/plugins.yaml',
    'observer/rc_native_end_observer-0.1.dist-info/METADATA',
    'observer/rc_native_end_observer-0.1.dist-info/entry_points.txt',
    'observer/identity_shim/sitecustomize.py',
    'observer/fixed_service_identity.py',
    'observer/test_native_end_observer.py',
    'observer/test_long_observer.py',
    'observer/validate.py',
    'runner-src/run.py',
    'runner-src/build_runner.py',
    'runner-src/reference-parent-supervisor.txt',
    'runner-src/archive_closed.py',
    'runner-src/io_magic.py',
    'runner-src/lifecycle.py',
    'runner-src/prepare_resource.py',
    'runner-src/test_archive.py',
    'runner-src/test_lifecycle.py',
    'runner-src/test_identity_environment.py',
    'runner-src/test-offline.py',
    'reporting/report.py',
    'reporting/hit_provenance.py',
    'reporting/display_native.py',
    'reporting/test_offline.py',
    'reporting/README.md',
)
REVIEW_FILES = (
    'observer/manifest.json',
    'observer/offline-validation.json',
    'runner-src/offline-validation.json',
    'runner-src/identity-environment-validation.json',
    'runner-src/plan.json',
    'runner-src/resource-admission.json',
    'reporting/offline-validation.json',
    'reporting/source-bindings.json',
    'reporting/forecast-audit-original-first.json',
    'reporting/forecast-audit.json',
    'offline-suite-receipt.json',
    'toolchain-fixes-patch-index.json',
    'stock-preparation.json',
)
FINAL_FILES = (
    'RESULT.md', 'resource-summary.json', 'budget-receipt.json',
    'cleanup-verification.json', 'old-evidence-after-verification.json',
    'stock-final.json', 'evidence-index.json', 'toolchain-fixes.patch',
    'reporting/results/acceptance-result.json',
    'reporting/results/all-native-metrics.json',
    'reporting/results/all-native-metrics.csv',
    'reporting/results/arm-01.json', 'reporting/results/arm-02.json',
    'reporting/results/complete-metrics.html',
    'reporting/results/native-metric-index.json',
    'reporting/results/REPORT.md', 'reporting/results/SUMMARY.json',
)
REPOSITORIES = (
    ('yang', 'https://github.com/yang0w0/ict-industry-education-innovation.git',
     'noooow'),
    ('ch15', 'https://github.com/ch15-55/ai-semantic-cache-gateway.git', 'main'),
)
MAX_FILE = 2 * 1024 ** 2
MAX_PACKAGE = 8 * 1024 ** 2


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(repo, *args):
    return subprocess.run(['git', '-C', str(repo), *args], check=True,
                          capture_output=True, text=True, encoding='utf-8').stdout.strip()


def checked_relative(name):
    path = Path(name.replace('\\', '/'))
    if path.is_absolute() or '..' in path.parts or ':' in str(path):
        raise ValueError('Only explicit relative package paths are accepted')
    return path.as_posix()


def portable_text(text, suite):
    # Replace known prefixes first, preserving logical experiment dependencies.
    for path, label in ((suite, '<suite>'), (suite.parent, '<experiment-root>')):
        for value in (str(path), str(path).replace('\\', '/')):
            text = re.sub(re.escape(value), lambda _: label, text, flags=re.I)
    # External binaries/venvs are deliberately represented by basename only.
    def external(match):
        value = match.group(0).replace('\\', '/').rstrip('/')
        return '<external-asset>/' + value.rsplit('/', 1)[-1]
    text = re.sub(r'(?i)\b[A-Z]:[\\/][^;\r\n\"<>\']+', external, text)
    return text


def review_value(value, suite):
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            published_key = portable_text(str(key), suite)
            sensitive = str(key).lower().replace('-', '_') in (
                'api_key', 'authorization', 'x_api_key', 'access_token',
                'refresh_token', 'client_secret')
            result[published_key] = '<redacted>' if sensitive else review_value(item, suite)
        return result
    if isinstance(value, list):
        result = [review_value(item, suite) for item in value]
        for index, item in enumerate(result[:-1]):
            if item in ('--api-key', '--authorization', '--access-token'):
                result[index + 1] = '<redacted>'
        return result
    if isinstance(value, str):
        return portable_text(value, suite)
    return value


def reviewed(raw, source, suite):
    text = raw.decode('utf-8-sig')
    if source.suffix == '.json':
        return (json.dumps(review_value(json.loads(text), suite), ensure_ascii=False,
                           indent=2, allow_nan=False) + '\n').encode('utf-8')
    return portable_text(text, suite).encode('utf-8')


README = '''# C32 长测工具修复交付 · 2026-11-06

| 指标 | 直连 D | 网关 G | G 相对 D |
| --- | ---: | ---: | ---: |
| TTFT P99，ms | 990.860688 | 499.496855 | 降49.59% |
| 全请求平均 TPOT，ms/Mock工作单位 | 21.378967 | 13.056022 | 降38.93% |
| 成功 RPS | 19.615442 | 33.298011 | 升69.75% |
| TTFT P50，ms | 245.786000 | 320.528350 | 升30.41%，退化 |
| TPOT P50，ms/Mock工作单位 | 12.333480 | 13.607784 | 升10.33%，退化 |

工具修复及本次完整性验收通过，本次40%/30%目标达到；中位数退化完整保留。
共31835条请求（D11807/G20028），请求错误、超时、取消、观测器失败均为0。
G有3746次正确HIT且实际零回源、16282次MISS。全窗口SSE循环结束边界精确峰值均为32；
原生effective_concurrency最大值均为33，两种边界原值分别保留。
完整定义、分组、逐分钟趋势及限制见[最终报告](RESULT.md)。

本包保存新的辅助观测器、生命周期控制、压缩读取、闭合归档和离线报告工具，
并保留对应离线检查及源文件 SHA。网关调度、Mock、缓存阈值与响应行为未在此修复中调整。
仓库默认基线继续为 B24；本轮 G 使用既有 DG22＋P 实验身份，不自动晋升生产基线。

固定协议：D 为 AIPerf 原生双 URL round_robin 直连；G 为完整缓存网关。
两臂各发压 600 秒、C32、4 workers、2 processors、48000 请求上限，使用同序输入。
统一预算为启动180秒、原生发压/宽限/导出780秒、清理预留330秒、
总生命周期1290秒，每臂预记账1300秒，一组D/G合计2600秒。
观测器保持原 SSE 消费循环结束边界，每个处理进程独立允许48000条，
单行1024字节、字节上限49152000、最多2个writer，状态和registry另有有界预留。

`manifest.json` 核对本包内容，`verify-package.py` 只做 SHA 验证。
`source_sha256` 对应原始实验文件，`published_sha256` 对应此交付视图；
JSON和说明中的机器路径替换为逻辑实验引用，凭据字段脱敏。
这些发布视图不授权发压，也不是可以直接派发的现场身份清单。
代码快照保持原字节，依赖单独保留的原实验根、原生 AIPerf0.13.0 环境、
冻结二进制及输入；本包不含原始请求日志、模型、可执行文件和完整历史依赖。

发布状态以manifest中的`publication_state`为准。
旧长测的G辅助结束标记缺3713条、完整验收失败和全窗口精确并发UNKNOWN结论保留。
`reporting/forecast-audit-original-first.json`保留首次库存预测未获准入的记录；
`reporting/forecast-audit.json`和`runner-src/resource-admission.json`记录随后按实际600秒证据、
修复后的资源上限及完整固定库存进行的预测与准入，不改写原阻断。
单组新D/G仅说明本次固定Mock条件，不能证明跨轮稳定、真实模型性能或其他并发结果。
guard实际改派逐分钟711、22、之后全0，后段不支持预测回退，没有调整规则或自动重跑。
累计计费61562/86400秒，保护14640秒、独立C64预留1000秒保留，未预留余额9198秒。

```sh
python -B deliverables/routecache-c32-toolchain-fixed-20261106/verify-package.py
```
'''

VERIFIER = '''"""Verify only this published package; no services or benchmark runs."""
from pathlib import Path
import hashlib
import json
import re
from urllib.parse import unquote, urlsplit

root = Path(__file__).resolve().parent
manifest = json.loads((root / 'manifest.json').read_text('utf-8'))
for name, entry in manifest['files'].items():
    path = root / name
    raw = path.read_bytes().replace(b'\\r\\n', b'\\n')
    if hashlib.sha256(raw).hexdigest() != entry['canonical_lf_sha256']:
        raise SystemExit('SHA256 mismatch: ' + name)
    if path.suffix.lower() == '.md':
        for target in re.findall(r'(?<!!)\\[[^\\]]+\\]\\(([^)]+)\\)', raw.decode('utf-8')):
            target = target.strip('<>')
            if urlsplit(target).scheme or target.startswith('#'):
                continue
            linked = (path.parent / unquote(target.split('#', 1)[0])).resolve()
            if not linked.is_relative_to(root) or not linked.exists():
                raise SystemExit('Broken package link: ' + name + ' -> ' + target)
print('OK: %d published files; %s' % (len(manifest['files']), manifest['publication_state']))
'''


def prepare(args):
    suite = Path(args.suite).resolve(strict=True)
    if suite.name != 'c32-toolchain-fixed-20261106':
        raise ValueError('Only the new owned suite can be published')
    selected = [(name, name, False) for name in SOURCE_FILES]
    selected += [(name, name, True) for name in REVIEW_FILES]
    if args.final:
        selected += [(name, name, True) for name in FINAL_FILES]
        # Retain the already prepared review alias; the report links root paths.
        selected.append(('toolchain-fixes.patch', 'evidence/toolchain-fixes.patch', True))
    for spec in args.include:
        source, sep, target = spec.partition('=')
        source = checked_relative(source)
        target = checked_relative(target if sep else 'evidence/' + Path(source).name.lower())
        if Path(source).suffix.lower() not in ('.json', '.csv', '.md', '.html', '.patch', '.txt'):
            raise ValueError('Only explicit compact final summaries can be added')
        if any(part in ('offline-regression', 'raw', 'artifacts') for part in Path(source).parts):
            raise ValueError('Raw or historical regression artifacts are not publishable')
        selected.append((source, target, True))
    if args.final and not any(target == 'RESULT.md' for _, target, _ in selected):
        raise ValueError('Final delivery requires the report at its original relative path')
    outputs, records, source_hashes = {}, {}, {}
    for source_name, target_name, transform in selected:
        source = (suite / source_name).resolve(strict=True)
        if not source.is_relative_to(suite) or source.is_symlink():
            raise ValueError('Source must belong to the new suite')
        raw = source.read_bytes()
        if len(raw) > MAX_FILE:
            raise ValueError('Package file exceeds compact-delivery limit: ' + source_name)
        published = reviewed(raw, source, suite) if transform else raw
        if re.search(rb'(?:ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{24,})', published):
            raise ValueError('Potential credential found; package was not written')
        if target_name in outputs:
            raise ValueError('Duplicate package target: ' + target_name)
        outputs[target_name] = published
        source_hashes[source] = sha(raw)
        records[target_name] = {'source': '<suite>/' + source_name,
                                'source_sha256': sha(raw),
                                'source_bytes': len(raw),
                                'published_sha256': sha(published),
                                'published_bytes': len(published),
                                'canonical_lf_sha256': sha(published.replace(b'\r\n', b'\n')),
                                'review_view_transformed': published != raw}
    for name, text in (('README.md', README), ('verify-package.py', VERIFIER)):
        raw = text.encode('utf-8')
        outputs[name] = raw
        records[name] = {'published_sha256': sha(raw), 'published_bytes': len(raw),
                         'canonical_lf_sha256': sha(raw)}
    if sum(map(len, outputs.values())) > MAX_PACKAGE:
        raise ValueError('Compact package limit exceeded')
    for source, expected in source_hashes.items():
        if sha(source.read_bytes()) != expected:
            raise RuntimeError('Source changed during packaging; rerun when stable')
    manifest = {'schema': 'C32_compact_review_delivery_v1',
                'publication_state': 'final_evidence_attached' if args.final else 'awaiting_final_evidence',
                'gateway_baseline': 'B24 retained; DG22+P remains experimental',
                'raw_data_included': False, 'machine_paths_are_logical_references': True,
                'live_dispatch_manifest': False, 'files': records}
    outputs['manifest.json'] = (json.dumps(manifest, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    receipts = []
    for key, expected_remote, branch in REPOSITORIES:
        repo = Path(getattr(args, key + '_repo')).resolve(strict=True)
        if git(repo, 'remote', 'get-url', 'origin') != expected_remote:
            raise RuntimeError('Unexpected delivery remote')
        status = git(repo, 'status', '--porcelain=v1', '--untracked-files=all')
        for line in status.splitlines():
            if not line[3:].replace('\\', '/').startswith(PACKAGE + '/'):
                raise RuntimeError('Unrelated change in delivery clone; preserve it')
        remote_head = git(repo, 'ls-remote', 'origin', 'refs/heads/' + branch).split()[0]
        if remote_head != git(repo, 'rev-parse', 'HEAD'):
            raise RuntimeError('Remote moved or delivery clone is not at its verified base')
        target = repo / PACKAGE
        if target.exists():
            previous = json.loads((target / 'manifest.json').read_text('utf-8'))
            owned = set(previous['files']) | {'manifest.json'}
            actual = {p.relative_to(target).as_posix() for p in target.rglob('*') if p.is_file()}
            if actual - owned:
                raise RuntimeError('Unowned files exist in package directory')
        for name, raw in outputs.items():
            path = target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        subprocess.run(['python', '-B', str(target / 'verify-package.py')], check=True)
        receipts.append({'repository': expected_remote, 'target_branch': branch,
                         'base_commit': remote_head, 'files': len(outputs),
                         'bytes': sum(map(len, outputs.values())),
                         'manifest_sha256': sha(outputs['manifest.json']),
                         'committed': False, 'pushed': False})
    receipt = suite / 'delivery/package-receipt.json'
    receipt.write_text(json.dumps({'packages': receipts, 'state': manifest['publication_state']},
                                 ensure_ascii=False, indent=2) + '\n', 'utf-8')
    print(json.dumps({'state': manifest['publication_state'], 'packages': len(receipts),
                      'files_per_package': len(outputs), 'new_load_seconds': 0}))


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--suite', required=True)
    cli.add_argument('--yang-repo', required=True)
    cli.add_argument('--ch15-repo', required=True)
    cli.add_argument('--include', action='append', default=[])
    cli.add_argument('--final', action='store_true')
    prepare(cli.parse_args())
