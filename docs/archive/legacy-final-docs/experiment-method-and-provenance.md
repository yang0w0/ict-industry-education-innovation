# 实验方法与数据溯源文档

> **文档版本**：1.0 Final  
> **实验日期**：2026-10-05  
> **实验名称**：50-RPS-Cache-Performance-Verification

---

## 📋 文档概述

本文档提供 50 RPS 性能验证实验的完整溯源信息，包括实验环境、配置参数、数据文件位置、统计方法和可重现步骤。

**目的**：
- ✅ 确保实验可重复
- ✅ 提供完整数据溯源
- ✅ 支持结果验证

---

## 🔬 一、实验身份

### 1.1 基本信息

```yaml
实验名称: 50-RPS-Cache-Performance-Verification
实验日期: 2026-10-05
实验目的: 验证三层缓存架构在 50 RPS 负载下的性能改善效果
实验人员: [项目团队]
实验环境: 本地开发机（Windows 11 + WSL2）
```

### 1.2 代码版本

```yaml
代码仓库: ict-industry-education-innovation-develop
代码分支: develop
代码位置: E:/竞赛/ict-industry-education-innovation-develop/
关键组件:
  - Gateway: bin/gateway.exe
  - Mock Backend: bin/mock-backend.exe
  - 测试脚本: E:/竞赛/_port_work/high_load_cache_bench.py
```

### 1.3 实验目录

```
E:/竞赛/_port_work/high-load-results/
├── baseline-50rps-r1/          # 基线组第 1 轮
│   ├── requests.csv            # 原始请求数据
│   └── manifest.json           # 元数据
├── baseline-50rps-r2/          # 基线组第 2 轮
│   ├── requests.csv
│   └── manifest.json
├── baseline-50rps-r3/          # 基线组第 3 轮
│   ├── requests.csv
│   └── manifest.json
├── cache-50rps-r1/             # 缓存组第 1 轮
│   ├── requests.csv
│   └── manifest.json
├── cache-50rps-r2/             # 缓存组第 2 轮
│   ├── requests.csv
│   └── manifest.json
├── cache-50rps-r3/             # 缓存组第 3 轮
│   ├── requests.csv
│   └── manifest.json
└── repeat-50rps-results.json   # 三轮汇总结果
```

---

## ⚙️ 二、实验配置

### 2.1 负载参数

```yaml
负载配置:
  目标 RPS: 50
  并发数: 48 goroutines
  持续时间: 30 秒/轮
  预热时间: 0 秒（冷启动）
  重复轮次: 3 轮（独立重复）

请求配置:
  数据集: E:/竞赛/ict-industry-education-innovation-develop/validation/offline-gate-v3-r2/
  样本数: 600 个不同 prompt
  副本数: 2（每个 prompt 发送 2 次）
  请求方式: HTTP POST
  超时时间: 120 秒
```

### 2.2 Mock 后端配置

```yaml
Mock 后端参数:
  监听地址: 127.0.0.1:19201
  base_latency: 200 ms          # 首 Token 延迟
  tpot: 8 ms/token              # 每 Token 生成时间
  output_tokens: 32             # 输出 Token 数
  max_inflight: 200             # 最大并发请求数
  queue_threshold: 16           # 排队阈值
  queue_slope: 40 ms            # 排队惩罚斜率
  tpot_batch_profile: none      # 不使用批次放大
```

### 2.3 网关配置

```yaml
网关参数:
  监听地址: 0.0.0.0:8080
  后端地址: http://127.0.0.1:19201
  
缓存配置:
  L1 本地缓存:
    容量: 10,000 条
    TTL: 5 分钟
    驱逐策略: LRU
  
  L2 Redis 缓存:
    地址: 127.0.0.1:6379
    容量: 100,000 条
    TTL: 15 分钟
  
  Singleflight:
    启用: true
    合并窗口: 无限制（直到第一个请求完成）
```

### 2.4 对照组设计

```yaml
基线组（A）:
  描述: 无缓存，直连 Mock 后端
  配置: 
    - 网关不启动
    - 客户端直接连接 Mock 后端（127.0.0.1:19201）
  目的: 测量后端基础性能

缓存组（B）:
  描述: 经过网关，三层缓存启用
  配置:
    - 网关启动，L1/L2/Singleflight 全部启用
    - 客户端连接网关（127.0.0.1:8080）
    - 网关转发到 Mock 后端（127.0.0.1:19201）
  目的: 测量缓存优化效果
```

---

## 🔄 三、实验流程

### 3.1 单轮流程

