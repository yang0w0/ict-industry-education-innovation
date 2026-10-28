# 当前实验索引入口（docs/archive/legacy-evidence-index-20261003.md）

本文件是 `experiments/` 的**当前实验索引入口**：按「近期报告实际引用到的实验」逐条登记，供人快速找到某一结论对应的实验目录与证据入口。

历史索引保留在 `experiments/EVIDENCE-INDEX-20260930.md`（该文件不在 Git 跟踪范围内，故此处只按路径引用、不做 Markdown 链接，以免在干净克隆里形成断链），原样未改。两者口径不同：历史索引登记的是「证据条目与口径规则」，本文件登记的是「实验目录条目」。

## 登记口径与方法（可复核）

- **登记范围**：只登记在 2026-10-01～2026-10-03 的近期报告中被以 `experiments/<名称>` 形式**实际引用到**的实验目录；不登记全部实验目录。
- **扫描对象（只扫 Markdown）**：`docs/`（递归 `*.md`）、仓库根 `README.md`、`experiments/*.md`、`experiments/*/*.md`。
- **匹配方式**：正则 `experiments/[A-Za-z0-9]`，取首个路径段为被引名称。
- **本次未做**：未执行 `du`、未做全目录哈希、未逐个读取实验文件（csv/json 大文件一律未读）。
- **字段固定 6 项**：实验路径 | 目的 | 引用来源 | 证据入口 | 有效性状态 | 判定依据。
- **证据规则**：凡本次未取得证据的字段一律写「待核实」；**不根据目录名推测实验是否有效或成功**。
- **登记条数**：22 条（同名引用去重后）。
- 本文件为新增文件；本次未修改、未移动、未重命名、未删除任何既有文件。

引用来源一律写成 `文件:行`，内容为该行现文的摘录或据其直述。

## 登记条目

### 1. `experiments/PREDICTION-GUARD-DIAGNOSTIC-20261001/`
- **实验路径**：`experiments/PREDICTION-GUARD-DIAGNOSTIC-20261001/`
- **目的**：待核实（该目录内无 `.md` 报告文件；本次未读取其 `raw/` 结果）
- **引用来源**：`docs/archive/PREDICTION-GUARD-ROUND2-HANDOFF-20261001.md:76`「第一批阶段错位原始结果……保留，不用于本轮 guard 有效性结论」
- **证据入口**：目录存在；被引入口为 `raw/`；顶层文件 5 个；`pre-run-freeze.json` 存在；`post-run-integrity.json` 不存在；无 `.md`
- **有效性状态**：不用于该轮 guard 有效性结论（依据 `docs/archive/PREDICTION-GUARD-ROUND2-HANDOFF-20261001.md:76`）
- **判定依据**：2026-10-03 只读扫描（目录存在性与顶层文件列举）＋ 上述引用行原文

### 2. `experiments/PREDICTION-GUARD-DIAGNOSTIC-20261001-CORRECTED/`
- **实验路径**：`experiments/PREDICTION-GUARD-DIAGNOSTIC-20261001-CORRECTED/`
- **目的**：待核实（无 `.md` 报告；引用文本只说明它是「第二批只修残差、未修路由训练阶段的结果」）
- **引用来源**：`docs/archive/PREDICTION-GUARD-ROUND2-HANDOFF-20261001.md:76`
- **证据入口**：目录存在；被引入口为 `raw/`；顶层文件 5 个；`pre-run-freeze.json` 与 `post-run-integrity.json` 均存在；无 `.md`
- **有效性状态**：不用于该轮 guard 有效性结论（依据同上行）
- **判定依据**：2026-10-03 只读扫描 ＋ 上述引用行原文

