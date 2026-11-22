"""Offline edit helper; no Go/toolchain/service invocation."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "source"
NOTES = {
    "config": """`RoutingConfig.CapacityObserver RoutingCapacityObserverConfig` 的 YAML 为
`routing.capacity_observer.enabled`，布尔值缺省 false。它独立启用被动容量证据，
不启用缓存、阶段统计或任何评分/准入策略。没有新增可调阈值、等待或容量预算。
记录上界复用 M11 既有 `maxRetries+1`，每代只有固定大小计数器和最后一份采集快照。
""",
    "registry": """`Options.CapacityObserverEnabled` 默认 false；`Registry.CapacityObserverEnabled()`
可用于正常装配/请求入口。关闭时不分配 clock/ledger。开启时每个 Registry 有随机
epoch 及同一个 Go 单调时钟起点，每个后端身份代次有独立固定 ledger；原地改 URL、
model/revision 或删除均 retire 旧 ledger，不把旧在途/采集重新标成新代。

`InstanceView.Capacity *CapacityObservation` 是与信号快照一起复制的值证据：
identity 为 epoch/model/backend ID/backend model/revision/generation；Captured、
sample.start/receive/publish 都含 unix_ns、elapsed_ns、累计 admitted、do_started、
valid、unknown。elapsed_ns 仅在同 epoch 中比较。sample 同时记录 scrape_sequence、
queue/running 的值和各自 valid；Valid 表示完整容量采集证据，不等于远端当前空闲。
HTTP 区间不等于后端 exporter 的内部取样时刻，不能凭这些计数推出真实排队。

`InstanceView.PrepareCapacityAdmission()` 冻结该 view；`CapacityAdmission.Admit()`
仅由 M7 成功原子预留调用，累计准入包括之后取消/noDo 的选择，绝不回减。
`StartDo()` 仅在 M11 实际 adapter callback 进入调用，逐次累计实际调用；同一选择
第二次调用仍计数，但唯一关联为 UNKNOWN。`Snapshot()` 返回值复制，noDo 单独 UNKNOWN。
旧代实际调用继续计在旧 ledger 并标 retired_generation，不影响原账户/业务调用。

`InstanceView.BeginCapacityScrape()`、`CapacityScrape.Received()` 和
`Instance.UpdateMetricsObserved(metrics, scrape)` 覆盖原有同一次 primary HTTP；
`Fail()` 可 defer，不覆盖更新序号。发布与原 metrics 更新同持 Instance.mu，
只给观察字段判缺失/过代/乱序/溢出 UNKNOWN，不阻止、不改写原 metrics 更新。
原 `UpdateMetrics` 无采集 metadata 时只让容量证据 UNKNOWN；原 stale 逻辑照常执行。
重复 publish 不再次发布；迟到的旧序号使已发布容量证据 UNKNOWN，保留更新序号。
Counter 溢出饱和且观察失效，禁止回绕；随机 epoch 失败或代号溢出也只使观察失效。
只保存当前 sample/计数器，无额外 HTTP、队列、定时器、worker、正文或 API key。
退役 ledger 的寿命由已有快照/请求/采集引用约束，不保留历史表。

已知隔离问题：旧实现可能把旧代 HTTP metrics 写入原地更新后的实例。
本 observer 为保持 OFF/ON 行为可比，保留原更新并只拒绝容量归属；修复原更新须另立候选。
""",
    "collector": """M5 在既有 `/metrics` HTTP 前调用同一 InstanceView 的
`BeginCapacityScrape()`，完整 primary body 收到后 `Received()`，原 adapter 解析成功
后用 `UpdateMetricsObserved` 发布。defer `Fail()` 覆盖 HTTP/读取/解析失败；
既有健康检查/sidecar 请求、超时、采集周期、字段更新及告警去重路径保持。
start/receive 是本机对 primary HTTP 的界限，publish 含原 adapter 工作；不声称
它们能确定远端 exporter 内部取样时刻。默认关闭时均为空操作，不新增网络请求。
""",
    "routing": """`Decision.Capacity *registry.CapacityAdmission` 是不序列化的代次固定 handle。
来自被选候选原始 InstanceView，在原 `tryReserveLocked` 成功增加 reservation 后、
同一个 s.mu 临界区内调用 `Admit()`；拒绝不计，后续 Cancel 不回减，Commit 不重计。
正常和准入 fallback 路径都携带该 handle。它与实际在途、reserved、dispatch 衰减份额
口径不同，禁止用累计准入代替在途或真实调用。

`ScoreBreakdown.Capacity` 携带同一评分 view 的只读容量证据，仅作诊断输出。
默认 OFF 及观察 ON 都不消费该字段做分数、过滤、排序、tie、fallback 或 lease 决策。
Observer 尚无容量修正策略，也不声称能改善 P99。
""",
    "api": """正常 M12 入口启用 capacity observer 后，M11 复用现有
`scalar_observation`（即使 latency_phases 未启用），不增第二 reader/observer。
`recordDecisionEvidence` 在最终选点时保留有界 choice handle；原 prepareAttempt
只包装 trace，实际 callback 执行才 `StartDo`，skip 不产生实际 attempt。

`gateway_observation.capacity_choices` 保存按值冻结的 observation/selected/do_count；
`attempts[].capacity` 保存同 epoch 的 selected/actual_do、choice_do_ordinal、
attempt_in_request 和有效/UNKNOWN 原因。第二请求 attempt/choice 保守标 retry；
原始点计数仍保留，不从最终 backend 字段倒填早先 attempt。
noDo、missing_admission、重复同一 choice Do、retired_generation、计数溢出、记录溢出
均明确 UNKNOWN。日志上界仍为 maxRetries+1 个 choice/attempt，溢出后全局实际 Do
仍计数，capacity_unknown 说明本请求记录不完整。快照按值复制，后续回调不可修改。

未改 SSE reader、winner、缓存、取消、重试次数、账户、错误响应及 HTTP trace 语义。
OFF 不输出新 capacity JSON 字段。ON 增加取时/锁/固定计数/JSON 字节和 scalar 记录，
开销 UNKNOWN，必须同构建 OFF/ON 配对实测。既有完整 candidate 日志启用时增加
candidate_scores[].capacity_observation；未开启完整决策日志时不自动强开。
""",
    "gateway": """组合根只将 `cfg.Routing.CapacityObserver.Enabled` 原样传给
`registry.Options.CapacityObserverEnabled`。默认 false，无额外 flag 或配置回退。
M4/M5/M7/M11 共用同一个注册中心 observer；不启动服务、worker 或新采集请求。
观察 ON/OFF 的评分、缓存、Mock、并发和初始库配置必须相同；新增开销待原生测量。
""",
}

for module, note in NOTES.items():
    path = ROOT / "docs" / "interfaces" / (module + ".md")
    text = path.read_text(encoding="utf-8-sig")
    marker = "### 被动容量观察闭环（2026-11-14，待窗口验证）"
    assert marker not in text, module
    text = text.replace("## 对外接口\n", "## 对外接口\n\n" + marker + "\n\n" + note + "\n", 1)
    log = "## 变更记录"
    assert log in text, module
    text = text.replace(log, log + "\n\n2026-11-14：增加独立默认关闭的被动容量观察契约；源码及定向测试已准备，Go/原生验证 NOT_RUN，详见上节。\n", 1)
    path.write_text(text, encoding="utf-8")
print("updated 6 interface contracts; no Go executed")
