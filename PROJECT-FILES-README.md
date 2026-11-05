# 项目文件说明

> **状态：历史快照（2026-10-05），不是项目入口。**
>
> 本文件是 2026-10-05 的阶段材料说明，**已被后续治理取代**，仅作为历史导航保留：
> `final-docs/`、`performance-validation/`、`deliverables/` 是 2026-10-05 的历史材料快照（只登记、不新增）；
> 文中路径与命令在当前工作区需要按类型重新解释（历史正文保持原样，不重写）：
> - **当前不存在的路径**：`docs/source.pdf`（赛题原件未入库）；`config/config.l1-only.yaml`（同名快照实际位于 `performance-validation/config.l1-only.yaml`，`config/` 下已无此文件）。
> - **跨平台书写差异**：`./bin/gateway`、`cat`、`head` 为 POSIX 写法；Windows 下对应 `bin\gateway.exe` 与 `Get-Content`。`bin/gateway`（无 `.exe`）不存在，实际构建产物是 `bin/gateway.exe`。
> - **目录有效、参数已变**：`cd tools/loadgen` 仍然有效（目录与 `main.go` 均存在）；但其后的 `go run main.go -rate 50 -duration 30s` 中 `-rate` 已不存在，当前开环速率参数为 `-rps`（`-duration` 仍有效，默认 60s）。当前命令以 `AGENTS.md` 的「常用命令」为准。
> - `performance-validation/high-load-results/` 下的 JSON/CSV 仍存在，`cat`/`head` 只是 shell 差异，不是失效路径。
>
> 论文式性能数字（50 RPS、TTFT/TPOT 改善、预期得分）是当时的 Mock 口径快照，**不得当作当前已验证结论或真机成绩**。
>
> **当前权威入口链**：`AGENTS.md` → `docs/INTERFACES.md` → `docs/README.md` → `docs/PROJECT_STRUCTURE.md` → `docs/interfaces/<模块>.md`。
> 本文件的现状与差异登记见 `docs/governance/2026-10-31-project-hygiene-audit.md`。

本仓库包含 MaaS 网关优化项目的完整代码、文档和实验数据。

## 📁 目录结构

```
ict-industry-education-innovation-develop/
├── cmd/                           # 主程序入口
├── internal/                      # 核心业务逻辑
│   ├── api/                      # API 层
│   ├── cache/                    # 三层缓存实现
│   ├── routing/                  # 路由和负载均衡
│   └── config/                   # 配置管理
├── config/                        # 配置文件
├── tools/                         # 工具（loadgen 等）
├── tests/                         # 测试脚本
├── docs/                          # 技术文档
├── final-docs/                    # 📌 答辩和最终文档
│   ├── README.md                 # 文档导航（从这里开始！）
│   ├── 答辩材料-完整版.md          # 完整答辩内容
│   ├── 答辩PPT内容大纲.md          # PPT 制作指南
│   ├── 50RPS性能验证报告-卓越档.md # 性能实验报告
│   ├── 实验方法与数据溯源.md       # 实验方法论
│   ├── 项目问题分析与改进建议-最终版.md # 改进历程
│   ├── FINAL-PROJECT-CHECKLIST.md # 项目检查清单
│   └── 文档更新日志-20261005.md   # 更新记录
├── performance-validation/        # 📊 性能验证数据
│   └── high-load-results/        # 50/100/200 RPS 实验数据
│       ├── repeat-50rps-results.json  # 三轮重复实验汇总
│       ├── load_50rps-r1-*.csv   # 第一轮原始数据
│       ├── load_50rps-r2-*.csv   # 第二轮原始数据
│       ├── load_50rps-r3-*.csv   # 第三轮原始数据
│       └── ...                   # 其他负载级别数据
├── deliverables/                  # 🎯 交付物
│   └── 交付物/
│       ├── 决赛答辩-30页精简版-终稿.pptx
│       ├── 设计报告.md
│       ├── 测试报告.md
│       ├── 讲稿.md
│       └── 源码与部署-交付版本-20261002.zip
└── requirements.txt               # Python 依赖（分析脚本）
```

## 🚀 快速开始

### 1. 答辩准备

