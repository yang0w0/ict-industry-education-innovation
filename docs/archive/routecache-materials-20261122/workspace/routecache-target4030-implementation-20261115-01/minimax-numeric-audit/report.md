# RouteCache 基线与目标数值独立校对报告

- 生成方式：`audit.py` 自动生成（本文件即脚本输出，结论与退出码严格一致）
- 校对面：并发 **32** 与 **128** 的 **OVERALL** 场景
- 数值容差：`1e-6`（比较使用未舍入值，展示保留两位小数）

## 1. 结论

| 项 | 值 |
| --- | --- |
| 总体结论 | **PASS** |
| 校验项总数 | 27 |
| PASS | 27 |
| FAIL | 0 |
| UNKNOWN | 0 |
| 脚本退出码 | 0 |

## 2. 输入文件与指纹

| 角色 | 路径 | SHA256 |
| --- | --- | --- |
| 原始数据 | `workspace/routecache-rigorous-vector16-20261115-01\paired-analysis.json` | `733bb0ab0010d2da1147cee82f87670749977a9f31a2715023d11d04591b2394` |
| 契约冻结 | `workspace/routecache-target4030-implementation-20261115-01\contract-freeze-v1.json` | `896e5637c75e6926cb38a0837a51e92f60a4d647c02c6932c1d3c53d4bb43db2` |

- contract 声明的 `source_sha256`：`733bb0ab0010d2da1147cee82f87670749977a9f31a2715023d11d04591b2394`（与实际指纹一致性见校验项 G1）
- contract 声明的 `source`：`workspace/routecache-rigorous-vector16-20261115-01\paired-analysis.json`

## 3. 字段来源（精确 JSON 路径）

只使用 `scenario == "OVERALL"` 的 cell；`ISO_CACHE` / `FULL_CACHE` 全部排除，不参与任何计算。

| 并发 | 含义 | JSON 字段路径 | cell 场景 |
| --- | --- | --- | --- |
| 32 | 原始 OVERALL 基线 TTFT P99 | `cells[2].pooled.A.ttft_ms.p99` | OVERALL |
| 32 | 原始 OVERALL 基线 平均 TPOT | `cells[2].pooled.A.tpot_all` | OVERALL |
| 32 | 当前网关 TTFT P99 | `cells[2].pooled.B.ttft_ms.p99` | OVERALL |
| 32 | 当前网关 平均 TPOT | `cells[2].pooled.B.tpot_all` | OVERALL |
| 32 | 当前网关 仅源生请求 TPOT（对照项，非目标口径） | `cells[2].pooled.B.tpot_origin` | OVERALL |
| 128 | 原始 OVERALL 基线 TTFT P99 | `cells[5].pooled.A.ttft_ms.p99` | OVERALL |
| 128 | 原始 OVERALL 基线 平均 TPOT | `cells[5].pooled.A.tpot_all` | OVERALL |
| 128 | 当前网关 TTFT P99 | `cells[5].pooled.B.ttft_ms.p99` | OVERALL |
| 128 | 当前网关 平均 TPOT | `cells[5].pooled.B.tpot_all` | OVERALL |
| 128 | 当前网关 仅源生请求 TPOT（对照项，非目标口径） | `cells[5].pooled.B.tpot_origin` | OVERALL |

被排除的 cell（仅记录，不参与计算）：

- `cells[0]` — 并发 32 / ISO_CACHE
- `cells[1]` — 并发 32 / FULL_CACHE
- `cells[3]` — 并发 128 / ISO_CACHE
- `cells[4]` — 并发 128 / FULL_CACHE

## 4. 数值结果

计算式：

- `TTFT P99 目标 = 原始 OVERALL 基线 P99 x 0.60`
- `平均 TPOT 目标 = 原始 OVERALL 基线 TPOT x 0.70`
- `还需降低绝对值 = 当前值 - 目标值`
- `还需降低百分比 = (当前值 - 目标值) / 当前值 x 100%`

目标锚定的是**原始 OVERALL 基线**，不是当前网关成绩。

### 并发 32

| 指标 | 原始基线 | 目标 | 当前网关 | 还需降低(绝对) | 还需降低(%) |
| --- | --- | --- | --- | --- | --- |
| TTFT P99 (ms) | 465.20 | 279.12 | 410.79 | 131.67 | 32.05 |
| 平均 TPOT (ms/模拟输出单位) | 14.65 | 10.26 | 11.26 | 1.01 | 8.95 |

对照项 — 当前网关 仅源生请求 TPOT：11.75 ms/模拟输出单位（`cells[2].pooled.B.tpot_origin`）。

### 并发 128

| 指标 | 原始基线 | 目标 | 当前网关 | 还需降低(绝对) | 还需降低(%) |
| --- | --- | --- | --- | --- | --- |
| TTFT P99 (ms) | 2257.96 | 1354.78 | 1563.16 | 208.39 | 13.33 |
| 平均 TPOT (ms/模拟输出单位) | 33.54 | 23.48 | 29.74 | 6.26 | 21.05 |

