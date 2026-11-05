# 客户端控制、runner 与 L3 存储联合准入复核

版本：1.0；日期：2026-10-31（北京时间）；作者角色：主验收 agent 与三个分工 agent；状态：验收完成，正式实验未准入。

**当前不具备启动下一轮 L3 性能实验的条件。客户端与 runner 控制验收通过；存储证据不足，尚未取得原 512 MiB 预算资格。** 普通性能入口继续拒绝执行。本轮未启动 Qdrant、整套 L3、正式六轮或十分钟性能负载，没有性能收益结论。

## 版本、归属与最小修改

已读取适用规则、README、接口总纲、M14/M16 契约及指定入口报告，核对分支、状态、修改时间和归属。开工分支 `noooow`，HEAD `e4d7e9a14489e6d0dadc7f586cf5d9f11727bf21`。另一活跃任务先冻结源码，再完成其此前独立授权的提交 `ad596493cc9cd3300fc58230fc8cf911d55eb20c`；本轮随后接管未暂存修改，未操作索引、提交、推送或发布。已有存储审计差异、历史失败与未知未跟踪文件保留。

主 agent 加三个子 agent，未继续派生。独占证据根 `artifacts/control-31/`，`ownership.md` 记录交接及串行进程窗口：

| 负责人 | 复用及本轮修改 |
| --- | --- |
| A / M14 | 复用 `tools/loadgen/control.go`、trace 控制与原测试；修复外部 stop 原因 `normal_completion` 与内部正常收尾混同，更新 `main.go` 性能有效性判断；补窄测试及 tooling 契约。 |
| B / M16 | 复用 `client_control.py`、`semantic_perf.py` 和 A–F；独立核对身份、200 输出、诊断关闭、终态/退出及性能资格；修复最后一次 runner 事件写失败漏判；补真实断管、派生物证负例、所有权及文档。存储预检改为计入整个自有 `out`，退出未确认时保留 runtime、拒绝清理。 |
| C / 存储 | 仅写自己产物；核对旧证据、二进制、匹配版本源码及计量边界。预检修改需求交 B 实现。 |
| 主 agent | 统一验证、独立离线复算、资源核对、报告及未发布变更记录；未另建实验 runner。 |

旧报告只作入口：[阶段评测](../archive/project-evaluation-20261031.md)、[预算审计](l3-storage-budget-audit-20261030.md)、[旧性能中止报告](l3-semantic-performance-20261030.md)。其历史“未实现”表述不代表当前状态；当前依据为[客户端契约](../interfaces/tooling.md)、[runner 契约](../interfaces/tests.md)、源码及本轮物证。

## 控制实测与请求账

真实 `LOADGEN_CONTROL_BIN` 绑定记录于 `runner/control-command.json` 和各场景 `ownership.json`。`runner/control-tests.log`：**10 项通过、0 跳过、退出 0**；A–F 加默认路径共 54 条计划，22 次本机 HTTP。

| 场景 | 计划 | 未派发 | 已获资格 / 终态 | 客户端退出 | 控制 / performance_valid |
| --- | ---: | ---: | --- | ---: | --- |
| A 正常 | 6 | 0 | 6 success | 0 | 通过 / true，仅小型功能样本 |
| A 默认关闭控制 | 6 | 不适用 | 6 有效完整 HTTP 200 | 0 | 兼容性通过 |
| B 运行中停止 | 10 | 8 | 2 success | 2 | 通过 / false |
| C 排空超时 | 8 | 7 | 1 drain_cancelled | 3 | 通过 / false |
| D 重复停止 | 8 | 7 | 1 success | 2 | 通过 / false |
| E 原始失败与中止 | 6 | 2 | success、HTTP 503、EOF、200 不完整各 1 | 2 | 通过 / false |
| F 模拟预算事件 | 10 | 8 | 2 success | 2 | 通过 / false |

六组受控账：**48 = 32 未派发 + 16 已获资格；16 = 16 终态 = 互斥终态分类之和；确认后新增资格均为 0。** 未派发身份完整，无伪造 HTTP 状态或终态时间。资格、HTTP 开始、请求写完和终态分别核查；确认前已获资格而确认后才开始 HTTP 的行为由 A 的真实本机 HTTP 窄测试验证，资格保留，不算确认后新增资格。