### 3. `experiments/PREDICTION-GUARD-DIAGNOSTIC-20261001-FIRSTVISIBLE/`
- **实验路径**：`experiments/PREDICTION-GUARD-DIAGNOSTIC-20261001-FIRSTVISIBLE/`
- **目的**：待核实（引用文本只把它登记为冻结身份、18-run 完整指标、完整性摘要与逐请求原始结果的承载目录）
- **引用来源**：`docs/archive/PREDICTION-GUARD-ROUND2-HANDOFF-20261001.md:75`（冻结身份 / 18-run 完整指标 / 完整性摘要 / 逐请求原始结果）；`docs/archive/PREDICTION-GUARD-ROUND2-IMPLEMENTATION-REPORT-20261001.md:26,55`（归因报告、identity manifest）
- **证据入口**：`pre-run-freeze.json`、`diagnostic-results.json`、`post-run-integrity.json`、`raw/`、`offline-attribution/OFFLINE-ATTRIBUTION-REPORT.md`、`offline-attribution/current-identity-20261001.json`（以上均由引用行点明）；目录存在，顶层文件 5 个，无顶层 `.md`，`pre-run-freeze.json` 与 `post-run-integrity.json` 均存在
- **有效性状态**：`docs/archive/PREDICTION-GUARD-ROUND2-HANDOFF-20261001.md:79`「正确性通过：Go/vet、M7 单测、结构门禁、配置校验、18 次双后端 HTTP 全面有效性门」；`:80`「探索性性能改善：未得到一致收益；有孤立尾退化信号，需后续解释」；`:81`「正式目标达标：未验证」
- **判定依据**：上述原文（文件:行）＋ 2026-10-03 只读扫描

### 4. `experiments/SSE-FRAMING-FIX-20260930/`
- **实验路径**：`experiments/SSE-FRAMING-FIX-20260930/`
- **目的**：待核实（该目录顶层无 `.md` 报告，引用文本只指向其构建产物）
- **引用来源**：`docs/archive/SSE-FRAMING-FIX-READINESS.md:43`「- Binary: `experiments/SSE-FRAMING-FIX-20260930/build/gateway.exe`」
- **证据入口**：目录存在；顶层文件 0 个（无 `pre-run-freeze.json`、无 `post-run-integrity.json`、无顶层 `.md`）；引用指向的 `build/gateway.exe` 本次**未核对其是否存在**
- **有效性状态**：待核实
- **判定依据**：2026-10-03 只读扫描 ＋ 上述引用行原文

### 5. `experiments/ROUTECACHE-CAMPAIGN-20261003/`
- **实验路径**：`experiments/ROUTECACHE-CAMPAIGN-20261003/`
- **目的**：`experiments/ROUTECACHE-CAMPAIGN-20261003/README.md:3`「This campaign tested measured decode-speed scoring and remaining-output-work pressure under Mock only.」
- **引用来源**：`docs/governance/2026-10-03-directory-reorganization.md:101`（治理期间出现的非本轮未跟踪新文件：`PERFORMANCE-REPORT.md`、`campaign-results.json`、`report.py`）
- **证据入口**：`README.md`、`PERFORMANCE-REPORT.md`、`ITERATION-LOG.md`、`campaign-results.json`、`SHA256-index.json`、`hash-index.py`、`report.py`、`verify-freezes.py`；目录存在，顶层文件 8 个，顶层无 `pre-run-freeze.json` / `post-run-integrity.json`
- **有效性状态**：`README.md:3`「It **did not meet the requested gates**, so no production routing defaults or source behavior were changed.」；`README.md:12`「The initial four-cell pilot omitted explicit M7 base weights and is retained only as a score-sensitivity diagnostic. The valid four-cell campaign restored `DefaultWeights` and used three fresh holdout seeds.」；`README.md:38` 口径「counts first visible content only, preserves missing first-visible observations, and counts MISS TPOT only when the completed Mock diagnostic is valid with unit `mock_output_work_unit`」
- **判定依据**：上述原文（README.md:3,12,38）＋ 2026-10-03 只读扫描

### 6. `experiments/ROUTING-TPOT-FOUR-CELL-V2-20261003/`
- **实验路径**：`experiments/ROUTING-TPOT-FOUR-CELL-V2-20261003/`
- **目的**：待核实（无自述 `.md`）；引用文本把它表述为四细胞 campaign 的冻结与运行载体（`setup.py` 源）
- **引用来源**：`experiments/ROUTECACHE-CAMPAIGN-20261003/README.md:22`「Copy-Item experiments/ROUTING-TPOT-FOUR-CELL-V2-20261003/setup.py $replay」
- **证据入口**：`setup.py`、`run-cell.py`、`analyze.py`、`four-cell-results.json`、`pre-run-freeze.json`；目录存在，顶层文件 5 个，无顶层 `.md`，`post-run-integrity.json` 不存在
- **有效性状态**：待核实
- **判定依据**：2026-10-03 只读扫描 ＋ 上述引用行原文

