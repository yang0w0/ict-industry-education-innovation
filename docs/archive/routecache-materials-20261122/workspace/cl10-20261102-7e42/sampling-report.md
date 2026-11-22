# cl10 等距抽样 15 档 D/O 阶段报告（60 s screen）

运行根：`workspace/cl10-20261102-7e42`；顺序：300→20，步长 20，共 15 档，每档 D/O 各一次。
协议：`protocol.json`（cl-sampling-v2）；身份：`controller-identity-v1.json`；准入：`c/concurrency-admission.json`；签名回执：`c/c-signing-receipt-batch-20261102T142203.json`。

## 1. 全部采样点结果表

| C | D有效 | O有效 | D granted | O granted | D成功 | O成功 | D 429 | O 429 | D 503 | O 503 | D未派发 | O未派发 | D在途max | O在途max | 公共k | NEW k | TTFT D | TTFT O | TTFT改善 | NEW D | NEW O | NEW改善 | 裁决 | 原因 | 计费s | 证据 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 300 | False | False | 9643 | 13463 | 4843 | 1824 | 0 | 11089 | 4800 | 550 | 4757 | 937 | 293 | 300 | — | — | — | — | — | — | — | — | INVALID | D:503x4800(Mock冻结上限)；O:429x11089+503x550(网关队列/等待) | 140 | main/pair-c300-v1.json |
| 280 | False | False | 8935 | 13301 | 4842 | 1944 | 0 | 10755 | 4093 | 602 | 5465 | 1099 | 276 | 280 | — | — | — | — | — | — | — | — | INVALID | D:503x4093(Mock冻结上限)；O:429x10755+503x602(网关队列/等待) | 140 | main/pair-c280-v1.json |
| 260 | False | False | 8152 | 13210 | 4846 | 2061 | 0 | 10534 | 3306 | 615 | 6248 | 1190 | 257 | 260 | — | — | — | — | — | — | — | — | INVALID | D:503x3306(Mock冻结上限)；O:429x10534+503x615(网关队列/等待) | 140 | main/pair-c260-v1.json |
| 240 | False | False | 7246 | 12528 | 4846 | 1743 | 0 | 10128 | 2400 | 657 | 7154 | 1872 | 240 | 240 | — | — | — | — | — | — | — | — | INVALID | D:503x2400(Mock冻结上限)；O:429x10128+503x657(网关队列/等待) | 140 | main/pair-c240-v1.json |
| 220 | False | False | 6144 | 12231 | 4844 | 1852 | 0 | 9659 | 1300 | 720 | 8256 | 2169 | 220 | 220 | — | — | — | — | — | — | — | — | INVALID | D:503x1300(Mock冻结上限)；O:429x9659+503x720(网关队列/等待) | 140 | main/pair-c220-v1.json |
| 200 | True | False | 4843 | 12048 | 4843 | 2042 | 0 | 9313 | 0 | 693 | 9557 | 2352 | 200 | 200 | — | — | — | — | — | — | — | — | INVALID | O:429x9313+503x693(网关队列/等待) | 140 | main/pair-c200-v1.json |
| 180 | True | False | 4356 | 11550 | 4356 | 2107 | 0 | 8784 | 0 | 659 | 10044 | 2850 | 180 | 180 | — | — | — | — | — | — | — | — | INVALID | O:429x8784+503x659(网关队列/等待) | 140 | main/pair-c180-v1.json |
| 160 | True | False | 3867 | 8446 | 3867 | 318 | 0 | 8000 | 0 | 128 | 10533 | 5954 | 160 | 160 | — | — | — | — | — | — | — | — | INVALID | O:429x8000+503x128(网关队列/等待)+监控/关闭链+来源/身份/控制归账 | 140 | main/pair-c160-v1.json |
| 140 | True | False | 3387 | 10724 | 3387 | 2525 | 0 | 7421 | 0 | 778 | 11013 | 3676 | 140 | 140 | — | — | — | — | — | — | — | — | INVALID | O:429x7421+503x778(网关队列/等待) | 140 | main/pair-c140-v1.json |
| 120 | True | False | 2908 | 8666 | 2908 | 2076 | 0 | 5802 | 0 | 788 | 11492 | 5734 | 120 | 120 | — | — | — | — | — | — | — | — | INVALID | O:429x5802+503x788(网关队列/等待) | 140 | main/pair-c120-v1.json |
| 100 | True | False | 2422 | 7502 | 2422 | 2314 | 0 | 4344 | 0 | 844 | 11978 | 6898 | 100 | 100 | — | — | — | — | — | — | — | — | INVALID | O:429x4344+503x844(网关队列/等待) | 140 | main/pair-c100-v1.json |
| 80 | True | False | 1932 | 2932 | 1932 | 2128 | 0 | 0 | 0 | 804 | 12468 | 11468 | 80 | 80 | — | — | — | — | — | — | — | — | INVALID | O:503x804(网关队列/等待) | 140 | main/pair-c080-v1.json |
| 60 | True | False | 1450 | 0 | 1450 | 0 | 0 | 0 | 0 | 0 | 12950 | — | 60 | — | — | — | — | — | — | — | — | — | INVALID | O 臂在实测前被主机资源门阻断（granted=0, started=false, planned_unrun=14400）；来源身份报错是未启动实测阶段的伴随现象；非网关容量失败 | 140 | main/pair-c060-v1.json |
| 40 | True | False | 1038 | 0 | 1038 | 0 | 0 | 0 | 0 | 0 | 13362 | — | 40 | — | — | — | — | — | — | — | — | — | INVALID | O 臂在实测前被主机资源门阻断（granted=0, started=false, planned_unrun=14400）；来源身份报错是未启动实测阶段的伴随现象；非网关容量失败 | 140 | main/pair-c040-v1.json |
| 20 | True | False | 1075 | 0 | 1075 | 0 | 0 | 0 | 0 | 0 | 13325 | — | 20 | — | — | — | — | — | — | — | — | — | INVALID | O 臂在实测前被主机资源门阻断（granted=0, started=false, planned_unrun=14400）；来源身份报错是未启动实测阶段的伴随现象；非网关容量失败 | 140 | main/pair-c020-v1.json |