C 配置排空 120 ms，客户端单调时钟实测 **120.428 ms** 后取消并归账。B/D/E/F 排空约 21.997/36.127/30.115/22.848 ms。F 明确 `test_event=true`，是 17 B 对 16 B 的夹具事件，未复现真实存储超限。

物证在 `runner/run-1/`。主 agent 重读 CSV、live、诊断流/关闭摘要、性能/控制摘要、stdout FINALIZED、退出记录和后端停服观察，独立复算结果为 `joint-evidence-check.json`，退出 0。FINALIZED 内容与控制文件一致；后端停服入口直接读取最终文件并观察零在途，随后关闭 listener。同一 runner 时钟证明收集完成 ≤ 停服请求 ≤ 后端读取物证 ≤ 后端停止 ≤ 停服完成，未相减不同进程的单调时间。

预算事件 → stop 请求 → 确认 → 有限排空 → 全身份归账及输出关闭 → FINALIZED 与退出 → runner 重读 → 最后停自有后端的顺序成立。默认 CSV 与受控 CSV 的完整前缀相同，受控模式只追加契约十列；默认实际退出 0。200 继续核查完整性和输出有效性，E 的无效输出未计成功。

真实 stdin 断管、无响应子进程和 reader 失败均有限兜底，其控制结果均失败，`forced=true`、`performance_valid=false`，不算完整控制通过。另四个不增加请求的独占派生负例（无效 200、诊断缺失、最终事件写失败、中止误标性能有效）全部被拒绝；提前停服也被拒绝。主 agent 独立核对上述七份结果均未被判控制或性能有效。

stdout 持续消费仍是契约前提。A 已验证输出阻塞时独立 drain 定时器仍取消请求；最终事件交付仍依赖父进程消费，前提失效时只能由 runner 有限兜底，不能称完整验收通过。未验证真实磁盘耗尽或不可被操作系统终止的进程。

## 存储资格：证据不足，未准入

**实测事实：** C 留下 105 个不同输入文件指纹；旧目录 55 文件与既有审计哈希一致且前后不变，发布索引 84 项长度/哈希一致，二者重叠、不能相加。主 agent 另行重哈希旧 55 文件及本轮 13 份官方源码，均吻合。现存 Qdrant SHA-256 `2a19ab4fa3d127a320f5231e86228174c793d193e0d2ff1507079e3b50a65979` 与旧协议、预检一致；旧版本为 `1.15.1 / af7ab5b1`，本轮只哈希，未启动它。

旧样本 **562016590 B = 535.981 MiB > 536870912 B**，是目录逻辑长度的已知下界，精确峰值与物理磁盘占用缺测。旧运行时目录已删除且无文件清单，不能事后分解 WAL/segment/索引。旧空实例只有 1656 B 逻辑长度和 4944 B API 分配字段之和；无 collection、无种子，不证明准备资格。旧预检停止记录退出 1，不改称优雅退出。