### 7. `experiments/ROUTING-WORK-SPEED-COMBO-20261003/`
- **实验路径**：`experiments/ROUTING-WORK-SPEED-COMBO-20261003/`
- **目的**：待核实（无自述 `.md`）；引用文本把它列为 remaining-work / normalization / combination campaigns 之一的 `setup.py` 来源
- **引用来源**：`experiments/ROUTECACHE-CAMPAIGN-20261003/README.md:32`；`docs/governance/2026-10-03-directory-reorganization.md:101`（同一批未跟踪新文件）
- **证据入口**：`setup.py`、`run-cell.py`、`pre-run-freeze.json`；目录存在，顶层文件 3 个，无顶层 `.md`，`post-run-integrity.json` 不存在
- **有效性状态**：待核实
- **判定依据**：2026-10-03 只读扫描 ＋ 上述引用行原文

### 8. `experiments/PREDICTION-SERVICECURVE-TPOT-CONTRACT-20261001/`
- **实验路径**：`experiments/PREDICTION-SERVICECURVE-TPOT-CONTRACT-20261001/`
- **目的**：待核实（本目录内含 `CALIBRATION-REPORT.md`、`IMPLEMENTATION-AND-BLOCKER-REPORT.md`，本次未回读其正文，不作摘述）
- **引用来源**：`experiments/PREDICTION-SERVICECURVE-TPOT-CONTRACT-20261001/IMPLEMENTATION-AND-BLOCKER-REPORT.md:51`（指向其 seed 子实验）；`docs/governance/2026-10-03-directory-reorganization.md:97`
- **证据入口**：`CALIBRATION-REPORT.md`、`IMPLEMENTATION-AND-BLOCKER-REPORT.md`、`pre-run-freeze.json`；引用另提到 `validation-logs/gate-artifacts/structurecheck.exe`（实验目录内编译产物，未跟踪）。目录存在，顶层文件 4 个，`post-run-integrity.json` 不存在
- **有效性状态**：待核实
- **判定依据**：2026-10-03 只读扫描 ＋ 上述引用行原文

### 9. `experiments/PREDICTION-SERVICECURVE-TPOT-CONTRACT-20261001-seed-20261003/`
- **实验路径**：`experiments/PREDICTION-SERVICECURVE-TPOT-CONTRACT-20261001-seed-20261003/`
- **目的**：`CALIBRATION-REPORT.md:1`「TPOT 训练语义固定后端校准诊断」；`:4`「本报告只作诊断，不宣称 P99 达标或真实模型收益。」；`:8` 协议为固定 2 backend × low/near-knee × 2 repeats（8 runs），每 run 120 measured，seed 20261003
- **引用来源**：`experiments/PREDICTION-SERVICECURVE-TPOT-CONTRACT-20261001/IMPLEMENTATION-AND-BLOCKER-REPORT.md:51`「新实验目录为 `experiments/PREDICTION-SERVICECURVE-TPOT-CONTRACT-20261001-seed-20261003/`。在收集前冻结 seed 20261003、8-run 顺序、2 后端 × low/near-knee × 2 repeat、每 run 120 measured……」
- **证据入口**：`CALIBRATION-REPORT.md`、`analyze_tpot_contract.py`、`pre-run-freeze.json`、`post-run-identity.json`、`run-validity.json`；目录存在，顶层文件 5 个，`post-run-integrity.json` 不存在
- **有效性状态**：`CALIBRATION-REPORT.md:23`「有效 run：8/8。」；`:14-21` 8 个 run 全部 VALID、错误 0、Gateway/Mock 行数逐 run 对齐；`:8`「缓存、L3、前缀亲和、Mock 前缀缓存及 prediction_guard 关闭」
- **判定依据**：上述原文（文件:行）

