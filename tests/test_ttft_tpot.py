#!/usr/bin/env python3
"""
TTFT & TPOT 性能测试脚本
测试网关的 Time To First Token 和 Time Per Output Token 性能
"""

import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path
from datetime import datetime

# 项目根从脚本自身位置推导，不依赖当前工作目录，也不写死本机盘符。
ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / 'bin'
OUT = Path(os.environ.get('MAAS_GATEWAY_ARTIFACTS_ROOT') or (ROOT / 'artifacts')) / 'test_ttft_tpot'
OUT.mkdir(parents=True, exist_ok=True)

# 进程管理
owned = []

def launch(name, exe, args):
    """启动后台进程"""
    stdout = (OUT / f'{name}.stdout.log').open('w', encoding='utf-8')
    stderr = (OUT / f'{name}.stderr.log').open('w', encoding='utf-8')
    proc = subprocess.Popen(
        [str(exe), *args],
        cwd=ROOT,
        stdout=stdout,
        stderr=stderr,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    )
    owned.append((proc, stdout, stderr))
    print(f"[OK] 启动进程: {name} (PID: {proc.pid})")
    return proc

def wait_http(url, timeout=30, headers=None):
    """等待 HTTP 服务就绪"""
    end = time.time() + timeout
    while time.time() < end:
        try:
            req = urllib.request.Request(url, headers=headers or {})
            with urllib.request.urlopen(req, timeout=2) as r:
                if r.status == 200:
                    print(f"[OK] 服务就绪: {url}")
                    return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError(f'readiness timeout: {url}')

def stop_gateway():
    """停止网关进程"""
    for p, _, _ in owned:
        if p.poll() is None and 'gateway.exe' in str(p.args[0]):
            p.kill()
            p.wait(timeout=5)
            print(f"[OK] 停止网关进程")
    time.sleep(0.5)

def run_test(label, config, rps, duration='30s', warmup='5s'):
    """运行单次测试"""
    print(f"\n{'='*60}")
    print(f"开始测试: {label}")
    print(f"配置: {config}, RPS: {rps}, 持续时间: {duration}")
    print(f"{'='*60}")

    # 停止旧的网关
    stop_gateway()

    # 启动新网关
    config_path = str(ROOT / 'config' / config) if not Path(config).is_absolute() else config
    launch(
        f'gateway-{label}',
        BIN / 'gateway.exe',
        ['-config', config_path]
    )

    # 等待网关就绪
    wait_http(
        'http://127.0.0.1:8080/v1/models',
        headers={'Authorization': 'Bearer sk-dev-local-only'}
    )

    # 运行负载测试
    print(f"\n开始负载测试 (RPS={rps}, 持续={duration})...")
    cmd = [
        str(BIN / 'loadgen.exe'),
        '-url', 'http://127.0.0.1:8080',
        '-rps', str(rps),
        '-duration', duration,
        '-warmup', warmup,
        '-concurrency', '256',
        '-repeat-ratio', '0.5',
        '-dataset-size', '10',
        '-max-tokens', '32',
        '-system-prompt-repeats', '40',
        '-prefix-pool', '4',
        '-repeat-mode', 'exact',
        '-label', label,
        '-out-dir', str(OUT),
        '-quiet'
    ]

    result = subprocess.run(
        cmd,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
        timeout=180
    )

    # 保存日志
    (OUT / f'loadgen-{label}.stdout.log').write_text(result.stdout, encoding='utf-8')
    (OUT / f'loadgen-{label}.stderr.log').write_text(result.stderr, encoding='utf-8')

    if result.returncode != 0:
        print(f"[FAIL] 负载测试失败 (返回码: {result.returncode})")
        print(f"错误信息: {result.stderr[-500:]}")
        return None

    # 读取结果
    summary_path = OUT / f'load_{label}_summary.json'
    if not summary_path.exists():
        print(f"[FAIL] 结果文件不存在: {summary_path}")
        return None

    summary = json.loads(summary_path.read_text(encoding='utf-8'))
    print(f"[OK] 测试完成: {label}")

    return summary

def print_metrics(summary, label):
    """打印性能指标"""
    if not summary:
        return

    print(f"\n{'='*60}")
    print(f"测试结果: {label}")
    print(f"{'='*60}")

    # 基本信息
    print(f"\n基本信息:")
    print(f"  目标 RPS: {summary.get('target_rps', 'N/A')}")
    print(f"  实际 RPS: {summary.get('offered_rate', 'N/A'):.2f}" if summary.get('offered_rate') else "  实际 RPS: N/A")
    print(f"  总请求数: {summary.get('total', 'N/A')}")
    print(f"  成功请求: {summary.get('success', 'N/A')}")
    print(f"  失败请求: {summary.get('failed', 'N/A')}")

    # TTFT 指标
    ttft = summary.get('ttft_ms', {})
    if ttft:
        print(f"\nTTFT (Time To First Token):")
        print(f"  P50: {ttft.get('p50', 'N/A'):.2f} ms" if ttft.get('p50') else "  P50: N/A")
        print(f"  P90: {ttft.get('p90', 'N/A'):.2f} ms" if ttft.get('p90') else "  P90: N/A")
        print(f"  P95: {ttft.get('p95', 'N/A'):.2f} ms" if ttft.get('p95') else "  P95: N/A")
        print(f"  P99: {ttft.get('p99', 'N/A'):.2f} ms" if ttft.get('p99') else "  P99: N/A")
        print(f"  最大值: {ttft.get('max', 'N/A'):.2f} ms" if ttft.get('max') else "  最大值: N/A")

    # TPOT 指标
    tpot = summary.get('tpot_ms', {})
    if tpot:
        print(f"\nTPOT (Time Per Output Token):")
        print(f"  P50: {tpot.get('p50', 'N/A'):.2f} ms/token" if tpot.get('p50') else "  P50: N/A")
        print(f"  P90: {tpot.get('p90', 'N/A'):.2f} ms/token" if tpot.get('p90') else "  P90: N/A")
        print(f"  P95: {tpot.get('p95', 'N/A'):.2f} ms/token" if tpot.get('p95') else "  P95: N/A")
        print(f"  P99: {tpot.get('p99', 'N/A'):.2f} ms/token" if tpot.get('p99') else "  P99: N/A")
        print(f"  最大值: {tpot.get('max', 'N/A'):.2f} ms/token" if tpot.get('max') else "  最大值: N/A")

    # 缓存信息
    cache = summary.get('cache', {})
    if cache:
        print(f"\n缓存性能:")
        print(f"  命中率: {cache.get('hit_rate', 'N/A'):.2f}%" if cache.get('hit_rate') else "  命中率: N/A")
        print(f"  命中数: {cache.get('hit', 'N/A')}")
        print(f"  未命中: {cache.get('miss', 'N/A')}")