说明：成功数 = granted − failures（200 完整）；— 表示该值无效或未计算，不写 0。D 的 503 是冻结 Mock `max-inflight=200` 的真实拒绝；O 的 429/503 是网关队列满/等待超时的真实结果。

## 2. 有效 PASS 集合

- PASS：无
- FAIL：无
- INVALID：C=20, C=40, C=60, C=80, C=100, C=120, C=140, C=160, C=180, C=200, C=220, C=240, C=260, C=280, C=300
- INSUFFICIENT：无
- 未激活/未完成：无
- 未测：无

## 3. 采样点中的最小成功并发

**没有 PASS，因此不能报告最小成功并发，也不编造并发值。**

## 4. 采样点中的最大成功并发

**没有 PASS，因此不能报告最大成功并发。**

## 5. INVALID、样本不足和未启动点

- INVALID：C=20, C=40, C=60, C=80, C=100, C=120, C=140, C=160, C=180, C=200, C=220, C=240, C=260, C=280, C=300。保留完整原因与原始计数；不用成功子集计算达标结论，也不当作容量已排除。
- INSUFFICIENT：无（每档公共样本均达到 40/20 下限，或该档已被判 INVALID）。
- 未启动：无
- 未测：无
- 特别说明：C=20/40/60 的 O 窗口已激活并计费，但实测阶段未启动（started=false，granted=0，planned_unrun=14400），原因是 `start_reranker` 处主机资源门；这属于 INVALID 的主机资源门，不是“未启动点”，也不是网关容量失败。
- 特别说明：C=160 的 O 臂在关闭链逻辑扫描时触发 monitor_exception（qdrant wal/first-index 消失）；全部原始实例已退出且未被强杀，该臂同时保留真实 429/503 计数，整体仍为 INVALID。