### 10. `experiments/MOCK-ROUTING-DIAGNOSTIC-20261002-v8/`
- **实验路径**：`experiments/MOCK-ROUTING-DIAGNOSTIC-20261002-v8/`
- **目的**：`ANALYSIS-REPORT.md:3`「仅包含 Mock。缓存关闭；TTFT 使用客户端 `first_visible_content_ttft_ms`；TPOT 使用 completed 的 Mock `decode_wall_ms / output_work_units`。……未选后端只保留候选预测，不构造反事实实测值。」
- **引用来源**：`docs/interfaces/routing.md:2085`（M7 变更记录）
- **证据入口**：`ANALYSIS-REPORT.md`、`FROZEN-REPAIR-HYPOTHESIS.md`、`pre-run-freeze.json`；目录存在，顶层文件 9 个，`post-run-integrity.json` 不存在
- **有效性状态**：`ANALYSIS-REPORT.md:7`「预登记 16 runs；完成 16 VALID、0 INVALID。每个 knee run 1000 measured，每个 burst run 1440 measured；每次预热 200。」；`ANALYSIS-REPORT.md:8`「全矩阵失败/拒绝 0、未完成 0」。**该轮的结论段（是否判 FAIL 及回退幅度）本次未回读 → 待核实**
- **判定依据**：上述原文（文件:行）＋ 2026-10-03 只读扫描

### 11. `experiments/MOCK-ROUTING-DIAGNOSTIC-20261002-v9/`
- **实验路径**：`experiments/MOCK-ROUTING-DIAGNOSTIC-20261002-v9/`
- **目的**：`ANALYSIS-REPORT.md:3`（同 v8 口径：仅 Mock、缓存关闭、TTFT 取客户端 first-visible-content、TPOT 取 completed Mock `decode_wall_ms / output_work_units`）
- **引用来源**：`docs/interfaces/routing.md:2085`
- **证据入口**：`ANALYSIS-REPORT.md`、`FROZEN-REPAIR-HYPOTHESIS.md`、`pre-run-freeze.json`；目录存在，顶层文件 9 个，`post-run-integrity.json` 不存在
- **有效性状态**：`ANALYSIS-REPORT.md:7`「预登记 24 runs；完成 24 VALID、0 INVALID。heterogeneous-knee 每 run 3000 measured / 200 warmup; hotspot-burst-recovery 每 run 2880 measured / 200 warmup.」；`:8`「全矩阵失败/拒绝 0、未完成 0」。**该轮的结论段本次未回读 → 待核实**
- **判定依据**：上述原文（文件:行）＋ 2026-10-03 只读扫描

### 12. `experiments/MOCK-ROUTING-DIAGNOSTIC-20261002-v10/`
- **实验路径**：`experiments/MOCK-ROUTING-DIAGNOSTIC-20261002-v10/`
- **目的**：`ANALYSIS-REPORT.md:3` 同族口径；该目录也是 v11 报告所称「v10 degradation」的调查对象
- **引用来源**：`experiments/MOCK-ROUTING-DIAGNOSTIC-20261002-v10-HYPOTHESIS.md:55`；`experiments/MOCK-ROUTING-DIAGNOSTIC-20261002-v10/FROZEN-REPAIR-HYPOTHESIS.md:55`
- **证据入口**：`ANALYSIS-REPORT.md`、`FROZEN-REPAIR-HYPOTHESIS.md`、`pre-run-freeze.json`；目录存在，顶层文件 7 个，`post-run-integrity.json` 不存在
- **有效性状态**：`ANALYSIS-REPORT.md:5`「Registered / observed runs: 36 / 7; valid: 6; invalid/incomplete: 1.」；`:6`「Formal decision: **FAIL**. The preregistered schedule stopped at the first incomplete run; `weighted_cost` remains production default.」；`:7`「Run 7 was interrupted before loadgen completion; its partial gateway/Mock logs are retained. It has no final request CSV, so error counts and latency percentiles are unknown. The one-attempt rule forbids replay; the 29 remaining runs were skipped.」
- **判定依据**：上述原文（文件:行）＋ 2026-10-03 只读扫描