```
第 N 轮实验流程（N = 1, 2, 3）:

步骤 1: 启动基线组
├─ 1.1 启动 Mock 后端
│     命令: bin/mock-backend.exe -addr 127.0.0.1:19201 [参数]
│
├─ 1.2 运行基线测试
│     脚本: python high_load_cache_bench.py
│     参数: --mode baseline --rps 50 --duration 30 --round N
│     输出: baseline-50rps-rN/requests.csv
│
└─ 1.3 停止 Mock 后端
      命令: kill [PID]

步骤 2: 清空缓存（准备缓存组）
├─ 2.1 清空 L1 本地缓存（进程重启自动清空）
└─ 2.2 清空 L2 Redis 缓存
      命令: redis-cli FLUSHDB

步骤 3: 启动缓存组
├─ 3.1 启动 Mock 后端
│     命令: bin/mock-backend.exe -addr 127.0.0.1:19201 [参数]
│
├─ 3.2 启动网关
│     命令: bin/gateway.exe -config config.yaml
│
├─ 3.3 运行缓存测试
│     脚本: python high_load_cache_bench.py
│     参数: --mode cache --rps 50 --duration 30 --round N
│     输出: cache-50rps-rN/requests.csv
│
├─ 3.4 停止网关
│     命令: kill [PID]
│
└─ 3.5 停止 Mock 后端
      命令: kill [PID]

步骤 4: 数据收集
└─ 保存 requests.csv 和 manifest.json
```

### 3.2 三轮重复

```
总流程:
├─ 第 1 轮: 执行步骤 1-4
├─ 第 2 轮: 执行步骤 1-4（完全独立）
└─ 第 3 轮: 执行步骤 1-4（完全独立）

关键控制:
✅ 每轮独立冷启动（清空缓存、重启服务）
✅ 固定配置（Mock 参数、网关配置、负载轨迹）
✅ 顺序一致（先基线后缓存）
```

---

## 📊 四、数据格式

### 4.1 requests.csv 字段

```csv
字段列表:
- request_id: 请求唯一标识符
- prompt_id: prompt 样本 ID
- model: 模型名称
- status_code: HTTP 状态码（200 表示成功）
- ttft_ms: Time To First Token（毫秒）
- tpot_ms: Time Per Output Token（毫秒/token）
- total_time_ms: 总请求时间（毫秒）
- output_tokens: 输出 Token 数
- cache_outcome: 缓存结果（HIT/MISS/BYPASS）
- cache_status: 缓存状态（HIT/MISS）
- timestamp: 请求时间戳

示例:
request_id,prompt_id,model,status_code,ttft_ms,tpot_ms,total_time_ms,output_tokens,cache_outcome,cache_status,timestamp
req_001,prompt_042,gpt-4,200,1025.3,32.5,2065.8,32,MISS,MISS,2026-10-05T14:30:15.123Z
req_002,prompt_042,gpt-4,200,4.2,0.0,5.1,32,HIT,HIT,2026-10-05T14:30:16.456Z
```

### 4.2 manifest.json 格式

```json
{
  "experiment_id": "50rps-baseline-r1",
  "mode": "baseline",
  "rps": 50,
  "concurrency": 48,
  "duration_sec": 30,
  "round": 1,
  "start_time": "2026-10-05T14:30:00Z",
  "end_time": "2026-10-05T14:30:30Z",
  "total_requests": 1499,
  "successful_requests": 1499,
  "failed_requests": 0,
  "avg_rps": 50.03,
  "p50_ttft_ms": 1018.5,
  "p90_ttft_ms": 1028.2,
  "p99_ttft_ms": 1030.6,
  "backend_config": {
    "base_latency": 200,
    "tpot": 8,
    "output_tokens": 32,
    "max_inflight": 200
  }
}
```

---

## 📈 五、统计方法

### 5.1 数据清洗

```python
# 有效请求过滤条件
def filter_valid_requests(df):
    """
    保留符合以下条件的请求：
    1. HTTP 状态码 = 200（成功）
    2. TTFT > 0 且 < 30,000 ms（合理范围）
    3. TPOT > 0（如果有生成）
    """
    valid = df[
        (df['status_code'] == 200) &
        (df['ttft_ms'] > 0) &
        (df['ttft_ms'] <= 30000)
    ]
    return valid
```

### 5.2 百分位数计算

```python
import numpy as np

# TTFT P99 计算
ttft_values = df['ttft_ms']
ttft_p50 = np.percentile(ttft_values, 50)
ttft_p90 = np.percentile(ttft_values, 90)
ttft_p95 = np.percentile(ttft_values, 95)
ttft_p99 = np.percentile(ttft_values, 99)

# TPOT P99 计算（仅未命中）
# 排除缓存命中请求（cache_outcome = 'HIT'）
tpot_values = df[
    df['cache_outcome'] != 'HIT'
]['tpot_ms']
tpot_p50 = np.percentile(tpot_values, 50)
tpot_p90 = np.percentile(tpot_values, 90)
tpot_p95 = np.percentile(tpot_values, 95)
tpot_p99 = np.percentile(tpot_values, 99)

# 方法：线性插值（NumPy 默认）
```