对照项 — 当前网关 仅源生请求 TPOT：30.34 ms/模拟输出单位（`cells[5].pooled.B.tpot_origin`）。

## 5. 逐项校验

| ID | 范围 | 校验内容 | 期望 | 实际 | 结果 | 备注 |
| --- | --- | --- | --- | --- | --- | --- |
| G1 | 输入 | contract.source_sha256 与 paired-analysis.json 实际 SHA256 一致 | 733bb0ab0010d2da1147cee82f87670749977a9f31a2715023d11d04591b2394 | 733bb0ab0010d2da1147cee82f87670749977a9f31a2715023d11d04591b2394 | **PASS** | 声明值: 733bb0ab0010d2da1147cee82f87670749977a9f31a2715023d11d04591b2394 |
| G2 | 输入 | contract.source 指向本次读取的 paired-analysis.json | workspace/routecache-rigorous-vector16-20261115-01\paired-analysis.json | workspace/routecache-rigorous-vector16-20261115-01\paired-analysis.json | **PASS** |  |
| G3 | 输入 | contract.targets 为数组且覆盖并发 32 / 128 | [32, 128] | [32, 128] | **PASS** |  |
| L32 | 定位 | 并发 32 在 paired-analysis 中恰好一个 OVERALL cell | 1 个 OVERALL cell | 1 个 | **PASS** | 排除场景: 32/FULL_CACHE, 32/ISO_CACHE, 128/FULL_CACHE, 128/ISO_CACHE |
| L128 | 定位 | 并发 128 在 paired-analysis 中恰好一个 OVERALL cell | 1 个 OVERALL cell | 1 个 | **PASS** | 排除场景: 32/FULL_CACHE, 32/ISO_CACHE, 128/FULL_CACHE, 128/ISO_CACHE |
| c32-B01 | c32 | contract.baseline_p99_ms == OVERALL pooled.A.ttft_ms.p99 | 465.20 | 465.20 | **PASS** | 来源: cells[2].pooled.A.ttft_ms.p99 |
| c32-B02 | c32 | contract.baseline_tpot_ms == OVERALL pooled.A.tpot_all | 14.65 | 14.65 | **PASS** | 来源: cells[2].pooled.A.tpot_all |
| c32-C01 | c32 | contract.current_p99_ms == OVERALL pooled.B.ttft_ms.p99 | 410.79 | 410.79 | **PASS** | 来源: cells[2].pooled.B.ttft_ms.p99 |
| c32-C02 | c32 | contract.current_tpot_ms == OVERALL pooled.B.tpot_all | 11.26 | 11.26 | **PASS** | 来源: cells[2].pooled.B.tpot_all |
| c32-C03 | c32 | contract.origin_tpot_ms == OVERALL pooled.B.tpot_origin | 11.75 | 11.75 | **PASS** | 来源: cells[2].pooled.B.tpot_origin |
| c32-T01 | c32 | contract.target_p99_ms == 独立复算 (baseline_p99 x 0.60) | 279.12 | 279.12 | **PASS** | 复算: 465.203 x 0.6 |
| c32-T02 | c32 | contract.target_tpot_ms == 独立复算 (baseline_tpot x 0.70) | 10.26 | 10.26 | **PASS** | 复算: 14.652117900952012 x 0.7 |
| c32-T03 | c32 | TTFT P99 目标锚定原始基线（非当前值 x 0.60） | 246.48 | 279.12 | **PASS** | 当前值 x 0.60 = 246.48（与目标不同才成立） |
| c32-T04 | c32 | 平均 TPOT 目标锚定原始基线（非当前值 x 0.70） | 7.88 | 10.26 | **PASS** | 当前值 x 0.70 = 7.88（与目标不同才成立） |
| c32-G01 | c32 | 当前 TTFT P99 仍高于目标（尚有需下降空间） | 410.79 | 279.12 | **PASS** |  |
| c32-G02 | c32 | 当前平均 TPOT 仍高于目标（尚有需下降空间） | 11.26 | 10.26 | **PASS** |  |
| c128-B01 | c128 | contract.baseline_p99_ms == OVERALL pooled.A.ttft_ms.p99 | 2257.96 | 2257.96 | **PASS** | 来源: cells[5].pooled.A.ttft_ms.p99 |
| c128-B02 | c128 | contract.baseline_tpot_ms == OVERALL pooled.A.tpot_all | 33.54 | 33.54 | **PASS** | 来源: cells[5].pooled.A.tpot_all |
| c128-C01 | c128 | contract.current_p99_ms == OVERALL pooled.B.ttft_ms.p99 | 1563.16 | 1563.16 | **PASS** | 来源: cells[5].pooled.B.ttft_ms.p99 |
| c128-C02 | c128 | contract.current_tpot_ms == OVERALL pooled.B.tpot_all | 29.74 | 29.74 | **PASS** | 来源: cells[5].pooled.B.tpot_all |
| c128-C03 | c128 | contract.origin_tpot_ms == OVERALL pooled.B.tpot_origin | 30.34 | 30.34 | **PASS** | 来源: cells[5].pooled.B.tpot_origin |
| c128-T01 | c128 | contract.target_p99_ms == 独立复算 (baseline_p99 x 0.60) | 1354.78 | 1354.78 | **PASS** | 复算: 2257.9608 x 0.6 |
| c128-T02 | c128 | contract.target_tpot_ms == 独立复算 (baseline_tpot x 0.70) | 23.48 | 23.48 | **PASS** | 复算: 33.53985264557404 x 0.7 |
| c128-T03 | c128 | TTFT P99 目标锚定原始基线（非当前值 x 0.60） | 937.90 | 1354.78 | **PASS** | 当前值 x 0.60 = 937.90（与目标不同才成立） |
| c128-T04 | c128 | 平均 TPOT 目标锚定原始基线（非当前值 x 0.70） | 20.82 | 23.48 | **PASS** | 当前值 x 0.70 = 20.82（与目标不同才成立） |
| c128-G01 | c128 | 当前 TTFT P99 仍高于目标（尚有需下降空间） | 1563.16 | 1354.78 | **PASS** |  |
| c128-G02 | c128 | 当前平均 TPOT 仍高于目标（尚有需下降空间） | 29.74 | 23.48 | **PASS** |  |

