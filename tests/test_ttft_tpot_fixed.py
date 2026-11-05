#!/usr/bin/env python3
"""
TTFT & TPOT 性能测试 - 修复版
使用 config.test-l1l2.yaml (L1+L2 缓存, 禁用 L3)
"""
import os
import subprocess
import time
import json
import sys
from pathlib import Path

# 项目根从脚本自身位置推导（脚本在 <root>/tests/ 下），不依赖当前工作目录。
PROJECT_ROOT = Path(__file__).resolve().parents[1]
BIN_DIR = PROJECT_ROOT / "bin"
CONFIG_DIR = PROJECT_ROOT / "config"
LOADGEN = BIN_DIR / "loadgen.exe"
GATEWAY = BIN_DIR / "gateway.exe"
MOCK = BIN_DIR / "mock-backend.exe"
OUT = Path(os.environ.get("MAAS_GATEWAY_ARTIFACTS_ROOT") or (PROJECT_ROOT / "artifacts")) / "test_ttft_tpot_fixed"
OUT.mkdir(parents=True, exist_ok=True)

def run_test(label, config_file, rps=50, duration=30):
    """运行单次测试"""
    print(f"\n{'='*60}")
    print(f"测试: {label}")
    print(f"配置: {config_file}")
    print(f"{'='*60}")
    
    # 启动 Mock 后端
    print("\n[1/4] 启动 Mock 后端...")
    mocks = []
    for port in [9001, 9002, 9003]:
        p = subprocess.Popen(
            [str(MOCK), "-listen", f"127.0.0.1:{port}", "-token-rate", "0.05"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        mocks.append(p)
        time.sleep(0.5)
    
    time.sleep(2)
    print("  Mock 后端已启动 (9001, 9002, 9003)")
    
    # 启动网关
    print("\n[2/4] 启动网关...")
    gw = subprocess.Popen(
        [str(GATEWAY), "-config", str(CONFIG_DIR / config_file)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )
    
    # 等待网关就绪
    for i in range(30):
        try:
            import urllib.request
            urllib.request.urlopen("http://127.0.0.1:8080/healthz", timeout=1)
            print(f"  网关已就绪 (等待 {i+1}s)")
            break
        except:
            if gw.poll() is not None:
                print(f"  [ERROR] 网关启动失败，退出码: {gw.returncode}")
                for m in mocks:
                    m.kill()
                return None
            time.sleep(1)
    else:
        print("  [ERROR] 网关启动超时")
        gw.kill()
        for m in mocks:
            m.kill()
        return None
    
    time.sleep(2)
    
    # 运行负载测试
    print(f"\n[3/4] 执行负载测试 ({rps} RPS, {duration}s)...")
    OUT.mkdir(exist_ok=True)
    
    result = subprocess.run(
        [
            str(LOADGEN),
            "-mode", "open",
            "-target-rps", str(rps),
            "-duration", f"{duration}s",
            "-warmup", "5s",
            "-concurrency", "48",
            "-url", "http://127.0.0.1:8080/v1/chat/completions",
            "-api-key", "sk-dev-local-only",
            "-model", "qwen2.5-14b-instruct",
            "-max-tokens", "1500",
            "-output", str(OUT / f"load_{label}")
        ],
        capture_output=True,
        text=True,
        timeout=120
    )
    
    # 清理进程
    print("\n[4/4] 清理资源...")
    gw.kill()
    for m in mocks:
        m.kill()
    time.sleep(1)
    
    if result.returncode != 0:
        print(f"  [ERROR] 测试失败: {result.returncode}")
        return None
    
    # 读取结果
    summary_file = OUT / f"load_{label}_summary.json"
    if not summary_file.exists():
        print(f"  [ERROR] 结果文件不存在: {summary_file}")
        return None
    
    with open(summary_file, 'r', encoding='utf-8') as f:
        summary = json.load(f)
    
    print(f"\n  测试完成!")
    print(f"  总请求: {summary['total_requests']}")
    print(f"  成功率: {summary['success_rate']*100:.1f}%")
    print(f"  TTFT P99: {summary['ttft_p99_ms']:.2f} ms")
    print(f"  TPOT P99: {summary['tpot_p99_ms']:.2f} ms/token")
    
    return summary

def main():
    print("""
============================================================
         TTFT & TPOT 性能测试 (修复版)
         L1+L2 缓存 vs 无缓存基线
============================================================
    """)
    
    results = {}
    
    # 测试 1: 基线 (无缓存)
    baseline = run_test("baseline", "config.routingonly.yaml")
    if baseline:
        results['baseline'] = baseline
    
    time.sleep(3)
    
    # 测试 2: L1+L2 缓存
    cache = run_test("cache", "config.test-l1l2.yaml")
    if cache:
        results['cache'] = cache
    
    # 输出对比
    if 'baseline' in results and 'cache' in results:
        print(f"\n{'='*60}")
        print("性能对比")
        print(f"{'='*60}")
        
        b = results['baseline']
        c = results['cache']
        
        ttft_improve = (b['ttft_p99_ms'] - c['ttft_p99_ms']) / b['ttft_p99_ms'] * 100
        tpot_improve = (b['tpot_p99_ms'] - c['tpot_p99_ms']) / b['tpot_p99_ms'] * 100
        
        print(f"\nTTFT P99:")
        print(f"  基线: {b['ttft_p99_ms']:.2f} ms")
        print(f"  缓存: {c['ttft_p99_ms']:.2f} ms")
        print(f"  改善: {ttft_improve:.1f}%")
        
        print(f"\nTPOT P99:")
        print(f"  基线: {b['tpot_p99_ms']:.2f} ms/token")
        print(f"  缓存: {c['tpot_p99_ms']:.2f} ms/token")
        print(f"  改善: {tpot_improve:.1f}%")
        
        # 保存完整结果
        with open(OUT / "comparison.json", 'w', encoding='utf-8') as f:
            json.dump({
                'baseline': b,
                'cache': c,
                'improvements': {
                    'ttft_p99_percent': ttft_improve,
                    'tpot_p99_percent': tpot_improve
                }
            }, f, indent=2)
        
        print(f"\n完整结果已保存到: {OUT / 'comparison.json'}")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n测试被用户中断")
    except Exception as e:
        print(f"\n\n测试失败: {e}")
        import traceback
        traceback.print_exc()