def compare_results(baseline, optimized):
    """对比基线和优化后的结果"""
    if not baseline or not optimized:
        return

    print(f"\n{'='*60}")
    print(f"性能对比 (优化 vs 基线)")
    print(f"{'='*60}")

    # TTFT 对比
    b_ttft = baseline.get('ttft_ms', {})
    o_ttft = optimized.get('ttft_ms', {})

    if b_ttft and o_ttft:
        print(f"\nTTFT 改善:")
        for metric in ['p50', 'p90', 'p95', 'p99']:
            b_val = b_ttft.get(metric)
            o_val = o_ttft.get(metric)
            if b_val and o_val and b_val > 0:
                improvement = (b_val - o_val) / b_val * 100
                print(f"  {metric.upper()}: {b_val:.2f} ms → {o_val:.2f} ms (改善 {improvement:.1f}%)")

    # TPOT 对比
    b_tpot = baseline.get('tpot_ms', {})
    o_tpot = optimized.get('tpot_ms', )

    if b_tpot and o_tpot:
        print(f"\nTPOT 改善:")
        for metric in ['p50', 'p90', 'p95', 'p99']:
            b_val = b_tpot.get(metric)
            o_val = o_tpot.get(metric)
            if b_val and o_val and b_val > 0:
                improvement = (b_val - o_val) / b_val * 100
                print(f"  {metric.upper()}: {b_val:.2f} ms/token → {o_val:.2f} ms/token (改善 {improvement:.1f}%)")

def main():
    """主测试流程"""
    print("""
============================================================
         TTFT & TPOT 性能测试
         Time To First Token & Time Per Output Token
============================================================
    """)

    try:
        # Mock 后端配置
        print("\n步骤 1: 启动 Mock 后端...")
        common = [
            '-base-latency-ms', '200',
            '-tpot-ms', '8',
            '-queue-threshold', '16',
            '-queue-slope-ms', '30',
            '-max-queue-delay-ms', '800',
            '-max-inflight', '200',
            '-tpot-batch-threshold', '6',
            '-tpot-batch-slope', '0.08',
            '-prefix-cache-capacity', '64',
            '-prefix-cache-hit-factor', '0.25'
        ]

        for port, node in [(9001, 'mock-a'), (9002, 'mock-b')]:
            launch(
                node,
                BIN / 'mock-backend.exe',
                ['-addr', f'127.0.0.1:{port}', '-node-id', node, *common]
            )
            wait_http(f'http://127.0.0.1:{port}/health')

        print("\n[OK] Mock 后端已就绪")

        # 测试配置
        test_configs = [
            {
                'label': 'baseline-50rps',
                'config': 'config.routingonly.yaml',
                'rps': 50,
                'description': '基线测试 (无缓存, 50 RPS)'
            },
            {
                'label': 'cache-50rps',
                'config': 'config.dev.yaml',
                'rps': 50,
                'description': '缓存优化测试 (三层缓存, 50 RPS)'
            }
        ]

        results = {}

        # 运行测试
        for i, config in enumerate(test_configs, 1):
            print(f"\n步骤 {i+1}: {config['description']}")
            summary = run_test(
                label=config['label'],
                config=config['config'],
                rps=config['rps']
            )

            if summary:
                results[config['label']] = summary
                print_metrics(summary, config['label'])

        # 对比结果
        if 'baseline-50rps' in results and 'cache-50rps' in results:
            compare_results(results['baseline-50rps'], results['cache-50rps'])

        # 保存完整结果
        result_file = OUT / f'test_results_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
        result_file.write_text(
            json.dumps(results, ensure_ascii=False, indent=2),
            encoding='utf-8'
        )
        print(f"\n[OK] 完整结果已保存到: {result_file}")

        print(f"\n{'='*60}")
        print("测试完成!")
        print(f"{'='*60}")

    except KeyboardInterrupt:
        print("\n\n[FAIL] 测试被用户中断")
    except Exception as e:
        print(f"\n\n[FAIL] 测试失败: {e}")
        import traceback
        traceback.print_exc()
    finally:
        print("\n清理资源...")
        for p, stdout, stderr in owned:
            if p.poll() is None:
                p.kill()
                try:
                    p.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
            stdout.close()
            stderr.close()
        print("[OK] 资源清理完成")

if __name__ == '__main__':
    main()