## 6. 未舍入原始值（复算用）

| 并发 | 字段 | 未舍入值 |
| --- | --- | --- |
| 32 | baseline_p99 | `465.203` |
| 32 | baseline_tpot | `14.652117900952012` |
| 32 | target_p99 | `279.12179999999995` |
| 32 | target_tpot | `10.256482530666409` |
| 32 | current_p99 | `410.7918` |
| 32 | current_tpot | `11.264178870962487` |
| 32 | current_origin_tpot | `11.74758709226401` |
| 32 | abs_p99 | `131.67000000000007` |
| 32 | abs_tpot | `1.0076963402960786` |
| 32 | pct_p99 | `32.05273328240731` |
| 32 | pct_tpot | `8.946025732011252` |
| 128 | baseline_p99 | `2257.9608` |
| 128 | baseline_tpot | `33.53985264557404` |
| 128 | target_p99 | `1354.7764799999998` |
| 128 | target_tpot | `23.477896851901825` |
| 128 | current_p99 | `1563.1633` |
| 128 | current_tpot | `29.737946524147016` |
| 128 | current_origin_tpot | `30.33950164994431` |
| 128 | abs_p99 | `208.38682000000017` |
| 128 | abs_tpot | `6.2600496722451915` |
| 128 | pct_p99 | `13.331097269236054` |
| 128 | pct_tpot | `21.050712654829994` |

## 7. 口径与边界

- **TPOT 口径**：沿用原始定义，单位为 **ms/模拟输出单位**，其中包含缓存回放产生的零值；它**不是**真实模型每 token 耗时，不得据此宣称真实推理延迟改善。
- **TTFT P99**：`paired-analysis.json` 自述为 "exact rational nearest-rank over pooled successful raw-wire requests"，本审计直接引用其 pooled P99，未做二次分位数计算。
- **场景纯净性**：全部数值取自 `scenario == "OVERALL"` 的 cell；`ISO_CACHE` / `FULL_CACHE` 未混入。
- **A/B 语义**：contract 中 `baseline_*` 与本审计的 `pooled.A`（hits=0）逐值相等，`current_*` 与 `pooled.B`（hits>0）逐值相等，故 A=原始基线、B=当前网关的映射在两个并发档位上均成立。
- **语义正确性**：`paired-analysis.json` 中 `semantic_correctness` 为 `UNKNOWN`，且 `scope` 声明为 fixed Mock、72/72 完成、`all_cells_stable=false`、`small_n=true`、区间为未校正的名义区间。本审计只覆盖数值一致性，不覆盖语义正确性与统计显著性。
- **只读边界**：本脚本只读取上述两个输入文件，不修改输入文件、仓库代码或其它目录，未启动服务、未压测、未执行 Go 测试。
- **未验证项**：`contract-freeze-v1.json` 中**不存在**「还需降低绝对值 / 百分比」字段，该两项为本审计派生结果，故不产生与之对照的校验项（本表 UNKNOWN 计数不含此类空对照）。此外本审计未验证：语义正确性、统计显著性、A/B 两池请求数不等（32: 3578 vs 4593；128: 5952 vs 6607）对 pooled P99 可比性的影响。