### 13. `experiments/MOCK-ROUTING-DIAGNOSTIC-20261002-v11/`
- **实验路径**：`experiments/MOCK-ROUTING-DIAGNOSTIC-20261002-v11/`
- **目的**：`FINAL-REPORT.md:1`「RouteCache Gateway v10 degradation investigation and v11 Mock result」；`:9` 说明 v10 中唯一受控的队列模式对比是 heterogeneous rep1 的策略 C/D（仅 `routing.service_curve.ttft_queue_mode` 不同）
- **引用来源**：`experiments/MOCK-ROUTING-DIAGNOSTIC-20261002-v11/FINAL-REPORT.md:75,76,77`（本目录自引的复现命令 `run-formal-v11.ps1`）；近期报告中未见到对它的外部路径引用
- **证据入口**：`FINAL-REPORT.md`、`SHADOW-REPORT.md`、`ROOT-CAUSE-EVIDENCE-AND-REPAIR-HYPOTHESIS.md`、`run-formal-v11.ps1`；目录存在，顶层文件 10 个，`pre-run-freeze.json` 存在，`post-run-integrity.json` 不存在
- **有效性状态**：`FINAL-REPORT.md:3`「**Decision: performance gate failed. Keep `weighted_cost` as the default and stop this experiment.**」；同段记载 repeat 1 generated TPOT P99 −3.10%、repeat 2 +3.18%、repeat 3 +2.27%（均在登记的 +5% 容差内），但三轮 TTFT P99 均差于 `weighted_cost`，故主判据不达标；「The burst and low-load scenes were therefore not run and remain unverified.」；`:7`「The v10 registered matrix contained 36 runs. Seven were attempted: six valid and one interrupted.」
- **判定依据**：上述原文（FINAL-REPORT.md:1,3,5,7,9）＋ 2026-10-03 只读扫描

### 14. `experiments/MOCK-ROUTING-GENERALIZATION-20261001/`
- **实验路径**：`experiments/MOCK-ROUTING-GENERALIZATION-20261001/`
- **目的**：待核实（本目录 `MOCK-ROUTING-GENERALIZATION-REPORT.md` 未回读正文）
- **引用来源**：`experiments/MOCK-ROUTING-GENERALIZATION-20261001/MOCK-ROUTING-GENERALIZATION-REPORT.md:63`「- 最终代码/配置/二进制与两批 burst trace 的 SHA-256、正式顺序及有效性条件分别记录在 `pre-run-freeze.json` 和 `experiments/MOCK-ROUTING-GENERALIZATION-20261001-v2/pre-run-freeze.json`……」
- **证据入口**：`FROZEN-DESIGN.md`、`MOCK-ROUTING-GENERALIZATION-REPORT.md`、`pre-run-freeze.json`；目录存在，顶层文件 3 个，`post-run-integrity.json` 不存在
- **有效性状态**：见同族目录 `MOCK-ROUTING-GENERALIZATION-20261001-v2/FROZEN-DESIGN.md:8` 对其的记载「旧目录 12 个计划 run 中，`heterogeneous-knee` 6/6 有效。`burst-hotspot-recovery` 6/6 保留为 INVALID，原因一致：PowerShell 把整型 `at_ms` 写为 JSON 浮点数（例如 `10000.0`），loadgen 的 `TraceRecord.at_ms` 严格要求整数，故请求未进入网关。」
- **判定依据**：上述原文（FROZEN-DESIGN.md:8；REPORT.md:63）

### 15. `experiments/MOCK-ROUTING-GENERALIZATION-20261001-v2/`
- **实验路径**：`experiments/MOCK-ROUTING-GENERALIZATION-20261001-v2/`
- **目的**：`FROZEN-DESIGN.md:1`「Mock 路由泛化验证：修正后的突发确认集」；`:4`「本目录只确认该版本原先因轨迹生成器 JSON 数字类型错误而 INVALID 的突发场景。」；`:8`「修复只将生成轨迹时间取整为整数；有效性门和后端参数不变。」；`:10` 使用新 seed `20261023` 与新 trace，每 run 480 measured + 200 warmup
- **引用来源**：`experiments/MOCK-ROUTING-GENERALIZATION-20261001/MOCK-ROUTING-GENERALIZATION-REPORT.md:63`
- **证据入口**：`FROZEN-DESIGN.md`、`pre-run-freeze.json`；目录存在，顶层文件 2 个，`post-run-integrity.json` 不存在
- **有效性状态**：`FROZEN-DESIGN.md:3`「状态：确认性 run 前冻结。」→ **确认性 run 的结果本次未回读 → 待核实**
- **判定依据**：上述原文（FROZEN-DESIGN.md:1,3,4,8,10）

