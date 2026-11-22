"""Read-only evidence/budget audit. No service, load, ledger or archive mutations."""
import hashlib
import json
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def read(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def identity(relative):
    p = ROOT / relative
    b = p.read_bytes()
    return {"path": relative, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}


rows = [json.loads(line) for line in (ROOT / "load-ledger.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
seed = rows[0]["inherited_charged_seconds"]
total = seed
charge_count = 0
chain_errors = []
for line_number, row in enumerate(rows, 1):
    if "charged_seconds" in row:
        charge_count += 1
        total += row["charged_seconds"]
        if total != row.get("charged_total_seconds"):
            chain_errors.append({"line": line_number, "computed": total, "declared": row.get("charged_total_seconds")})
budget_final = read("c32-online-execution-v5-20261106/final/budget-final.json")
ledger_before = identity("load-ledger.jsonl")
assert not chain_errors and total == budget_final["charged_after_seconds"] == 64912
assert ledger_before["sha256"] == budget_final["final_ledger"]["sha256"]
assert 86400 - total - 14640 - 1000 == 5848

summary = read("c32-toolchain-fixed-20261106/reporting/results/SUMMARY.json")
acceptance = read("c32-toolchain-fixed-20261106/reporting/results/acceptance-result.json")
arms = {a["role"]: a for a in summary["arms"]}
historical = []
for label, key, stat, direction, unit in [
    ("TTFT均值", "native_TTFT_ms", "avg", "lower", "ms"),
    ("TTFT P50", "native_TTFT_ms", "p50", "lower", "ms"),
    ("TTFT P95", "native_TTFT_ms", "p95", "lower", "ms"),
    ("TTFT P99", "native_TTFT_ms", "p99", "lower", "ms"),
    ("全请求TPOT均值", "all_request_TPOT_ms_per_Mock_unit", "mean", "lower", "ms/Mock工作单位"),
    ("全请求TPOT P50", "all_request_TPOT_ms_per_Mock_unit", "p50", "lower", "ms/Mock工作单位"),
    ("全请求TPOT P95", "all_request_TPOT_ms_per_Mock_unit", "p95", "lower", "ms/Mock工作单位"),
    ("全请求TPOT P99", "all_request_TPOT_ms_per_Mock_unit", "p99", "lower", "ms/Mock工作单位"),
    ("成功RPS", "native_RPS", None, "higher", "请求/s"),
    ("原生输出吞吐", "native_output_token_throughput", "avg", "higher", "Mock工作单位/s"),
]:
    d = arms["D"][key] if stat is None else arms["D"][key][stat]
    g = arms["G"][key] if stat is None else arms["G"][key][stat]
    historical.append({"metric": label, "unit": unit, "D": d, "G": g, "improvement_percent": 100 * ((d-g)/d if direction == "lower" else (g-d)/d)})
assert arms["D"]["issued"] == arms["D"]["success"] == 11807
assert arms["G"]["issued"] == arms["G"]["success"] == 20028
assert arms["G"]["actual_HIT_verdicts"] == {"SAFE_REPLAY": 3746}
assert acceptance["G_HIT_Do_calls"] == 0 and acceptance["G_MISS_Do_calls"] == 16282
for a in arms.values():
    assert a["passed"] and all(a[k] == 0 for k in ("errors", "timeouts", "cancelled", "observer_failures"))
    assert a["observer_verification"]["full_marker_coverage"]

# Current user scope supersedes historic numerical targets and optional hardware work.
# No README check mark is treated as acceptance evidence.
requirements = [
    ("E01", "工程必须", "完整可构建源码", "恢复冻结DG22源码+P两个parser文件；online_epochs关闭；B24独立固定回退", "baseline-identity验证133生产输入、P物化；历史受测binary=2721b8a0…debe9d", "最终便携源码、构建收据与默认入口尚待收口", "干净副本按文档构建；源文件/工具链/参数/binary/config身份绑定", "IN_PROGRESS"),
    ("E02", "工程必须", "依赖、脱敏配置、部署", "固定Go/module和全部外部服务版本；L1/L2/L3全开最终配置", "已有go.mod/go.sum、脱敏快照、实际服务资产绑定", "旧绝对路径、未提交输入、缺二进制不能作为最终入口", "无个人绝对路径依赖；可取回依赖；一键基本运行与原生AIPerf入口", "IN_PROGRESS"),
    ("F01", "功能必须", "OpenAI核心请求链", "鉴权、模型列表/接入、非流式/流式、错误与重试语义", "历史有效D/G共31835请求，0请求错误；其他功能单测须按最终源码核对", "不能由历史README功能勾选代替最终验收", "最终源码对应单测+必要真实HTTP集成；流式正文和DONE完整", "PENDING_FINAL_BINDING"),
    ("F02", "功能必须", "结束、取消、错误、释放", "SSE结束读尽；客户端取消不误熔断；连接和租约正确释放", "历史新组结束marker全覆盖、双节点停止前排空；旧G缺3713仍FAIL", "最终源码并发与取消交错、真实停止时延待验证", "定向单测/race/集成；无悬挂连接/并发计数；所有已发请求终态保留", "PENDING_FINAL_BINDING"),
    ("F03", "功能必须", "缓存隔离、正确回放、回源", "租户/模型/请求参数隔离；L1/L2/L3与singleflight；安全SSE回放", "历史3746 SAFE_REPLAY HIT、HIT Do=0、16282 MISS实际回源", "最终源码对应隔离与缓存层端到端覆盖待绑定", "隔离负例、正确回放和回源数逐项匹配；完整缓存全开", "PENDING_FINAL_BINDING"),
    ("F04", "功能必须", "调度及并发状态", "S1+冻结DG22 guard；信号陈旧保护、原子准入、回退", "历史快/慢分配10897/5385；guard第3分钟后不改派；已有根因诊断", "近同速、多节点、公平/饥饿、陈旧和开销须对应最终源码", "受控状态/时钟及并发测试；必要HTTP小场景；报告份额/等待/开销，不以Mock断言硬件收益", "PENDING_FINAL_BINDING"),
    ("F05", "功能必须", "构建、单测与race", "使用最终交付输入验证核心模块", "候选普通并发非race；曾有0xc0000139环境失败记录", "须完成最终源码对应检查，不能宣称历史race失败为PASS", "build和必要单测通过；race成功或保留明确外部阻断", "IN_PROGRESS"),
    ("R01", "运行必须", "连续写数据库库存与容量", "一个同时解决动态取样和256MiB allocated证明的最小机制", "v5 poll8三次失败：1.125s次数耗尽；后两次非原子partial高于门", "活跃期完整同刻容量合规UNKNOWN；现方法NO_GO", "完整范围含临时文件；有效同刻计量/有证明的硬界；不得拼接/加门/停库替代", "BLOCKED_METHOD"),
    ("R02", "运行必须", "停止补丁绑定及真实停止", "复用stop_control共享停止、首错锁存、归属校验和共同40s清理期限", "最终13/13仅假Runtime/假collector离线通过，未部署", "新绑定与真实退出时延、取消后无后续HTTP/扫描待验证", "失败注入首次锁存；先停服务再等观察；确认原PID退出并记录真实时延/forced/退出码", "PENDING_REAL_RUN"),
    ("R03", "运行必须", "资源准入和证据完整性", "13根范围、24GiB门、历史内存门及MC保护", "历史c32资源完整；23归档与恢复映射必须保留", "当前可用RAM约9.4GiB低于12GiB原生启动门（主控观测）", "服务前和native前新准入；不动MC/他人进程/缓存/归档；采样峰值明确标注", "BLOCKED_MEMORY"),
    ("P01", "性能必须", "最终C32同期直连D/G", "原生AIPerf0.13.0，C32，每臂600s，同后端/输入规则，全开G", "历史固定Mock单组49.59%/38.93%，D确实不经过网关", "最终源码/配置/观测变更不能直接继承历史数值", "预冻结计划；每对TTFT P99降低≥40%、全请求平均TPOT降低≥30%；保留全分母", "BLOCKED_ADMISSION"),
    ("P02", "性能必须", "独立重复和顺序", "3独立重启配对D/G、G/D、D/G；不自动追加或挑选成功", "历史只1组D→G；baseline drift和跨轮稳定未验证", "6最终臂7800s超过未预留5848s", "所有3配对均完整并逐对达到40%/30%；报告每轮和方向；仅称该有限系列稳定性", "BLOCKED_BUDGET"),
    ("P03", "性能必须", "C64必要容量/运行验证", "只按原用途使用1000s C64预留；最终独立计划先绑定生命周期", "历史C64其他实现/短测不等于最终DG22+P验收", "最终C64计划、资源门及实际对照未完成", "保留完整D/G指标与并发；短测单独标记，不替代C32长测/跨轮/真实模型", "BLOCKED_ADMISSION"),
    ("P04", "性能必须", "P50诊断与取舍", "核查可修复缺陷；保留已诊断的调度/Mock负载取舍", "快→快MISS3077条确实变慢；队列和legacy inflight缩放机制；非纯排序假象", "最终版本需完整披露并检验是否有实际可修缺陷", "TTFT/TPOT全均值/P50/P95/P99；不宣称所有延迟改善；不事后新增/放宽门", "DIAGNOSIS_REUSABLE"),
    ("P05", "性能必须", "全量指标与正确统计", "请求成功/错/超时/取消全分母；HIT/MISS、节点份额、等待、回源、吞吐与资源", "历史SUMMARY和all-native-metrics字段完整；11807/20028请求无筛选", "最终组尚未运行；TPOT仅ms/Mock单位且含HIT零值", "逐组基线/G/改善率；原生RPS分母含drain；不能混短测/回放/单测/长测", "PENDING_FINAL_RUN"),
    ("D01", "交付必须", "双仓库最终同步", "yang noooow；ch15 main；不强推、不夹带WIP/敏感配置", "上阶段文档提交56ab0049…与bdd0cfca…仅为文档", "完整必需验收尚未全通过，不能发布为最终完成", "最终源码/配置/入口/证据+README一致；远端提交、链接和干净副本构建运行核验", "PENDING_ALL_MANDATORY"),
    ("X01", "可淘汰候选", "online_epochs", "默认关闭；无需为其无限补验收", "离线状态可用；真实Qdrant专项FAIL；ABBA NOT_RUN；性能UNKNOWN", "不得混入最终默认或宣称候选性能REJECT/收益", "明确关闭/淘汰并保存全部失败与身份；不阻塞最小DG22+P源码交付", "EXCLUDED_FROM_DEFAULT"),
    ("X02", "本轮范围外", "真实PPU/Qwen硬件", "此前明确排除的硬件测试保持范围外", "用户已确认无合格真实后端；原题p7为真实PPU/Qwen验收条件", "不得用Mock替代官方真实模型证据", "本地工程可推进；正式真实模型资格仍BLOCKED，需已授权且可用端点；不调用新付费服务", "OUT_OF_SCOPE_EXTERNAL_BLOCKER"),
]

finite_plan = {
    "status": "REVIEWABLE_NOT_ADMITTED_NOT_RESERVED",
    "order": ["finish_portable_source_and_offline_checks", "resolve_resource_contract_and_actual_admission", "one_bound_real_function_stop_procedure", "C32_pair1_D_G", "C32_pair2_G_D", "C32_pair3_D_G", "separate_C64_original_purpose", "clean_copy_and_remote_delivery"],
    "single_service_load_controller": True,
    "C32": {"independent_pairs": 3, "order": [["D", "G"], ["G", "D"], ["D", "G"]], "concurrency": 32, "workers": 4, "record_processors": 2, "issue_seconds_per_arm": 600, "startup_seconds": 180, "native_seconds_including_grace_export": 780, "cleanup_seconds": 330, "accounting_seconds": 10, "precharge_seconds_per_arm": 1300, "total_precharge_seconds": 7800, "min_TTFT_P99_reduction": 0.4, "min_all_request_mean_TPOT_reduction": 0.3, "each_pair_must_pass": True, "all_request_and_failure_denominators_required": True, "old_single_pair_counts_as_new_final_repeat": False},
    "real_function_stop": {"charge_seconds": 250, "work_seconds": 200, "cleanup_seconds": 40, "accounting_seconds": 10, "condition": "One frozen real volume/cancellation/Qdrant101-request business/readback procedure must fit inside this lifecycle. Short final-source HTTP/scheduler integration belongs to engineering Go integration tests, not a performance claim.", "otherwise": "NO_GO; no automatic enlargement, reattempt or extra diagnostic activation"},
    "C64": {"reserved_ceiling_seconds": 1000, "source": "existing C64 purpose retained", "native_issue_reference_seconds": 60, "duration_class": "short capacity/runtime validation; not C32 600-second replacement", "detailed_lifecycle_bound": False, "state": "BLOCKED until final original-purpose plan fits reserve and resources"},
    "scheduler": {"controlled_offline_cases": ["equal_or_near_equal_nodes", "multi_node_share_and_starvation", "stale_signal_fallback", "concurrent_admission_release", "bounded_scheduling_overhead"], "short_http_integration": "engineering Go integration/httptest against final source; preserve cases and results; not an added standalone performance arm", "microbenchmark_is_long_test": False},
    "failure_policy": "Any integrity/resource/service gate failure closes group, preserves full charge and artifacts; no automatic replacement/retry. A valid performance failure remains failure, never an invitation to select another run. Cleanup allowance is already included in every arm; no retry money is assumed.",
    "memory_gates_bytes": {"prearm_stable": 14495514624, "stable_seconds": 30, "native_start": 12884901888, "runtime": 8053063680},
    "budget": {"C32": 7800, "real_procedure_lower_bound": 250, "unreserved_required_lower_bound": 8050, "unreserved_available": 5848, "minimum_gap_seconds": 2202, "C64_separate_reserved": 1000, "protected_untouched": 14640, "new_reservation": 0, "new_charge": 0},
    "activation_blockers": ["resource measurement/capacity contract unresolved", "current RAM below preserved native-start threshold", "at least2202 seconds unreserved budget deficit", "final source/config/build/observer identities and exact bounded functional/C64 lifecycle not sealed"],
    "not_a_universal_stability_proof": "Three independent runs test this finite fixed-Mock series and both orders; they do not prove arbitrary times, loads, models or hardware.",
}

source_paths = [
    "load-ledger.jsonl", "budget-inheritance.json",
    "c32-toolchain-fixed-20261106/RESULT.md",
    "c32-toolchain-fixed-20261106/reporting/results/SUMMARY.json",
    "c32-toolchain-fixed-20261106/reporting/results/acceptance-result.json",
    "c32-toolchain-fixed-20261106/reporting/results/all-native-metrics.json",
    "c32-toolchain-fixed-20261106/evidence-index.json",
    "c32-toolchain-fixed-20261106/runner-src/plan.json",
    "c32-zero-load-diagnosis-20261106/DIAGNOSIS.md",
    "c32-online-epochs-candidate-20261106/IMPLEMENTATION.md",
    "c32-inventory-offline-repair-20261106/RESULT.md",
    "c32-online-execution-v5-20261106/RESULT.md",
    "c32-online-execution-v5-20261106/final/budget-final.json",
    "c32-stop-control-repair-20261106/RESULT.md",
    "execution-scope-c64-only-v1.json",
]
evidence = [identity(p) for p in source_paths]
audit = {
    "schema": "routecache_final_requirements_budget_evidence_audit_v1",
    "date": "2026-11-06 Asia/Shanghai", "scope": "finite current-user completion checklist; read-only historical evidence reuse",
    "project_complete": False, "services_started": 0, "load_started": 0,
    "budget": {"seed": seed, "new_ledger_charges_sum": total-seed, "charge_count": charge_count, "charge_chain_errors": chain_errors, "charged_total": total, "total_ceiling": 86400, "protected": 14640, "C64_reserved": 1000, "unreserved": 5848, "ledger": ledger_before},
    "requirements": [dict(zip(("id", "class", "requirement", "final_implementation", "existing_valid_evidence", "gap", "completion_condition", "status"), row)) for row in requirements],
    "historical_fixed_Mock_only": {"source_binary_sha256": "2721b8a0a4cd51402139a3f15e0ee435af7f9513516ce1689dece36abadebe9d", "source": "frozen DG22 + parser P full cache, not B24", "metrics": historical, "denominators": [{k: a[k] for k in ("role", "issued", "success", "errors", "timeouts", "cancelled", "observer_failures", "origins_excluding_primes", "all_request_HIT_rate", "REPEAT_internal_HIT_rate")} for a in arms.values()], "all_native_fields": "c32-toolchain-fixed-20261106/reporting/results/all-native-metrics.json", "request_evidence": {k: v["evidence"] for k, v in arms.items()}, "limitations": acceptance["limitations"], "not_new_final_acceptance": True},
    "finite_plan": finite_plan, "source_identities": evidence,
    "validation": {"ledger_chain_and_receipt": "PASS", "historical_metrics_denominators_and_acceptance_crosscheck": "PASS", "whole_raw_historical_evidence_rehash": "NOT_RUN; this audit hashes listed owning results, not every archive/raw object", "final_source_runtime": "owned by source/controller agents; not run here"},
}

lines = ["# RouteCache 最终有限完成清单", "", "日期：2026-11-06（Asia/Shanghai）。状态：**尚未完成**。本审计不发压、不预留、不改账本。当前用户要求优先于历史README勾选和旧实验目标。", "", "原赛题来源：冻结源码中的 `docs/reference/competition-problem-07-maas-smart-routing-and-multilevel-cache.pdf`（只读提取8页）；p2功能、p4/p6–7完整工程部署、p7–8真实模型资格。当前40%/30%目标由用户明确替代旧数值目标。", "", "| ID | 类别/需求 | 最终实现 | 现有有效证据 | 缺口 | 完成条件 | 状态 |", "|---|---|---|---|---|---|---|"]
for row in requirements:
    key, kind, req, implementation, proof, gap, condition, status = row
    lines.append(f"| {key} | {kind}：{req} | {implementation} | {proof} | {gap} | {condition} | {status} |")
lines += ["", "## 预算与有限计划（可审阅，未准入）", "", "账本逐条累加：继承22402秒 + 116条计费合计42510秒 = **64912/86400秒**；116条声明累计值全部一致。保护14640秒、C64预留1000秒，未预留5848秒。账本113304字节，SHA256 `"+ledger_before["sha256"]+"`。失败不退款。", "", "| 项目 | 有限范围 | 预记费用秒 |", "|---|---|---:|", "| C32最终长测 | 3独立重启配对：D→G、G→D、D→G；共6臂，每臂600秒原生发压 | 7800 |", "| 真实功能/停止专项 | 一个预冻结真实卷/取消/Qdrant101业务及读回过程；200工作+40清理+10计费，无法装入则NO_GO | 250 |", "| 未预留需求下界 | 工程Go集成覆盖短HTTP/调度；专项无法装入则NO_GO，不追加探针 | **8050** |", "| 未预留可用 | 已授权 | **5848** |", "| 最小缺口 | 不能动保护预算或擅增总额 | **≥2202** |", "| C64独立 | 1000秒仅原用途，具体最终生命周期尚需绑定；短测单列 | ≤1000预留 |", "", "每个C32臂保留启动180秒、native780秒（600发压+120grace+60导出）、异常清理330秒、计费10秒，总1300秒。失败余量体现在原330秒清理；不假定可以免费重试或自动追加一臂。任一完整性/资源门失败停止该组并保留费用；有效性能失败仍记录失败。", "", "执行先决条件：最终源码/配置/binary/observer身份封存；资源方法解决；实际内存达到13.5GiB稳定30秒、native启动12GiB、运行8GiB门；新完整范围准入；预算获得明确增量或合法来源。主控当前观察约9.4GiB可用，因此预算授权本身也不能解锁发压。", "", "近同速/多节点分配、饥饿、陈旧、并发准入和开销先复用最终源码的受控时钟/单测/race。短HTTP及调度集成放在工程Go集成/httptest，不作为性能证明；真实卷/取消/Qdrant101业务及读回专项固定250秒，无法装入则NO_GO。", "", "C32每对均需完整且TTFT P99降低≥40%、全请求平均TPOT降低≥30%；逐对、逐方向报告，不能只汇总或挑成功组。3次独立系列也只证明该有限Mock场景，不证明任意时间/负载稳定。历史单组不计为新最终系列之一。一组ABBA不自动满足跨轮稳定。", "", "P50以已确认根因作取舍审阅：检查并修复实际缺陷；未发现可修缺陷时完整披露两项中位数和受损群体。没有把旧false的P50≤5%字段偷改为true，也没有把它新设为用户未要求的40%/30%替代门。", "", "## 可复用历史固定Mock结果（不是新最终版本验收）", "", "| 指标 | 单位 | 直连D | DG22+P完整缓存G | 改善%（负数为退化） |", "|---|---|---:|---:|---:|"]
for m in historical:
    lines.append(f"| {m['metric']} | {m['unit']} | {m['D']:.6f} | {m['G']:.6f} | {m['improvement_percent']:.4f} |")
lines += ["", "D发出/成功11807/11807；G20028/20028。两臂错误、取消、超时、observer失败均0；全部SSE marker覆盖。G3746 HIT正确SAFE_REPLAY且Do=0，16282 MISS实际回源。TPOT包含HIT单帧0值，仅ms/Mock工作单位，不是模型生成速度。原生RPS分母含末尾完成时间，保留不同长度输入前缀。", "", "慢快节点、等待、所有原生字段、每分钟走势、资源和全分母指针全部保存在 `audit.json` 的 `historical_fixed_Mock_only` 和原 `c32-toolchain-fixed-20261106/reporting/results/`。本审计只复核所列拥有者结果与标量/分母一致性，不重跑旧功能/race/长测，不声称重新哈希全部原始归档。", "", "`online_epochs`关闭/淘汰可解除候选阻塞，但不能解除最终工程验收。真实PPU/Qwen硬件本轮范围外，官方真实模型资格仍BLOCKED；不调用新付费服务。必须项未全满足前不宣布完成、不把文档提交当最终版本发布。", "", "机器可读清单、有限计划、完整预算链和来源SHA见 `audit.json`。"]
(HERE / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
(HERE / "REQUIREMENTS.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
with (HERE / "historical-performance.csv").open("w", encoding="utf-8-sig", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=["metric", "unit", "D", "G", "improvement_percent"])
    writer.writeheader()
    writer.writerows(historical)
assert identity("load-ledger.jsonl") == ledger_before
print(json.dumps({"passed": True, "requirements": len(requirements), "ledger_chain_errors": chain_errors, "charged_total": total, "minimum_budget_gap_seconds": 2202, "project_complete": False, "output": ["REQUIREMENTS.md", "audit.json"]}, ensure_ascii=False))