## 6. 值得进一步细化的边界区间与预算

本阶段没有任何有效 PASS，故没有可细化的成功边界；若后续获准继续，应先复核 O 臂在中低并发（尤其 C=20..100）的 TTFT/NEW 指标与失败归因，而不是扩展采样。

## 7. 预算与证据

- 计费：本轮新增 2100 秒；账本末行 charged_total_seconds=12430；硬上限 86400 秒；cl9 承接 10330 秒（含 5670 秒 carryover，未退款）。
- 本轮 30 个名义窗口按 70 秒/窗口估算 2100 秒；启动、预热、排空、审计另计墙钟时间。
- cl9 封存：最后完整配对 C=15（有效 FAIL），账本末行 10330 秒；c192 配对 INVALID；c191-d 有效但未配对；c191-o 未激活、零计费；stale lock 保留并记录。cl9 文件未被改写。
- 预检事故：首次启动因 budget-plan 缺 `aggregate_early_bytes` 在激活前失败，20 个臂零计费、零服务、零 HTTP；134 个未激活尝试记录已归档至 `main/preflight-fail-20261102T1419/`，补齐字段后重新完成 C 审阅、准入与 30 个签名；此事故不构成重试刷通过。
- 生命周期：C=160 的 O 臂因 monitor_exception 触发冻结的保守停止；核实全部实例退出、未被强杀、端口释放后，从 C=140 继续；C=60/C=40/C=20 的 O 臂再次被主机资源门阻断，逐档确认后继续。未热改监控、阈值、门或任何原始回执，ENOENT 未被泛化放行。
- 归因修正：C=160-O 的 `resources_valid=false` 由监控异常引起，已在派生表与 `main/attribution-correction-c160-o.json` 中更正为监控/关闭链失败，不写作主机资源门。

## 8. 必须明确的限制

- 等距抽样只能确定“已测采样点中的极值”；未采样整数仍未测。
- 不能假设性能单调或成功区间连续。
- 存在 INVALID 时，不能宣称未知档已排除。
- 没有 PASS 就如实报告，不编造并发值。
- 60 秒 screen 不等于 600 秒三轮正式验收。
- Mock 工作单位不是真实模型 token/TPOT。

## 9. 逐档证据路径