### 16. `experiments/MOCK-CACHE-STREAM-DIAGNOSTIC-20261002-v1/`
- **实验路径**：`experiments/MOCK-CACHE-STREAM-DIAGNOSTIC-20261002-v1/`
- **目的**：`FINAL-REPORT.md:1`「RouteCache 缓存、流式回放与 Mock 生成耗时诊断 v1」；`:3`「范围：隔离本地 Mock；不涉及实机、收费外部服务或生产缓存。」；`docs/interfaces/tooling.md:665` 登记其为独立本地 Mock 诊断工具与证据目录（`run-path.py --prepare-only` / `--path <A-F> --repeat <n>`），`:712` 登记六路径层级判据、源/配置/二进制冻结与原始哈希索引
- **引用来源**：`docs/interfaces/tooling.md:665,712`
- **证据入口**：`FINAL-REPORT.md`、`PROTOCOL-AUDIT.md`；目录存在，顶层文件 10 个，顶层无 `pre-run-freeze.json`（引用文本所称冻结与哈希索引在目录内另有承载，本次未逐文件核对）；`post-run-integrity.json` 不存在
- **有效性状态**：`FINAL-REPORT.md:7`「……**所有初次探针只保留作实现调试原始证据，均不通过实验有效性门，不进入收益结论**。正式 1000 样本轮次没有启动。」；`:9` 四路原始探针均 HTTP 200、8/8 request ID 唯一并可与网关访问日志对上、4/4 实际生成请求与 Mock 阶段日志对上，但「这些只作实现调试线索；因实验有效性偏离，不视为本轮路径门通过」；`docs/interfaces/tooling.md:712`「L3 依赖就绪失败的路径必须保留为无性能结果；回放吞吐不可记作生成 TPOT。」
- **判定依据**：上述原文（FINAL-REPORT.md:1,3,7,9；tooling.md:665,712）

### 17. `experiments/MOCK-CACHE-STREAM-DIAGNOSTIC-20261002-v2-local-l3/`
- **实验路径**：`experiments/MOCK-CACHE-STREAM-DIAGNOSTIC-20261002-v2-local-l3/`
- **目的**：`SETUP-REPORT.md:1`「L3 本地依赖隔离启动记录 v2」；`:3`「此目录是 v1 路径 smoke 之后的**依赖启动尝试**，不是六路径性能矩阵。」；`:7` 使用本机真实 llama.cpp embedding/reranker 与真实 Qdrant 1.15.1，绑定隔离端口
- **引用来源**：`docs/interfaces/tooling.md:665`
- **证据入口**：`SETUP-REPORT.md`、`setup-evidence.json`、`setup-raw-manifest.json`、`index-setup.py`、`runtime/`；目录存在，顶层文件 8 个，顶层无 `pre-run-freeze.json` / `post-run-integrity.json`
- **有效性状态**：`SETUP-REPORT.md:12`「创建专属 collection `routecache-l3-diag-v2` 时，Qdrant 返回 HTTP 500：`Service internal error: 系统找不到指定的路径。(os error 3)`。集合没有创建成功。」；`:13`「Gateway D/E 路径尚未启动；没有缓存条目、语义命中或请求延迟数据，正式性能矩阵未开始。」；`:20`「**状态：**……Qdrant 创建 collection 失败，故未得到 L3 HIT/MISS 的 HTTP 证据。没有正式样本，不计算任何分位数或收益。」
- **判定依据**：上述原文（SETUP-REPORT.md:1,3,7,12,13,20）

### 18. `experiments/MOCK-CACHE-STREAM-DIAGNOSTIC-20261002-v17/`
- **实验路径**：`experiments/MOCK-CACHE-STREAM-DIAGNOSTIC-20261002-v17/`
- **目的**：`STATUS.md:5`「This is a mechanism diagnostic only. It is not a performance campaign.」
- **引用来源**：`experiments/MOCK-CACHE-STREAM-DIAGNOSTIC-20261002-v18/D-CHAIN-REVIEW.md:61`「……v17 的完整 A–F 与 D/E 请求索引在 `experiments/MOCK-CACHE-STREAM-DIAGNO…`」（该行在本文件中被引用为 v17 的请求索引入口）
- **证据入口**：`STATUS.md`；目录存在，顶层文件 8 个，顶层无 `pre-run-freeze.json` / `post-run-integrity.json`
- **有效性状态**：`STATUS.md:5`「Formal load samples, three independent repetitions, benefit validity gates, and stop conditions were **not** frozen or run. No 30%/20% claim is made.」；`:7`「The v17 real-L3 config explicitly sets `cache.l3.stage1.enabled=false`……Results under this ablation do not establish the default Stage 1 behavior.」；`:13-14` 路径 A、B 的 short/long 机制检查均为 Pass
- **判定依据**：上述原文（STATUS.md:5,7,13,14；v18/D-CHAIN-REVIEW.md:61）

