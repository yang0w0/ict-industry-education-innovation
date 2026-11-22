"""Map inspected assertions to existing results; never run tests or services."""
import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent.parent / "routecache-final-engineering-20261106"


def ident(p):
    b = p.read_bytes()
    return {"path": str(p), "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}


def reference(path, name):
    p = SOURCE / path
    s = p.read_text(encoding="utf-8")
    m = re.search(r"^func " + re.escape(name) + r"\(", s, re.M)
    assert m, (path, name)
    next_func = re.search(r"^func ", s[m.end():], re.M)
    end = m.end() + next_func.start() if next_func else len(s)
    body = s[m.start():end]
    return {"path": path, "function": name, "line": s.count("\n", 0, m.start())+1, "function_sha256": hashlib.sha256(body.encode()).hexdigest(), "source": ident(p)}


mapping = [
    ("F01-core", "核心协议/鉴权/模型", [
        ("internal/api/server_test.go", "TestRewriteModelPreservesOtherFields"),
        ("internal/api/server_test.go", "TestAuthorize"),
        ("internal/api/server_test.go", "TestErrorHTTPStatusMapping"),
        ("internal/api/server_test.go", "TestWriteErrorShape"),
        ("internal/api/admin_model_readback_test.go", "TestAdminModelReadbackPreservesBackendAndCacheRevision"),
        ("internal/api/admin_auth_test.go", "TestAdminRequiresSeparateKey"),
    ], "model改写保留未知字段与数字；合法/非法key；401/404/400/502/500与OpenAI错误shape；真实管理handler写读模型/backend/cache_revision/endpoint；业务key拒绝admin", "helper/httptest handler级，部分使用fake adapter；不等于已启动最终六服务", "工程断言已存在且所属包PASS"),
    ("F01-origin", "非流式/重试/回源次数", [
        ("internal/api/retry_test.go", "TestRetryRecoversFromFailedNode"),
        ("internal/api/retry_test.go", "TestNoRetryAfterStreamingStarts"),
        ("internal/api/queue_test.go", "TestNoHedgingSingleUpstreamCall"),
    ], "a=503后b成功、失败票存在、两节点inflight归零；开始流式后b调用0且partial保留；重试调用区间不重叠", "受控adapter，禁止把无真实后端的调用次数当生产流量证明", "工程断言已存在且所属包PASS"),
    ("F02-SSE", "SSE结束与回放完整性", [
        ("internal/api/terminal_sse_test.go", "TestCompleteReplayMissTerminalSSEUsesCompleteLFAndCRLFFraming"),
        ("internal/api/terminal_sse_test.go", "TestCompleteReplayStoredHitTerminalSSEHasOneDelimitedDone"),
        ("internal/api/terminal_sse_test.go", "TestCompleteReplayMergeWaiterTerminalSSEHasOneDelimitedDone"),
        ("internal/api/live_stream_test.go", "TestLiveFanoutProductionHandlerSharesOneGenerationAndLateJoinPrefix"),
        ("internal/api/audit_observability_test.go", "TestReplayAsStreamPropagatesWriteError"),
    ], "MISS/HIT/MERGE正文末尾恰一个完整DONE，LF/CRLF分隔；缓存第二次上游总调用仍1；live_fanout leader/waiter前缀尾部一致且generation1；write error不得宣称成功首字", "complete_replay/live_fanout是分别显式配置的工程路径；全开真实语义依赖尚未集成验收", "工程断言已存在且所属包PASS"),
    ("F02-cancel", "取消、关闭、错误及连接复用", [
        ("internal/api/request_execution_test.go", "TestRequestExecutionHandlerClientCancelDrains"),
        ("internal/api/request_execution_test.go", "TestRequestExecutionHandlerStreamTerminalPaths"),
        ("internal/api/semantic_overlap_test.go", "TestSemanticOverlapClientCancelResponseClosesBeforeInflightRelease"),
        ("internal/backend/stream_context_test.go", "TestHTTPAdapterTerminalCancellationKeepsReusableConnection"),
        ("internal/backend/stream_context_test.go", "TestStreamContextCancellationBeforeTerminalIsPreserved"),
        ("internal/registry/cancel_test.go", "TestClientCancelDoesNotTripBreaker"),
        ("internal/registry/cancel_test.go", "TestClientCancelKeepsInFlightBalanced"),
    ], "模块core显式开启后取消终态client_canceled且work0；部分流broken记录502；取消响应先关闭后归还在途；真实loopback HTTP终态后取消仍复用连接；终态前deadline/cancel保留；取消不加breaker失败/EWMA并清零", "request_execution modular/semantic_overlap为显式开关分支；真实外部Qdrant进程停止时延仍NOT_RUN", "工程断言已存在且所属包PASS；进程停止不由这些断言替代"),
    ("F03-isolation", "缓存隔离围栏", [
        ("internal/cache/key_test.go", "TestKeyTenantIsolation"),
        ("internal/cache/key_test.go", "TestKeyModelIsolation"),
        ("internal/cache/key_test.go", "TestKeyRevisionIsolation"),
        ("internal/cache/key_test.go", "TestKeyParameterIsolation"),
        ("internal/cache/cache_test.go", "TestOrchestratorTenantIsolation"),
        ("internal/cache/semantic_record_identity_test.go", "TestSemanticTenantIsolationHolds"),
        ("internal/cache/semantic_record_identity_test.go", "TestSemanticRevisionIsolationHolds"),
        ("internal/cache/semantic_record_identity_test.go", "TestSemanticParameterIsolationHolds"),
    ], "tenant/model/revision/11项参数变化改变key；tenant namespace不同；真实orchestrator跨租户MISS；L3 profile写入后其他租户/修订/温度均不得复用", "L3用stage1FakeStore与受控HTTP语义服务；未证明真实Qdrant持久层互操作或普遍语义正确", "工程隔离断言已存在且所属包PASS"),
    ("F03-origin", "合并计算与旧版本写入", [
        ("internal/cache/cache_test.go", "TestSingleFlightMergesConcurrent"),
        ("internal/cache/cache_test.go", "TestOrchestratorGetOrCompute"),
        ("internal/api/cache_version_test.go", "TestTopologyVersionChangeFencesOldRequestCacheWrite"),
    ], "100并发同key=1leader/1compute；orchestrator50并发=1compute且后续HIT；升级及回滚晚到旧写各拒绝一次", "有限受控并发；不是跨机Redis原子语义证明", "工程断言已存在且所属包PASS"),
    ("F04-guard", "冻结guard严格保护与交接", [
        ("internal/routing/decode_guard_test.go", "TestDecodeGuardThresholdStrictErrorAndClosedLoss"),
        ("internal/routing/decode_guard_test.go", "TestDecodeGuardTimeSplitUnitDedupAndFrozenFuture"),
        ("internal/routing/decode_guard_test.go", "TestDecodeGuardConcurrentReserveAnd1024RealLifecycles"),
        ("internal/routing/decode_guard_test.go", "TestDecodeGuardSnapshotCannotSeeHalfCommit"),
    ], "误差和22.2边界严格；fit/cal切点、后期/混单位/重复排除；1024有限真实计数交接；阻塞半提交时下一Pick不能读双计窗口", "受控状态测试，不证明600秒持续学习；frozen在20秒后不再训练仍为设计边界", "工程断言已存在且所属包PASS"),
    ("F04-near-multi", "近同速、三节点份额及回退", [
        ("internal/routing/final_acceptance_test.go", "TestFinalAcceptanceNearEqualAndThreeNodeFallback"),
    ], "新测试按最终JSON读取S1权重/归一化/上限/guard启用；120/121/122ms与8/8.05/8.1受控观测；双/三节点各16×48选择，evaluation始终保留S1；三节点逐条明确not_exactly_two_known_eligible_candidates；每节点有限份额[15%,70%]且每批状态清零", "选择器工程夹具；无HTTP/排队等待，不声称真实节点速度差收益或永久无饥饿SLA；guard未训练保护回退", "新增定向run01 PASS：双节点386/382；三节点256/255/257"),
    ("F04-concurrency", "三节点并发取消/提交/清账", [
        ("internal/routing/final_acceptance_test.go", "TestFinalAcceptanceConcurrentThreeNodeDrain"),
        ("internal/routing/lease_context_test.go", "TestConcurrentPickNeverExceedsLimit"),
    ], "新测试24goroutine×20选择，交错取消及CommitRegistered；重复Cancel无害、重复登记回调不执行；最终reserved/concurrency/tokens/activeDecode全0；既有100goroutine三节点容量上限8不突破且清零", "普通并发PASS不自动等于race PASS；race最终状态由单独回执确认", "新增定向run01 PASS；原容量测试所属包PASS"),
    ("F04-stale", "陈旧与有限饥饿保护", [
        ("internal/routing/staleness_test.go", "TestStaleNodeDoesNotLookFaster"),
        ("internal/routing/staleness_test.go", "TestExplorationPreventsStarvation"),
        ("internal/routing/concurrency_scale_test.go", "TestConcurrencyScaleKeepsMissingAndStaleSignalsUnknown"),
        ("internal/routing/tiebreak_test.go", "TestTieBreakDistributionMatchesCost"),
    ], "陈旧节点200次占比≤75%且工作节点非0；500次有限探索被冷落节点非0；缺失外部指标保持unknown=.5、旧速度回退；2万次等成本47%-53%、epsilon/2差异63%-70%", "有限合成轨迹和概率区间，不是通用公平保证；新测试补足最终配置的3节点路径", "工程断言已存在且所属包PASS"),
    ("F04-overhead", "节点数与调度开销", [
        ("internal/routing/concurrency_scale_benchmark_test.go", "BenchmarkConcurrencyScalePick"),
    ], "仅一次bench，每档100ms，2/8/32/128节点，保存实际ns/op、B/op、allocs/op；完整详细decision保留", "该既有benchmark为S1(DefaultConfig)且guard关闭，不能冒充全DG22+P HTTP开销/端到端性能/跨机证明；无预设速度通过门，原始测量用于披露", "bench run01 PASS，非性能验收"),
    ("F04-final-overhead", "最终参数DG22选择/完成反馈微基准", [
        ("internal/routing/final_acceptance_test.go", "BenchmarkFinalAcceptanceDG22PickFinish"),
    ], "同最终配置S1权重/归一化/guard启用，2/3节点各100ms一次；Pick、CommitRegistered、真实计数完成和冻结evaluation反馈；反馈必须不接纳、最终全部计数清零", "没有HTTP/真实生成/语义依赖；只有冻结guard后窗未训练模型的选择与完成路径，不代表fit/cal/受支持改派各分支开销，不用作吞吐/40%/30%验收", "最终微基准run01 PASS：2节点9938ns/op，3节点16583ns/op"),
]

source_log = SOURCE / "source-test.log"
log_text = source_log.read_text(encoding="utf-8-sig")
package_ok = re.findall(r"^ok\s+(\S+)", log_text, re.M)
package_no_tests = re.findall(r"^\?\s+(\S+)", log_text, re.M)
assert len(package_ok) == 16 and len(package_no_tests) == 2
records = []
for key, title, funcs, assertions, limits, status in mapping:
    records.append({"id": key, "title": title, "references": [reference(*f) for f in funcs], "inspected_assertions": assertions, "limits": limits, "evidence_status": status})
benchlog = HERE / "final-routing-benchmark-run01.log"
benches = []
for line in benchlog.read_text(encoding="utf-8-sig").splitlines():
    m = re.match(r"BenchmarkConcurrencyScalePick/nodes_(\d+)-(\d+)\s+(\d+)\s+([\d.]+) ns/op\s+(\d+) B/op\s+(\d+) allocs/op", line)
    if m:
        nodes, procs, iterations, ns, allocated, allocs = m.groups()
        benches.append(dict(nodes=int(nodes), gomaxprocs=int(procs), iterations=int(iterations), ns_per_op=float(ns), bytes_per_op=int(allocated), allocs_per_op=int(allocs)))
assert len(benches) == 4
finalbenchlog = HERE / "final-dg22-benchmark-run01.log"
finalbenches = []
for line in finalbenchlog.read_text(encoding="utf-8-sig").splitlines():
    m = re.match(r"BenchmarkFinalAcceptanceDG22PickFinish/([bc])-(\d+)\s+(\d+)\s+([\d.]+) ns/op\s+(\d+) B/op\s+(\d+) allocs/op", line)
    if m:
        label, procs, iterations, ns, allocated, allocs = m.groups()
        finalbenches.append(dict(nodes={"b": 2, "c": 3}[label], gomaxprocs=int(procs), iterations=int(iterations), ns_per_op=float(ns), bytes_per_op=int(allocated), allocs_per_op=int(allocs)))
assert len(finalbenches) == 2
data = {
    "schema": "routecache_final_assertion_test_map_v1", "date": "2026-11-07 Asia/Shanghai", "source": str(SOURCE),
    "method": "targeted source assertion inspection + existing package results + one new targeted test execution + one short existing benchmark; no whole-suite rerun, no external service/load",
    "existing_package_results": {"source": ident(source_log), "ok_count": 16, "no_test_count": 2, "ok": package_ok, "no_tests": package_no_tests, "per_test_skip_status": "UNKNOWN: non-verbose package log does not expose conditional Redis skips"},
    "coverage": records, "legacy_S1_benchmarks": benches, "final_DG22_benchmarks": finalbenches,
    "new_test_command": "go test ./internal/routing -run '^TestFinalAcceptance' -count=1 -v",
    "benchmark_command": "go test ./internal/routing -run '^$' -bench '^BenchmarkConcurrencyScalePick$' -benchtime=100ms -count=1 -benchmem",
    "final_DG22_benchmark_command": "go test ./internal/routing -run '^$' -bench '^BenchmarkFinalAcceptanceDG22PickFinish$' -benchtime=100ms -count=1 -benchmem",
    "new_logs": [ident(HERE / "final-routing-tests-run01.log"), ident(HERE / "final-routing-tests-run02.log"), ident(benchlog), ident(finalbenchlog)],
    "frozen_config": ident(SOURCE / "config/config.final.acceptance.yaml"),
    "remaining_limits": ["final race must have its own successful run; ordinary tests not a substitute", "real Qdrant continuously changing inventory/capacity and process stop remain external runtime blockers", "Redis tests may skip when unavailable; current nonverbose log cannot assert actual Redis interoperability PASS", "final six-service default configuration startup/real dependency integration and C32/C64 performance still unaccepted", "existing S1 benchmark excludes DG22; final DG22 benchmark covers only evaluation fallback selection/completion, not HTTP or all guard phases", "new tests change only test inputs, not frozen production source or scheduler parameters"],
    "project_complete": False, "new_load_charge_seconds": 0,
}
out = HERE / "FINAL-TEST-MAP.json"
out.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
lines = ["# 最终工程断言与证据映射", "", "日期：2026-11-07（Asia/Shanghai）。只审查实际测试断言、复用已有结果；未改封存的REQUIREMENTS/audit。未启动外部服务或性能负载，新增计费0秒。", "", "`source-test.log`实际为**16包ok、2包无测试文件**。包级PASS不能证明每项条件测试都执行；真实Redis测试在不可连接时会skip，而此非verbose日志不显示逐测试skip，因此Redis实际互操作状态不能写PASS。", "", "| 项目 | 已核对的断言/实际结果 | 适用边界与剩余缺口 |", "|---|---|---|"]
for item in records:
    refs = "<br>".join(f"`{ref['path']}:{ref['line']}` `{ref['function']}`" for ref in item["references"])
    lines.append(f"| {item['id']} {item['title']}<br>{refs} | {item['inspected_assertions']}<br>**{item['evidence_status']}** | {item['limits']} |")
lines += ["", "## 新增工程覆盖", "", "`internal/routing/final_acceptance_test.go`只增加测试，无生产改动。最终配置读取以测试文件位置定位项目根，无本机盘符依赖；仅将冻结选择器参数装入M7夹具，不替代M0校验或M12启动。near-equal测得双节点386/382；三节点256/255/257，共各768次；24goroutine×20次交错提交/取消清账通过。首版run01为0.048秒；为复用最终参数微基准，将helper改testing.TB后定向回归run02为0.046秒，两轮均PASS，原文均保留。", "", "命令：`go test ./internal/routing -run '^TestFinalAcceptance' -count=1 -v`。有限[15%,70%]份额门在实现前写入测试；工程修改触发回归，不由结果挑门或为选成绩重跑。", "", "## S1调度微基准（一次，非端到端性能）", "", "命令：`go test ./internal/routing -run '^$' -bench '^BenchmarkConcurrencyScalePick$' -benchtime=100ms -count=1 -benchmem`。四档计时窗口各100ms，包报告0.515秒；包含编译/启动的命令墙钟1.772秒。Windows/amd64，i7-14700HX，GOMAXPROCS=28。", "", "| 节点数 | 次数 | ns/op | B/op | allocs/op |", "|---:|---:|---:|---:|---:|"]
for b in benches:
    lines.append(f"| {b['nodes']} | {b['iterations']} | {b['ns_per_op']:.0f} | {b['bytes_per_op']} | {b['allocs_per_op']} |")
lines += ["", "该既有基准使用S1的DefaultConfig、guard关闭及详细decision日志数据；没有HTTP或解码。不得写成最终全开DG22+P的端到端延迟、QPS、跨机证据或40%/30%验收。逐项原始输出见`final-routing-benchmark-run01.log`。", "", "## 最终参数DG22微基准（另一次，不替代上表）", "", "命令：`go test ./internal/routing -run '^$' -bench '^BenchmarkFinalAcceptanceDG22PickFinish$' -benchtime=100ms -count=1 -benchmem`。两个100ms窗口；包报告0.284秒、命令墙钟1.482秒；同主机GOMAXPROCS=28。", "", "| 节点数 | 次数 | ns/op | B/op | allocs/op |", "|---:|---:|---:|---:|---:|"]
for b in finalbenches:
    lines.append(f"| {b['nodes']} | {b['iterations']} | {b['ns_per_op']:.0f} | {b['bytes_per_op']} | {b['allocs_per_op']} |")
lines += ["", "最终DG22基准包含Pick→CommitRegistered→计数完成/工作归还→冻结后窗反馈；反馈必须不被训练，终态计数全部0。只覆盖evaluation无模型回退分支，未测fit/cal/支持预测改派全部分支。无HTTP/解码/真实模型/语义依赖，不解释为整机吞吐或40%/30%性能验收。原文`final-dg22-benchmark-run01.log`。", "", "## 尚未完成", "", "最终race须另以成功原始回执确认；真实数据库动态库存/同刻容量及真实进程停止仍缺验收；全六服务默认部署、真实依赖集成、C32独立长测及C64未在本映射中被追认。历史固定Mock的有效成绩保持原边界。工程断言覆盖不能把这些阻断变成PASS。", "", "所有函数起始行、函数内容SHA、所读源文件SHA、配置及原日志SHA见`FINAL-TEST-MAP.json`。"]
(HERE / "FINAL-TEST-MAP.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
print(json.dumps({"mapped_requirements": len(records), "referenced_functions": sum(len(r["references"]) for r in records), "package_ok": len(package_ok), "package_no_tests": len(package_no_tests), "benchmarks": benches, "project_complete": False}, ensure_ascii=False))