计量区分：逻辑长度是 `stat().st_size`；Win32 测量为 `FILE_STANDARD_INFO.AllocationSize`，未含目录/MFT，不能等同整卷物理占用；卷空闲差受其他宿主活动影响。旧预算 root 包含其全部文本和 Qdrant storage/temp/snapshots，外部共享模型、二进制不在该 root。新预检的完整输出树计数与退出保护仅做纯 mock 回归，本轮未重启空实例，脚本测试不等于存储通过。[Microsoft 结构定义](https://learn.microsoft.com/en-us/windows/win32/api/winbase/ns-winbase-file_standard_info)。

**源码机制与条件推导：** 匹配版本 tag 指向 `af7ab5b192f01c9d9cd7fff119eab2ae73755cc0`。WAL 1 MiB 只约束相应 WAL segment，不能约束整个 collection；另有 RocksDB WAL、Gridstore 初始化页等机制。默认 Gridstore 页为 32 MiB；segment 公式在旧 28 核及默认值未覆盖的条件下推导为 8。这些机制不是旧文件分解，也不是总体上界。[Gridstore 配置](https://github.com/qdrant/qdrant/blob/af7ab5b192f01c9d9cd7fff119eab2ae73755cc0/lib/gridstore/src/config.rs)、[segment 公式](https://github.com/qdrant/qdrant/blob/af7ab5b192f01c9d9cd7fff119eab2ae73755cc0/lib/collection/src/optimizers_builder.rs)、[RocksDB 配置](https://github.com/qdrant/qdrant/blob/af7ab5b192f01c9d9cd7fff119eab2ae73755cc0/lib/segment/src/common/rocksdb_wrapper.rs)。

**新缺测：** 旧 YAML 把 `max_optimization_threads: 2` 放在 `storage.performance`，匹配版本 `PerformanceConfig` 无此字段，不能认定实际限制为两条优化线程。旧完整有效 collection 配置及环境覆盖缺失。本轮没有更正该参数换取通过。[版本类型定义](https://github.com/qdrant/qdrant/blob/af7ab5b192f01c9d9cd7fff119eab2ae73755cc0/lib/storage/src/types.rs)。

详见 `storage/review.md`、`evidence.json`、`official-provenance.json`。两次 SSL EOF 失败日志均保留、退出 1；后续成功取证及最终离线复核退出 0，没有将失败网络请求称为通过。没有安全依据在原预算内创建相同 collection，故 collection、真实种子、索引/flush 与增长阶段均未执行；这是证据不足，未证明每次执行都必然超限。

## 验证身份、资源与限制

独占 `client/loadgen.exe`：11130368 B，SHA-256 **`9edfdc0552cd85fe8de684d8de9d7a97f2a49e71588de0a34f64ef8431f40654`**。来源为当前 HEAD 加本轮未提交修复，HEAD 不能替代完整源码身份。A 的 30 项源码/依赖/契约指纹及 B 的 M16 指纹重新核对一致；全仓验证前后 **346 项**源码/契约指纹无变化。`validation/source-after.json` SHA-256：`724bb74078b3406a07e89b563b7d7bdd8d18cf4b9ba1ce552c25953224732bc2`。

| 实际检查 | 结果 |
| --- | --- |
| M14 原因混淆反例 | 修前真实失败、退出 1；修后同一反例通过，原日志保留 |
| M14 针对性 `TestControl`、包回归、独占构建 | 12 项控制测试、包回归、构建均退出 0 |
| 配真实二进制的 `test_client_control.py` | 10 项通过、0 跳过；仅小型本机后端 |
| `test_semantic_perf.py` / `test_l3harness.py` / `test_l3_statistics.py` | 11 / 11 / 9 项通过、退出 0；存储流程为纯 mock |
| `go build ./...`；`go test -count=1 -timeout=120s ./...`；`go vet ./...` | 均退出 0，不代表缺依赖时可跳过的真实服务集成已执行 |
| `go run ./tools/structurecheck -root <项目根>`；`git diff --check`；暂存差异检查 | 均退出 0；17 模块、6 agent 入口、8 总纲章节完整 |
| 主 agent 独立物证复算及身份核对 | 退出 0；六组原物证、默认模式、七个失败结果分别核验 |
| `-race`、真实磁盘耗尽、完整真实 L3 生命周期、性能负载 | 未执行；历史 `0xc0000139` 不继承为竞态检测通过 |

B 初次 mock 预检回归有两处夹具序列化错误，失败日志保留；修正夹具后及主 agent 复跑均为 11 项通过。原始日志和命令结果在 `client/`、`runner/`、`validation/`，未用其他任务旧通过结果覆盖当前源码。

服务均为本轮自有小型后端。B 记录的 11 个 PID 已退出、6 个端口关闭；A 前台 Go 测试也已退出，主 agent 另查结果在 `resources-final.json`。未停止共享服务，未创建/删除 collection、模型、镜像或旧数据；无需运行时清理，保留失败物证及独占二进制。整个本轮树含二进制约 **11.4 MiB**，文本低于 **1 MiB**、满足 16 MiB 留存限制；这是目录扫描，不是物理占用或瞬时峰值。卷空闲仅作辅助观察，不归因于本轮释放。

## 剩余问题与下一项最小行动

控制可用于后续有界诊断，存储门禁继续生效。首先核定原配置实际生效值及 collection/真实种子/flush/索引/临时重叠的完整文件级上界；无安全上界时，先另行审阅独立存储诊断资源方案。它至少需覆盖旧 536 MiB 下界、经论证的停止/flush 余量、完整自有树清单和真实种子来源；旧报告的 640 MiB 仅是启发式提议，未经授权且不保证足够。

本轮未提高预算、改变维度/segment/持久化/索引、伪造向量或继续性能矩阵。控制通过不等于存储通过，存储预检不等于性能通过；准入条件满足后仍需重新冻结后续实验协议。