### 19. `experiments/PREDICTION-DECODE-LOAD-COMPAT-20261001/`
- **实验路径**：`experiments/PREDICTION-DECODE-LOAD-COMPAT-20261001/`
- **目的**：`IMPLEMENTATION-AND-VALIDATION-REPORT.md:75`「- New experiment: `experiments/PREDICTION-DECODE-LOAD-COMPAT-20261001/` with freeze, hashes, raw records and reports.」
- **引用来源**：`experiments/PREDICTION-DECODE-LOAD-COMPAT-20261001/IMPLEMENTATION-AND-VALIDATION-REPORT.md:75`（自引）
- **证据入口**：`IMPLEMENTATION-AND-VALIDATION-REPORT.md`、`PREDICTION-COMPARISON-REPORT.md`、`ROUTE-AB-REPORT.md`、`ROUTING-OPPORTUNITY-ANALYSIS.md`、`pre-run-freeze.json`；目录存在，顶层文件 9 个，`post-run-integrity.json` 不存在
- **有效性状态**：`ROUTE-AB-REPORT.md:3`「Run validity: **8/8**; source/binary/input identity: **PASS**; stable routed improvement: **NO / NOT ESTABLISHED**.」；`:5` 判据「Stable improvement requires both repeats of each load tier to improve the same P95 metric by at least 5%, while neither metric worsens by more than 5%, with 8/8 valid runs and zero errors/incomplete.」
- **判定依据**：上述原文（ROUTE-AB-REPORT.md:3,5；IMPLEMENTATION-AND-VALIDATION-REPORT.md:75）

### 20. `experiments/PREDICTION-DECODE-LOAD-UNIT-20261001/`
- **实验路径**：`experiments/PREDICTION-DECODE-LOAD-UNIT-20261001/`
- **目的**：待核实
- **引用来源**：`experiments/PREDICTION-DECODE-LOAD-UNIT-RESERVED-BACKLOG-20261001/IMPLEMENTATION-AND-VALIDATION-REPORT.md:65`「- Existing earlier attempt (retained, not overwritten): `experiments/PREDICTION-DECODE-LOAD-UNIT-20261001/`」
- **证据入口**：`PREDICTION-COMPARISON-REPORT.md`、`pre-run-freeze.json`；目录存在，顶层文件 4 个，无顶层 `.md` 以外报告（顶层 `.md` 仅 `PREDICTION-COMPARISON-REPORT.md`），`post-run-integrity.json` 不存在
- **有效性状态**：待核实（引用文本只说明它是「保留、未被覆盖」的早期尝试）
- **判定依据**：2026-10-03 只读扫描 ＋ 上述引用行原文

### 21. `experiments/PREDICTION-DECODE-LOAD-UNIT-RESERVED-BACKLOG-20261001/`
- **实验路径**：`experiments/PREDICTION-DECODE-LOAD-UNIT-RESERVED-BACKLOG-20261001/`
- **目的**：待核实（本目录含 `DISPATCH-ROOT-CAUSE-ANALYSIS.md`、`IMPLEMENTATION-AND-VALIDATION-REPORT.md`、`PREDICTION-COMPARISON-REPORT.md`，本次只回读了其第 21、65 行的引用句）
- **引用来源**：`experiments/PREDICTION-DECODE-LOAD-UNIT-RESERVED-BACKLOG-20261001/IMPLEMENTATION-AND-VALIDATION-REPORT.md:21,65`（自引）
- **证据入口**：上述三份 `.md`、`pre-run-freeze.json`；目录存在，顶层文件 6 个，`post-run-integrity.json` 不存在
- **有效性状态**：待核实
- **判定依据**：2026-10-03 只读扫描

