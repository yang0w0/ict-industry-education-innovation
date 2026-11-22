# 增量独立准入与指标 QA（2026-11-13）

本轮完成新 881 文件组合身份核实、旧四 Mock 网关 B 对照独立复算，以及 **原封不动的 formal_bridge.py 副本 evaluate 实跑 15 组样例**。正式准入仍为 **NO_GO**。无正式负载、无原生服务、无编译、无账本或授权标记写入。

本轮最终证据为 `run-02/RECEIPT.json`；`run-01/` 保留。原先 acceptance 根目录的 48 文件冻结交付不变，仍可运行其 `verify_delivery.py` 校验。本次新增文件全部在 `qa-20261113-02/`。

```powershell
python -B 'workspace/routecache-parallel-20261113\acceptance\qa-20261113-02\run_qa.py'
```

每次建立独立新目录，标准库即可运行。完整 QA 约 5 秒；仅读取已闭合的旧数据和新封存元数据/二进制，唯一子进程是本目录的离线 Python evaluate 副本。`performance-window.json` 当时为 `ACTIVE`、`routing-wc08-screen-02`，本线没有占用或改变该窗口，也没有复算仍活动的新轮原始数据。

冻结文件清单见 `DELIVERY-SHA256.json`，可用同目录 `python -B verify_qa.py` 只读校验；以后新增的复跑目录不改变这份冻结清单。

## 新组合身份

| 对象 | 本线实际核对 |
|---|---|
| `handoff/sealed-answer-combination-01/source.zip` | SHA256 `603362b119fc5b620e40009c4c5f5d0f35242573eafa22fe6107e82a6f0b66e4`，ZIP 中 881 个非目录成员，无同名重复 |
| `FILES-SHA256.json` | SHA256 `edd0c3caf0d0af40f2fe31e5bd33e352f0130763fb2838fa3d83f06574cae5a1`，881 项 |
| `build-integrated-answer-v1/gateway.exe` | SHA256 `909d475b76a16017fd8ac45b65b715c80f8d78bb05a721f6c307bcd93fd2f3d0` |

详细绑定在 `run-02/LATEST-IDENTITY.json`，封存 SEALED/FILES/INTEGRATION/BUILD/RACE/FROZEN-WC08 元数据的字节副本在 `run-02/sealed-reference/`。只核对 ZIP、map 和 binary 文件身份及计数，活动原生窗口中未另行解压逐成员重算。Go/build/structure/race PASS 为原线收据内容，本线未重跑；E2E/泛化与最终全配置资格未独立成立。新轮在进行，不能把旧收据的 native NOT_RUN 当作永久实时状态，也不能把旧 B 数字移植给该新版本。

## B 对照独立复算

源为 `routecache-origin-routing-goal-20261113-01/runs/combination-target-01/05-B,06-R1,07-R1,08-B`，四臂均为旧 `a78aa17387b2f80a86a3d76479f7d80e4eb309693d1d3c1d97e52321e7f6f822`、C32/60 秒。B 为四 Mock、缓存关闭、round_robin 的网关；**不是正式双后端直连 D**。

| 对照 | TTFT P99 B→C500（ms） | 降幅 | 全请求均值 TPOT 降幅 | 40/30 代理判据 |
|---|---|---:|---:|---|
| 05-B / 06-R1 | 430.419759 → 402.940150 | 6.384374% | 44.228430% | 未达到 |
| 08-B / 07-R1 | 430.564451 → 407.563200 | 5.342116% | 44.213778% | 未达到 |
| 池化，仅供描述 | 430.565081 → 407.051050 | 5.461203% | 44.221117% | 未达到 |

B 的全部 1940 请求、C500 的全部 3376 请求均纳入；TPOT 均值为 `13.44000726763536 → 7.49668592706273` ms/Mock 工作单位。C500 两臂 HIT 零值分别 585、586，共 1171，全部计入请求分母。逐请求 ID/raw 集合、单位、原生分位/均值、TPOT/latency/decode 公式均核对通过。

池化 40% TTFT 阈值 `258.3390486` ms，超过者 **741/3376**；逐对分别为 `373/1687`、`368/1689`，与原 `B-PAIRS.json` 一致。第二候选臂停止回执 `pending_semantic_tasks=116`、第一候选臂为 0；数值改善不能替代零队列停止资格。所有证据路径与 SHA 在 `run-02/LOCAL-B-RECOMPUTE.json`。

## 原 bridge evaluate 实跑

执行的是原线 `tools/formal_bridge.py` 与其导入的 `recompute.py` 的字节副本，未改两者。每组命令、输入、输出和 stderr 全部保留在 `run-02/bridge-cases/<case>/`，汇总为 `run-02/BRIDGE-QA.json`。manifest 明确标记合成，不代表六次真实重启。

| 样例 | 原 bridge | 独立复算器 |
|---|---|---|
| 40/30、50/40、全请求回放零值 | 正常算术完成 | 正常算术完成 |
| 缺 TPOT 字段 | 拒绝，退出 1 | 拒绝 |
| 单位误写 ns（普通解释器） | assert 拒绝，退出 1 | 显式拒绝 |
| G 混用 binary SHA（普通解释器） | assert 拒绝，退出 1 | 显式拒绝 |
| native 缺一行但汇总/raw 仍为十条 | 接受，all_pairs_minimum=true | 拒绝分母不一致 |
| native 重复请求 ID | 接受，all_pairs_minimum=true | 拒绝 |
| cancelled=true 或 HTTP=500 | 接受，all_pairs_minimum=true | 拒绝 |
| native 聚合 P99 与样本不一致 | 接受，all_pairs_minimum=true | 拒绝 |
| 实际 native phase=60 秒、manifest 声称600 | 接受，all_pairs_minimum=true | 拒绝 |
| gzip 魔数、保留 `.jsonl` 扩展名 | UnicodeDecodeError，退出1 | 正确读取 |
| `python -O`：错误单位或混用G二进制 | assert 被关闭，接受 | 仍显式拒绝 |

15 组全部得到预期的 QA 结果，失败输入及 traceback 未删除。零值样例 G 为五条0、五条14，两个入口均得到均值7，证明没有将零值移出十请求分母。

原 bridge 一直声明 `formal_acceptance=NOT_EVALUATED`，本次没有证明正式拥有者控制器会绕过准入；发现的是该算术入口的输入校验边界和 assert 稳健性问题。原线应在集成时使用独立复算器作为额外校验，或按这些真实样例修复后再次核验，不能只凭 bridge 退出0宣称数据完整或正式达标。

## 仍缺与下一步

原交接的六类正式缺口保持：最终联合版本全绑定、所有新本地负载全局结算、当前完整库存/增长/连续资源界限、明确独占窗口与稳定内存、新组新nonce/根/一次性授权、真正DG/GD/DG六臂及完整拥有者门收据。

R13 已消费标记、失败即停、新交流授权和当前本地短测均不构成正式执行许可；本线前后核对原账本/标记/批准记录 SHA 相同。真实 PPU/Qwen 仍未测，沿原范围，不新增后端或付费调用。

可复制的后续集成提示词见本目录 `NEXT-EXECUTION-PROMPT.txt`。本轮无需实测窗口申请；所有正式执行仍由原路由集成负责人统一通过获准的新控制器进行。