- C=300：pair `workspace/cl10-20261102-7e42\main\pair-c300-v1.json`；D `workspace/cl10-20261102-7e42\batches\c300-d\independent-review.json`；O `workspace/cl10-20261102-7e42\batches\c300-o\independent-review.json`；签名 `workspace/cl10-20261102-7e42\c\c-signing-receipt-batch-20261102T142359.json`
- C=280：pair `workspace/cl10-20261102-7e42\main\pair-c280-v1.json`；D `workspace/cl10-20261102-7e42\batches\c280-d\independent-review.json`；O `workspace/cl10-20261102-7e42\batches\c280-o\independent-review.json`；签名 `workspace/cl10-20261102-7e42\c\c-signing-receipt-batch-20261102T142614.json`
- C=260：pair `workspace/cl10-20261102-7e42\main\pair-c260-v1.json`；D `workspace/cl10-20261102-7e42\batches\c260-d\independent-review.json`；O `workspace/cl10-20261102-7e42\batches\c260-o\independent-review.json`；签名 `workspace/cl10-20261102-7e42\c\c-signing-receipt-batch-20261102T142955.json`
- C=240：pair `workspace/cl10-20261102-7e42\main\pair-c240-v1.json`；D `workspace/cl10-20261102-7e42\batches\c240-d\independent-review.json`；O `workspace/cl10-20261102-7e42\batches\c240-o\independent-review.json`；签名 `workspace/cl10-20261102-7e42\c\c-signing-receipt-batch-20261102T143335.json`
- C=220：pair `workspace/cl10-20261102-7e42\main\pair-c220-v1.json`；D `workspace/cl10-20261102-7e42\batches\c220-d\independent-review.json`；O `workspace/cl10-20261102-7e42\batches\c220-o\independent-review.json`；签名 `workspace/cl10-20261102-7e42\c\c-signing-receipt-batch-20261102T143716.json`
- C=200：pair `workspace/cl10-20261102-7e42\main\pair-c200-v1.json`；D `workspace/cl10-20261102-7e42\batches\c200-d\independent-review.json`；O `workspace/cl10-20261102-7e42\batches\c200-o\independent-review.json`；签名 `workspace/cl10-20261102-7e42\c\c-signing-receipt-batch-20261102T144107.json`
- C=180：pair `workspace/cl10-20261102-7e42\main\pair-c180-v1.json`；D `workspace/cl10-20261102-7e42\batches\c180-d\independent-review.json`；O `workspace/cl10-20261102-7e42\batches\c180-o\independent-review.json`；签名 `workspace/cl10-20261102-7e42\c\c-signing-receipt-batch-20261102T144456.json`
- C=160：pair `workspace/cl10-20261102-7e42\main\pair-c160-v1.json`；D `workspace/cl10-20261102-7e42\batches\c160-d\independent-review.json`；O `workspace/cl10-20261102-7e42\batches\c160-o\independent-review.json`；签名 `workspace/cl10-20261102-7e42\c\c-signing-receipt-batch-20261102T144834.json`
- C=140：pair `workspace/cl10-20261102-7e42\main\pair-c140-v1.json`；D `workspace/cl10-20261102-7e42\batches\c140-d\independent-review.json`；O `workspace/cl10-20261102-7e42\batches\c140-o\independent-review.json`；签名 `workspace/cl10-20261102-7e42\c\c-signing-receipt-batch-20261102T145346.json`
- C=120：pair `workspace/cl10-20261102-7e42\main\pair-c120-v1.json`；D `workspace/cl10-20261102-7e42\batches\c120-d\independent-review.json`；O `workspace/cl10-20261102-7e42\batches\c120-o\independent-review.json`；签名 `workspace/cl10-20261102-7e42\c\c-signing-receipt-batch-20261102T145735.json`
- C=100：pair `workspace/cl10-20261102-7e42\main\pair-c100-v1.json`；D `workspace/cl10-20261102-7e42\batches\c100-d\independent-review.json`；O `workspace/cl10-20261102-7e42\batches\c100-o\independent-review.json`；签名 `workspace/cl10-20261102-7e42\c\c-signing-receipt-batch-20261102T150133.json`
- C=80：pair `workspace/cl10-20261102-7e42\main\pair-c080-v1.json`；D `workspace/cl10-20261102-7e42\batches\c080-d\independent-review.json`；O `workspace/cl10-20261102-7e42\batches\c080-o\independent-review.json`；签名 `workspace/cl10-20261102-7e42\c\c-signing-receipt-batch-20261102T150524.json`
- C=60：pair `workspace/cl10-20261102-7e42\main\pair-c060-v1.json`；D `workspace/cl10-20261102-7e42\batches\c060-d\independent-review.json`；O `workspace/cl10-20261102-7e42\batches\c060-o\independent-review.json`；签名 `workspace/cl10-20261102-7e42\c\c-signing-receipt-batch-20261102T150926.json`
- C=40：pair `workspace/cl10-20261102-7e42\main\pair-c040-v1.json`；D `workspace/cl10-20261102-7e42\batches\c040-d\independent-review.json`；O `workspace/cl10-20261102-7e42\batches\c040-o\independent-review.json`；签名 `workspace/cl10-20261102-7e42\c\c-signing-receipt-batch-20261102T151552.json`
- C=20：pair `workspace/cl10-20261102-7e42\main\pair-c020-v1.json`；D `workspace/cl10-20261102-7e42\batches\c020-d\independent-review.json`；O `workspace/cl10-20261102-7e42\batches\c020-o\independent-review.json`；签名 `workspace/cl10-20261102-7e42\c\c-signing-receipt-batch-20261102T152148.json`