### 22. `experiments/sensitivity/`
- **实验路径**：`experiments/sensitivity/`
- **目的**：`README.md:1`「Post-audit sensitivity matrix」；`:2-6`「This runner creates a new output root. It will not write under the frozen `E:\竞赛\phase1\runs` legacy data. Every face has its own raw request CSV, loadgen summary, launch manifest, and aggregated `matrix-summary.json`. Failed faces keep their logs and partial CSV files.」；`:10-12` 冻结因子表（backend heterogeneity：homogeneous / mild / legacy）
- **引用来源**：`docs/archive/AUDIT-FIX-PLAN.md:80`；`docs/archive/DECISION-PROVENANCE-SMOKE.md:37,38,46`；`docs/archive/MILD-TAIL-ROOT-CAUSE-AND-CACHE-PLAN.md:150`；`docs/archive/POST-AUDIT-VALIDATION.md:148`；`docs/archive/SECOND-ROUND-AUDIT.md:54`；`docs/archive/SECOND-ROUND-SMOKE-REPORT.md:96,99`；`experiments/sensitivity/README.md:40,44`
- **证据入口**：`README.md`、`paired_tpot.py`、`run_matrix.ps1`、`summarize_matrix.py`、`validate_decision_provenance.py`、`validate_trace_balance.py`；目录存在，顶层文件 6 个，顶层无 `pre-run-freeze.json` / `post-run-integrity.json`
- **有效性状态**：待核实（本次未回读矩阵结果）
- **判定依据**：上述原文（README.md:1,2-6,10-12）＋ 2026-10-03 只读扫描

## 扫描到但不作为实验目录登记的名称

以下名称在本次扫描中出现在 `experiments/` 引用里，但**不是**存在的实验目录，或属于工具/文件而非实验目录，故不单独登记：

- `exp-YYYYMMDD-NN-`：**目录不存在**（`MISSING`）。出现在 `docs/PROJECT_STRUCTURE.md:51`、`docs/archive/legacy-experiment-layout-20261003.md:41`，是命名规则示例。
- `ROUTING-TPOT-FOUR-CELL-V2-REPLAY`：**目录不存在**（`MISSING`）。出现在 `experiments/ROUTECACHE-CAMPAIGN-20261003/README.md:20`，是 README 建议「另建一个全新 replay 目录、不要重跑进已保存 `runs/`」用的占位名。
- 被引用但属**文件**而非实验目录：`experiments/EVIDENCE-INDEX-20260930.md`（`docs/archive/README.md:40`、`docs/governance/2026-10-03-directory-reorganization.md:65,98`）、`docs/archive/legacy-experiment-layout-20261003.md`（`docs/PROJECT_STRUCTURE.md:25,51`、`docs/governance/2026-10-03-directory-reorganization.md:58,91`）、`experiments/live-fanout-http-check-20260930.json`（`docs/archive/FIRST-BATCH-HANDOFF-20260930.md:17`、`experiments/EVIDENCE-INDEX-20260930.md:18`）、`experiments/WORKTREE-SNAPSHOT-20260930.json`（`docs/archive/FIRST-BATCH-HANDOFF-20260930.md:28`）、`experiments/prediction-guard-enforce-config-check-20261001.json`（`docs/archive/FIRST-BATCH-HANDOFF-20260930.md:40`、`experiments/EVIDENCE-INDEX-20260930.md:19`）。
- `experiments/MOCK-CACHE-STREAM-DIAGNOSTIC-20261002-v18/`：目录**存在**（顶层文件 7 个，含 `D-CHAIN-REVIEW.md`），但本次扫描中它只作为**引用来源**出现（`D-CHAIN-REVIEW.md:61` 引用 v17），自身未被近期报告以 `experiments/...` 形式引用，故未登记为条目。
- `experiments/MOCK-ROUTING-REPAIR-HYPOTHESIS-20261002.md`、`experiments/MOCK-ROUTING-SAMPLE-EXPANSION-DESIGN-20261002.md`、`experiments/MOCK-ROUTING-DIAGNOSTIC-20261002-v10-HYPOTHESIS.md`：均为 `experiments/` 顶层的**单文件**（不是目录），已被引用（`docs/interfaces/tooling.md:45` 等），不按实验目录登记。

## 本次扫描未命中的位置

- 仓库根 `README.md`：未扫描到 `experiments/` 路径引用。
- `docs/deliverables/`：该目录下的 `.md` 文件中未扫描到 `experiments/` 路径引用。