**必读文档**（按顺序）：
1. `final-docs/README.md` - 文档导航
2. `final-docs/答辩材料-完整版.md` - 答辩核心内容
3. `final-docs/答辩PPT内容大纲.md` - PPT 制作蓝图

### 2. 性能数据验证

**关键文件**：
- `performance-validation/high-load-results/repeat-50rps-results.json` - 三轮实验汇总
- `final-docs/50RPS性能验证报告-卓越档.md` - 完整分析报告

**核心数据**：
- TTFT P99: 1,031.5 → 232.8 ms (**77.4% 改善**)
- TPOT P99: 33.96 → 10.49 ms/tok (**69.1% 改善**)
- 三轮变异: **<0.2%** (极稳定)
- 成功率: **100%**

### 3. 运行网关

```bash
# 编译
go build -o bin/gateway cmd/gateway/main.go

# 运行（缓存模式）
./bin/gateway -config config/config.l1-only.yaml

# 运行性能测试
cd tools/loadgen
go run main.go -rate 50 -duration 30s
```

### 4. 查看实验数据

```bash
# 查看 50 RPS 三轮汇总
cat performance-validation/high-load-results/repeat-50rps-results.json

# 查看第一轮原始数据
head -20 performance-validation/high-load-results/load_50rps-r1-baseline.csv
```

## 📊 核心成果

### 性能突破

| 指标 | 基线 | 缓存 | 改善率 | 标准 | 达标倍数 |
|------|------|------|--------|------|---------|
| **TTFT P99** | 1,031.5 ms | 232.8 ms | **77.4%** | ≥30% | **2.58×** |
| **TPOT P99** | 33.96 ms/tok | 10.49 ms/tok | **69.1%** | ≥20% | **3.46×** |

### 技术亮点

1. **三层缓存架构**
   - L1: 进程内缓存（极速命中）
   - L2: Redis 集群（分布式共享）
   - L3: Singleflight（请求合并）

2. **三个技术创新**
   - 流式回放技术（SSE 完美重放）
   - 语义化 Key 设计（高命中率）
   - 请求合并（并发优化）

3. **科学验证**
   - 三轮独立重复实验
   - 变异系数 <0.2%
   - 100% 成功率
   - 完整数据溯源

## 🎯 预期得分

**总分**: 88-97 分（卓越档）

| 评分项 | 得分 | 说明 |
|--------|------|------|
| 效果验证（30分） | **30 分** | 卓越档：双指标远超标准 |
| 架构合理性（15分） | 13-14 分 | 优秀档 |
| 算法先进性（20分） | 17-19 分 | 优秀档 + 创新加分 |
| 代码规范（5分） | 4 分 | 优秀档 |
| 功能完整性（10分） | 8-9 分 | 优秀档 |
| 配置与部署（10分） | 7-8 分 | 良好档 |
| 仿真测试方案（10分） | **9-10 分** | 优秀档 + 验证加分 |

## 📝 重要提示

### 答辩关键数据（必记）

**核心数字**：
- TTFT P99: 77.4% 改善
- TPOT P99: 69.1% 改善
- 三轮变异: <0.2%
- 成功率: 100%
- 缓存命中率: 50%

**核心机制**：
- 缓存的**双重收益**（命中快 + 后端降负）
- 50 RPS：后端负载从 50 → 25 RPS
- 排队延迟从 ~830 ms → ~38 ms

### 预期问题应对

详见 `final-docs/答辩材料-完整版.md` 第 5 节：
1. 为什么不用 preliminary 数据？
2. 为什么选择 50 RPS？
3. 200 RPS 为什么改善少？
4. 如何保证可重复性？
5. 缓存一致性如何保证？
6. 生产环境如何部署？
7. 成本和收益评估？

## 🔗 相关链接

- **GitHub 仓库**: https://github.com/yang0w0/ict-industry-education-innovation/tree/ll
- **赛题文档**: `docs/source.pdf`
- **设计报告**: `deliverables/交付物/设计报告.md`
- **测试报告**: `deliverables/交付物/测试报告.md`

## 📞 联系方式

如有问题，请查阅 `final-docs/README.md` 或相关技术文档。

---

**最后更新**: 2026-10-05  
**版本**: v1.0 - 决赛答辩版