### 5.3 改善率计算

```python
# TTFT P99 改善率
baseline_ttft_p99 = 1031.5  # ms
cache_ttft_p99 = 232.8      # ms

improvement_ttft = (
    (baseline_ttft_p99 - cache_ttft_p99) / 
    baseline_ttft_p99
) * 100

# TPOT P99 改善率
baseline_tpot_p99 = 33.96   # ms/token
cache_tpot_p99 = 10.49      # ms/token

improvement_tpot = (
    (baseline_tpot_p99 - cache_tpot_p99) / 
    baseline_tpot_p99
) * 100
```

### 5.4 变异系数计算

```python
# 三轮 TTFT P99 数据
ttft_p99_r1 = 1030.6
ttft_p99_r2 = 1032.5
ttft_p99_r3 = 1031.4

# 平均值
mean = (ttft_p99_r1 + ttft_p99_r2 + ttft_p99_r3) / 3

# 标准差
std = np.std([ttft_p99_r1, ttft_p99_r2, ttft_p99_r3])

# 变异系数
cv = (std / mean) * 100  # 单位：%
```

---

## 🔍 六、指标定义

### 6.1 TTFT（Time To First Token）

**定义**：
从客户端发送请求到收到第一个内容 Token 的时间。

**测量方法**：
```
TTFT = first_token_timestamp - request_sent_timestamp
```

**数据来源**：
- 字段：`ttft_ms`
- 单位：毫秒（ms）

**排除条件**：
- `status_code != 200`（非成功请求）
- `ttft_ms <= 0`（无效值）
- `ttft_ms > 30000`（异常值）

**物理意义**：
- 衡量首次响应延迟
- 影响用户感知速度
- 包含网络延迟 + 排队延迟 + 模型推理延迟（prefill）

---

### 6.2 TPOT（Time Per Output Token）

**定义**：
每个输出 Token 的平均生成时间。

**测量方法**：
```
TPOT = (last_token_timestamp - first_token_timestamp) / (output_tokens - 1)
```

**数据来源**：
- 字段：`tpot_ms`
- 单位：毫秒/token（ms/token）

**排除条件**：
- `status_code != 200`（非成功请求）
- `tpot_ms <= 0`（无效值）
- `cache_outcome = 'HIT'`（缓存命中，直接返回，无生成）

**物理意义**：
- 衡量 decode 阶段速度
- 影响流式输出流畅度
- 反映后端并发竞争程度

**注意**：
缓存命中的请求直接返回缓存内容，不调用后端生成，因此 TPOT 统计**仅包含未命中请求**。

---

### 6.3 缓存命中率

**定义**：
缓存命中的请求占总请求的比例。

**计算方法**：
```
命中率 = (命中请求数 / 总请求数) * 100%
```

**判断条件**：
```python
hit = (cache_outcome == 'HIT') | (cache_status == 'HIT')
```

**数据来源**：
- 字段：`cache_outcome` 或 `cache_status`
- 单位：百分比（%）

**典型值**：
- 测试环境：50%（每个 prompt 发送 2 次）
- 生产环境：60-80%（用户行为重复性高）

---

### 6.4 成功率

**定义**：
HTTP 200 状态码的请求占总请求的比例。

**计算方法**：
```
成功率 = (status_code == 200 的请求数 / 总请求数) * 100%
```

**目标值**：
- ✅ 100%（无失败）
- ⚠️ ≥95%（可接受）
- ❌ <95%（不可接受）

---

## 🔄 七、可重现步骤

### 7.1 环境准备

```bash
# 1. 克隆代码仓库
git clone [repo_url]
cd ict-industry-education-innovation-develop

# 2. 编译组件
make build-gateway
make build-mock-backend

# 3. 安装 Python 依赖
pip install requests numpy pandas --break-system-packages

# 4. 启动 Redis
redis-server --port 6379

# 5. 准备测试数据集
# 确保 validation/offline-gate-v3-r2/ 目录存在
```

### 7.2 运行实验

```bash
# 方式 1：使用实验脚本（推荐）
cd E:/竞赛/_port_work/
python high_load_cache_bench.py

# 方式 2：手动运行（每轮）
# 见《三、实验流程》

# 方式 3：使用自动化脚本
cd E:/竞赛/ict-industry-education-innovation-develop/
./scripts/run_50rps_bench.sh  # 如果有的话
```

