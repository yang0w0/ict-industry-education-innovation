# Developer Tooling

<!-- --- 模块边界声明 --- -->
<!-- 模块: M14 压测与材料工具 (tools/)                          -->
<!-- 接口文档: docs/interfaces/tooling.md                      -->
<!-- 生效范围: tools/ 全目录（含 loadgen / baseline / semantic-eval / semantic-dataset / documents / structurecheck） -->
<!-- 允许修改: 本目录下的工具与其模板                            -->
<!-- 禁止修改: internal/、cmd/、services/（工具不 import 任何内部包） -->
<!-- 改接口时必须同步: docs/interfaces/tooling.md 的「对外接口」与「变更记录」 -->
<!-- --- -->

本目录保存**不影响生产运行**的开发与交付辅助工具。完整契约见 `docs/interfaces/tooling.md`。

## 子目录

真实推理压测准备入口为 [final-benchmark/README.md](final-benchmark/README.md)，换对话先读 [交接说明](final-benchmark/HANDOFF.md)。使用原生AIPerf 0.13.0，包含三档固定并发、每臂十分钟的请求、执行、观测和统计；真实服务器状态见该目录验证记录，不能与历史Mock复现混用。

| 路径 | 用途 |
| --- | --- |
| `loadgen/` | 主压测器。逐请求记录 TTFT / TPOT / 路由实例 / 缓存状态，支持开环速率模式与固定轨迹回放 |
| `baseline/` | 加权轮询基线网关，用于消融对照。**必须保持「笨」**——任何让它变聪明的改动都会摧毁它的用途 |
| `semantic-eval/` | ECHO-32 黑盒验收器：对独立 holdout 计算召回率、precision、误命中率、混淆矩阵、查询 P95 与净收益；`-split` 分开跑校准集与测试集 |
| `semantic-dataset/` | 语义缓存验收数据集的生成（`build_dataset.py`）、结构校验与**槽位签名碰撞自检**（`validate_dataset.py`）与正负样本余弦分布分析（`cosine_report.py`）。数据集本体在 `data/semantic-cache/` |
| `documents/` | 交付材料与报告生成 |
| `structurecheck/` | 结构校验：总纲与模块接口文档的必需章节、源码边界声明头、agent 薄壳、Markdown 链接与锚点 |
| `cache-hit-audit/` | 判定实验报告里的「NEW 误命中」是语义缓存缺陷，还是预热/计量输入池重叠导致的精确缓存命中。**只有 `cache_layer=L3` 才算语义误命中**；L2 命中来自精确键匹配 |

## 结构校验

```powershell
pwsh -File tests/structure-gate.ps1
```

包装脚本会从自身位置发现项目根。如果需要直接运行底层工具，可用
`go run ./tools/structurecheck -root (Resolve-Path '.').Path`；这里的绝对值是运行时从当前仓库动态取得，不会写进仓库。

根目录只从 `-root` 或 `MAAS_GATEWAY_PROJECT_ROOT` 取，**两者都没有时会明确报错**——本仓库不允许依赖当前工作目录。退出码 0 表示通过，1 表示有问题（失败信息会说明怎么改），2 表示根目录参数有问题。

它是**只读**的：不写任何文件、不改任何数据。

它的两条「刻意宽松」边界由单元测试守着，改宽松规则必须同时改测试：

```powershell
go test ./tools/structurecheck/
```

回归与 CI 都通过 `tests/structure-gate.ps1` 调它（先编译到制品目录，再以绝对 `-root` 执行，因此可以从任意目录调用）。

## 缓存命中归因

判定一条 NEW 请求被缓存命中到底是不是缺陷：

```powershell
python tools/cache-hit-audit/classify_false_hits.py <实验目录>
```

它读取实验目录下的 `warm.jsonl`、`measured.jsonl` 与 `<组名>/measured/requests.csv`，
区分 L3 语义误命中与 L2 精确命中，并核对命中请求的输入文本是否在预热阶段出现过。

**必须先分清这两种情况再下结论**：若 NEW 命中的 `cache_layer` 全是 L2，
且其 prompt 文本全部出现在预热阶段，那是预热与计量共用输入池造成的重叠，
属精确缓存的正常命中，**不是缓存正确性缺陷**，也不应计入「误命中」指标。

## 通用要求

- 工具**不 import `internal/*`**，必须能独立构建（`deploy/Dockerfile` 也按独立二进制构建它们）。
- 仓库内路径从已确定的项目根解析；项目外路径从 `MAAS_GATEWAY_ARTIFACTS_ROOT` 等绝对路径环境变量取，并在启动时校验。
- Python 工具不导入 `internal`，只依赖 `documents/requirements.txt` 里钉死版本的包，装在隔离的 Python 3.11 环境。
- 产物写到仓库外的绝对制品目录或被 Git 忽略的目录，**不提交原始大文件**。