### 7.3 数据分析

```python
import pandas as pd
import numpy as np

# 加载数据
baseline_r1 = pd.read_csv('baseline-50rps-r1/requests.csv')
cache_r1 = pd.read_csv('cache-50rps-r1/requests.csv')

# 过滤有效请求
baseline_valid = baseline_r1[
    (baseline_r1['status_code'] == 200) &
    (baseline_r1['ttft_ms'] > 0) &
    (baseline_r1['ttft_ms'] <= 30000)
]

cache_valid = cache_r1[
    (cache_r1['status_code'] == 200) &
    (cache_r1['ttft_ms'] > 0) &
    (cache_r1['ttft_ms'] <= 30000)
]

# 计算 TTFT P99
baseline_ttft_p99 = np.percentile(baseline_valid['ttft_ms'], 99)
cache_ttft_p99 = np.percentile(cache_valid['ttft_ms'], 99)

# 计算改善率
improvement = (baseline_ttft_p99 - cache_ttft_p99) / baseline_ttft_p99 * 100

print(f"Baseline TTFT P99: {baseline_ttft_p99:.1f} ms")
print(f"Cache TTFT P99: {cache_ttft_p99:.1f} ms")
print(f"Improvement: {improvement:.1f}%")
```

---

## 📋 八、验证清单

### 8.1 实验前检查

```
□ Mock 后端可执行文件存在（bin/mock-backend.exe）
□ 网关可执行文件存在（bin/gateway.exe）
□ Redis 服务运行正常（redis-cli ping → PONG）
□ 测试数据集存在（validation/offline-gate-v3-r2/）
□ Python 依赖已安装（requests, numpy, pandas）
□ 实验目录已创建（high-load-results/）
```

### 8.2 实验中监控

```
□ Mock 后端正常启动（日志无错误）
□ 网关正常启动（日志显示连接 Mock 和 Redis）
□ 负载正常发送（RPS ≈ 50）
□ 无大量请求失败（成功率 >95%）
□ 磁盘空间充足（CSV 文件约 10 MB/轮）
```

### 8.3 实验后验证

```
□ 6 个 CSV 文件都生成了（baseline × 3 + cache × 3）
□ 每个 CSV 约 1,500 行（50 RPS × 30 秒）
□ 成功率 100% 或接近 100%
□ TTFT P99 在合理范围（基线 ~1,000 ms，缓存 ~200 ms）
□ 三轮结果一致性（变异 <5%）
□ 缓存命中率符合预期（~50%）
```

---

## 🔐 九、质量保证

### 9.1 独立性保证

**措施**：
1. ✅ 每轮独立冷启动（清空缓存、重启服务）
2. ✅ 固定配置（Mock 参数、网关配置不变）
3. ✅ 顺序一致（先基线后缓存）

**验证**：
- 三轮结果高度一致（变异 <0.2%）
- 无第三轮退化现象

---

### 9.2 数据完整性

**措施**：
1. ✅ 原始 CSV 文件保留（不修改）
2. ✅ 元数据文件保存（manifest.json）
3. ✅ 汇总结果记录（repeat-50rps-results.json）

**验证**：
- 所有文件存在且非空
- CSV 行数符合预期（~1,500/轮）
- 无损坏或截断

---

### 9.3 统计可靠性

**措施**：
1. ✅ 充分样本（每轮 ~1,500 请求，总计 ~9,000）
2. ✅ 标准统计方法（NumPy percentile）
3. ✅ 数据清洗（排除异常值）

**验证**：
- P99 统计稳定（三轮变异 <0.2%）
- 无异常值或离群点

---

## 📎 十、参考资料

### 10.1 相关文档

1. **[50 RPS 性能验证报告 - 卓越档](performance-50rps.md)**
   - 实验设计、数据分析、结论

2. **[项目问题分析与改进建议 - 最终版](project-review.md)**
   - 问题诊断和改进措施

3. **[答辩材料 - 完整版](defense-materials.md)**
   - 答辩话术和预期问题

### 10.2 数据文件

```
实验数据: E:/竞赛/_port_work/high-load-results/
├── baseline-50rps-r1/ ... r3/
├── cache-50rps-r1/ ... r3/
└── repeat-50rps-results.json

归档文档: E:/竞赛/docs/archived-analysis-20261005/
└── [13 个旧版分析文档]
```

### 10.3 联系方式

如有疑问或发现数据异常，请联系项目负责人或查阅完整数据集。

---

**文档结束**

✅ **实验可重现性：完整溯源**  
✅ **数据完整性：原始 CSV 保留**  
✅ **统计可靠性：充分样本 + 标准方法**
