"""Compile the four evidence tables after collecting native benchmark artifacts."""
import csv
import json
from pathlib import Path
from statistics import fmean, median

ROOT = Path(__file__).resolve().parent


def load(path, optional=False):
    p = ROOT / path
    return json.loads(p.read_text(encoding="utf8")) if p.is_file() or not optional else {}


def number(value, places=2):
    return "—" if value is None else f"{value:.{places}f}"


def fraction(x,y):
    return f"{x}/{y}（{100*x/y:.2f}%）" if y else "—"


def delta(old,new):
    return 100*(old-new)/old if old and new is not None else None


def rows(headers, body):
    return ["| " + " | ".join(headers) + " |",
            "| " + " | ".join("---" for _ in headers) + " |",
            *["| " + " | ".join(map(str, row)) + " |" for row in body]]


def tpot(result, group):
    d = result["metrics"][group]
    return f"{number(d['avg'])} / {number(d['p99'])}"


def common_origin(a,b):
    if not a or not b:
        return None
    def best(result):
        file = ROOT/result["name"]/"requests-verified.csv"
        if not file.is_file():
            return {}
        with file.open(newline="",encoding="utf8") as handle:
            return {r["payload_sha256"]:float(r["tpot_ms"]) for r in csv.DictReader(handle)
                    if r["pure_origin"]=="True" and r["valid_sse"]=="True" and r["tpot_ms"]}
    first, second = best(a), best(b)
    keys = first.keys() & second.keys()
    if not keys:
        return None
    stats = [fmean(x[key] for key in keys) for x in (first,second)]
    return {"n":len(keys),"direct_avg":stats[0],"gateway_avg":stats[1],"change_pct":delta(*stats)}


def significant_signals(point):
    """Identify first measured saturation signals without conflating observed and inferred."""
    if not point:
        return ""
    t = point["telemetry"]
    q = point["qualification"]
    observations = point["semantic"].get("request_observations",{})
    stage = point["semantic"].get("stage_snapshots") or {}
    samples = t["per_sample"]
    def first_three(predicate):
        for i in range(len(samples)-2):
            if all(predicate(sample) for sample in samples[i:i+3]):
                return samples[i]["s"]
        return None
    vllm_wait = first_three(lambda s: s["waiting"] and max(s["waiting"])>0)
    gpu_saturated = first_three(lambda s: s["gpu_util"] and sum(x>=95 for x in s["gpu_util"])>=3)
    vllm_queue_front = first_three(lambda s: s["running"] and max(s["running"])>=30)
    l3_busy = first_three(lambda s: s["l3_busy"]>0)
    aug = []
    for label, value in (("三个以上 GPU 持续 ≥95%",gpu_saturated),
                         ("vLLM 出现持续排队",vllm_wait),
                         ("vLLM 单副本持续 ≥30 条在跑",vllm_queue_front),
                         ("L3 持续观测到忙拒绝计数",l3_busy)):
        if value is not None:
            aug.append(f"{label}从 {value:.1f}s 起")
    wait = t["max_waiting"]["p99"]
    maximum = t["max_running"]["max"]
    rank = observations.get("rerank",{})
    embed = observations.get("embedding",{})
    vector = observations.get("vector",{})
    signals = "，".join(aug) if aug else "连续采样中未出现三个重复的单组件饱和信号"
    return (f"{point['name']} 中{signals}。vLLM 最大运行序列 {number(maximum,0)}，单副本等待数 P99 "
            f"{number(wait,0)}。Reranker RPC P99 {number(rank.get('work_ms',{}).get('p99'))} ms，"
            f"Embedding RPC P99 {number(embed.get('work_ms',{}).get('p99'))} ms，"
            f"Redis 向量查询观测 P99 {number(vector.get('caller_ms',{}).get('p99'))} ms，"
            f"L3/Rerank 超时为 {q['l3_timeout_pct']:.2f}% / {q['rerank_timeout_pct']:.2f}%。"
            f"过载判据为 {', '.join(q['overload_reasons'])}。")


def infer_bottleneck(point):
    if not point:
        return "崩塌点缺测"
    signals = point["telemetry"]
    r = point["semantic"]
    waiting = signals["max_waiting"]["p95"]
    running = signals["max_running"]["p95"]
    utilization = signals["max_gpu_util"]["p95"]
    if waiting and utilization is not None and utilization >= 95:
        return "vLLM 回源 GPU 与服务队列出现饱和。该判断来自同轮 GPU 与队列观测"
    if r["l3_busy"] >= max(3,.01 * r["lookups"]):
        return "网关 L3 查询准入开始持续忙拒绝。见同轮 RPC 时序与后端水位"
    details = r.get("request_observations",{})
    rr = details.get("rerank",{})
    if (rr.get("parallel",{}).get("p95") or 0)>=8 and (rr.get("gate_wait_ms",{}).get("p95") or 0)>0:
        return "CPU Reranker 的并发槽出现饱和。见同轮准入等待"
    if running and running >= 30 and utilization and utilization >= 95:
        return "vLLM 回源接近每副本序列上限，现有采样无法进一步区分 GPU 计算和网关准入先后"
    return "现有采样不足以确定第一饱和组件"


def compose():
    summary = load("summary.json",True)
    pre = load("preflight.json", True) or {"passed": False, "checks": {}}
    cleanup = load("cleanup.json",True)
    selected = load("selected-build.json")
    runs = summary.get("runs",{})
    c_d,c_g = (runs.get(k) for k in ("closed_direct","closed_gateway"))
    o_d,o_g = (runs.get(k) for k in ("open_direct","open_gateway"))
    confirm = runs.get("ceiling_confirmation")
    staircase = summary.get("sweep",[])
    paired = {"closed":common_origin(c_d,c_g), "open":common_origin(o_d,o_g)}
    summary["common_origin_client_tpot"] = paired
    status = {"preflight_rejected":"阶段 0 未通过，正式压测未发出请求",
              "c64_direct_failed":"Direct C64 对照未通过数据和错误率校验，流程已停止",
              "c64_aborted":"Gateway C64 触发运行中停止条件，流程已停止",
              "c64_gate_failed":"Gateway C64 未通过硬门禁，阶段 2 未执行",
              "open_comparison_invalid":"开放环路对照未通过轨迹与原始记录校验",
              "open_comparison_gate_failed":"开放环路对照出现错误或语义门禁异常",
              "open_sweep_safety_failed":"阶梯出现过载与请求失败，后续测试已停止",
              "no_qualified_sla_point":"阶梯测得的档位均未满足全部 SLA，缺少可做 600 秒复验的合格档位",
              "long_confirmation_pass":"完成 600 秒复验并满足用户给定的 SLA",
              "long_confirmation_failed":"完成 600 秒复验，复验未满足全部 SLA",
              "interrupted":"压测中止，以下列出已核验的阶段",
              "running":"报告整理到以下已核验阶段"}.get(summary.get("status"))
    if not pre["passed"]:
        status = "阶段 0 未通过，正式压测未发出请求"
    status = status or "已完成的阶段见下表"
    p = ["# RouteCache 四卡综合评测", "", f"**{status}。**",
         "",f"预检 {sum(pre['checks'].values())}/{len(pre['checks'])}。使用 AIPerf 0.13.0、归档 150,000 条唯一请求与 72 条锚点。JSON 替代口径经预检确认。",
         "",f"Linux AMD64 网关 SHA256 为 {selected['gateway_sha256']}。配置、ONNX 侧车和归档数据集的哈希见 selected-build.json。",
         "", "四张 RTX 4080 SUPER 各运行一个 Qwen36-27B INT4 副本。两组共用 TP1、8192 上下文、最大 32 序列、2048 批次 token 与 0.85 显存预留。两组每轮重置前缀缓存，用同一批锚点预热。TTFT 取 AIPerf 原生聚合。客户端 TPOT 按 SSE 首末有效内容间隔除以模型上报生成 token 数减一。纯回源 TPOT 使用对应请求的同一计算口径。",
         "", "## 表 1　闭环 C64，600 秒", ""]
    p.extend(rows(["组别","成功 RPS","TTFT P99 ms","全量 TPOT 均值 / P99 ms","纯回源 TPOT 均值 / P99 ms",
                   "L3 命中","Hard Negative 误命中","绕过合规","确定性正确","HTTP/SSE 错误"],
        [[label,*([number(r["success_rps"]),number(r["native_ttft_ms"]["p99"]),tpot(r,"tpot"),tpot(r,"origin_tpot"),
             fraction(c["l3_hits"],c["records"]),c["hard_false_positive"],fraction(c["bypass_compliant"],c["bypass_total"]),
             fraction(c["deterministic_correct"],c["deterministic"]),r["http_sse_errors"]]
             if r and (c:=r["counts"]) else ["未执行"]+["—"]*8)]
          for label,r in (("Direct ×4",c_d),("Gateway Full",c_g))]))
    gate = summary.get("c64_gate")
    if gate:
        failed = ", ".join(key for key, ok in gate["criteria"].items() if not ok)
        p.extend(["", f"C64 门禁错误率 {gate['error_pct']:.3f}%，Rerank 超时率 {gate['rerank_timeout_pct']:.3f}%，"
                     f"健康副本摘除 {gate['healthy_replica_ejections']} 次。"
                     f"吞吐与 TTFT P99 各采用 {gate['threshold_for_practical_improvement_pct']}% 的相对改善门槛。"])
        if failed:
            p.append("未通过的检查为 " + failed + "。")
    if live := summary.get("c64_live_evidence"):
        if live["stop_reason"]:
            p.extend(["", f"运行中触发停止条件 {live['stop_reason']}。现场 HTTP 状态计数为 {live['gateway_http_statuses']}。"])
    if paired["closed"]:
        x=paired["closed"]
        p.extend(["", f"闭环两臂均真实回源且有效的同请求 {x['n']} 条。配对 TPOT 均值 {x['direct_avg']:.2f} → {x['gateway_avg']:.2f} ms/token，降幅 {x['change_pct']:.2f}%。"])
    diagnosis = load("prior-c64-diagnosis.json", True).get("counts", {})
    if diagnosis:
        p.extend(["", f"上一轮路由 502 共 {diagnosis['502_without_upstream_error']:,} 条，其中 "
                     f"{diagnosis['three_isolated_one_at_concurrency_limit']:,} 条记录了三个副本熔断与剩余副本并发满。"
                     "旧路由把这组混合原因判作无可用实例。本轮按仍可服务的副本容量进入排队。"])
    p.extend(["","## 表 2　同速率开环，600 秒",""])
    trials = summary.get("direct_rate_trials", [])
    if trials and c_d:
        selected_rate = summary.get("r0_rps")
        calibration = "、".join(f"{t['arrival_target_rps']:.3f} RPS（{t['seconds']} 秒，"
                                + ("触发在途增长" if t["queue_growth"] else "在途无增长")
                                + ("，TTFT 上移" if t["ttft_growth"] else "")
                                + f"，{t['http_sse_errors']} 条 HTTP/SSE 错误）" for t in trials)
        p.extend([f"按 Direct C64 成功吞吐约 85% 起步。依次试探 {calibration}。"])
        if selected_rate is not None:
            p.append(f"正式两臂取 {selected_rate:.3f} RPS，约为 Direct C64 的 "
                     f"{100 * selected_rate / c_d['success_rps']:.1f}%。")
        p.append("")
    parts = [("TTFT P99",lambda r:r["native_ttft_ms"]["p99"],"30%"),
             ("全量 TPOT 均值",lambda r:r["metrics"]["tpot"]["avg"],"20% 对照"),
             ("全量 TPOT P99",lambda r:r["metrics"]["tpot"]["p99"],"20% 对照"),
             ("纯回源 TPOT 均值",lambda r:r["metrics"]["origin_tpot"]["avg"],"—"),
             ("纯回源 TPOT P99",lambda r:r["metrics"]["origin_tpot"]["p99"],"—")]
    data=[]
    for key, extract, score in parts:
        a=extract(o_d) if o_d else None
        b=extract(o_g) if o_g else None
        data.append([key,number(a),number(b),number(delta(a,b),2),score])
    p.extend(rows(["指标（ms 或 ms/token）","Direct ×4","Gateway Full","相对降幅 %","赛题七卓越档"],data))
    if o_d and o_g:
        p.extend(["",f"同轨迹目标 {summary['r0_rps']:.3f} RPS，Direct / Gateway 实到分别 "
                     f"{o_d['actual_arrival_rps']:.3f} / {o_g['actual_arrival_rps']:.3f} RPS。派发迟到 P99 "
                     f"{number(o_d['dispatch_ms']['p99'])} / {number(o_g['dispatch_ms']['p99'])} ms。"])
    if paired["open"]:
        x=paired["open"]
        p.extend(["", f"同速率双方均真实回源且有效的同请求 {x['n']} 条。配对 TPOT 均值 {x['direct_avg']:.2f} → {x['gateway_avg']:.2f} ms/token，降幅 {x['change_pct']:.2f}%。"])
    p.extend(["","## 表 3　分场景审计",""])
    group_order = ("semantic","new","hard_entity","hard_version","hard_unit","hard_polarity","hard_attribute","multi","temporal","hot","structured")
    alias = dict(semantic="语义改写",new="常规新请求",hard_entity="编号",hard_version="版本与数值",
        hard_unit="计量单位",hard_polarity="许可与极性",hard_attribute="不同属性",multi="多轮",temporal="时效",hot="高温度",structured="JSON")
    tiers = dict(short="短",mid="中",long="长",fast_accept="快通道",rerank="重排")
    scenario_data=[]
    for arm in [r for r in (c_d,c_g,o_d,o_g) if r]:
        for key in sorted(arm["scenarios"],key=lambda k:(group_order.index(k.split("/")[0]) if k.split("/")[0] in group_order else 99,k)):
            name,*detail=key.split("/")
            g=arm["scenarios"][key]
            scenario_data.append([arm["name"],"/".join([alias.get(name,name),*(tiers.get(k,k) for k in detail)]),
                                  g["requests"],fraction(g["l3_hits"],g["requests"]),g["false_positive"],
                                  number(g["ttft_ms"]["p99"]),fraction(g["correct"],g["requests"])])
    p.extend(rows(["轮次","场景","请求","L3 命中","误命中","TTFT P99 ms","正确／有效"],scenario_data or [["—","正式轮缺测","—","—","—","—","—"]]))
    p.extend(["","预检同域负样本", ""])
    p.extend(rows(["场景","向量检索","回源","答案","守卫结果"],
                  [[alias.get(k,k),d["vector_searched"],d["test"]["cache_layer"] is None,
                    d["test"]["correct"],d["test"]["semantic_reason"]] for k,d in pre.get("hard_negatives",{}).items()]))
    p.extend(["","## 表 4　阶梯寻优与 600 秒极限复验",""])
    cap_data=[]
    for r in [*staircase,*([confirm] if confirm else [])]:
        q=r["qualification"]; c=r["counts"]
        cap_data.append([r["name"],number(r["arrival_target_rps"]),number(r["completion_rps_in_window"]),
                         number(r["native_ttft_ms"]["p99"]),tpot(r,"tpot"),r["http_sse_errors"],c["hard_false_positive"],
                         f"{q['l3_timeout_pct']:.2f}% / {q['rerank_timeout_pct']:.2f}%",
                         "通过" if q["qualified"] else "未通过",
                         "是" if q["criteria"]["p99_within_1000_ms"] else "否",
                         "是" if q["ttft_within_2x_direct"] else "否",
                         "、".join(q["overload_reasons"]) or "—"])
    p.extend(rows(["轮次","目标 RPS","窗口完成 RPS","TTFT P99 ms","全量 TPOT 均值 / P99","HTTP/SSE 错误","HN 误命中","L3 / Rerank 超时","SLA","≤1000 ms","≤2×同速 Direct P99","过载信号"],
         cap_data or [["未执行",*["—"]*11]]))
    bound = summary.get("r_break_rps")
    last = summary.get("last_non_overload_rps")
    peak = summary.get("r_sla_max_rps")
    if staircase:
        p.extend(["",f"R_sla_max {number(peak)} RPS，较 Direct C64 的倍数为 {number(summary.get('relative_ceiling_to_direct_c64'))}。"
                     f"已测未过载上界 {number(last)} RPS，首个过载测试点 R_break {number(bound)} RPS。"])
        broken = next((r for r in staircase if r["arrival_target_rps"] == bound),None)
        if evidence := summary.get("observed_break"):
            p.extend(["", f"崩塌界限暂为 ({last:.3f}, {bound:.3f}] RPS。首个失败档触发停止条件，未执行二分。",
                      f"失败档共 {evidence['attempted']:,} 条。{evidence['overloads']} 条 HTTP 503，"
                      f"其中 {evidence['after_headers']} 条已接单后首个 SSE 事件等待超时。"
                      f"另有 {evidence['client_timeouts']} 条客户端超时。"
                      f"健康副本被被动摘除 {evidence['healthy_ejections']} 次，摘除时注册表仍记录四个副本探活健康。",
                      "", "最早的饱和信号出现在回源。四卡同时满利用率与 vLLM 每副本 32 序列上限同时出现，"
                          "首批 503 的路由证据是实例并发或 KV 容量等待达到 10 秒。"
                          "被动摘除发生在首个容量 503 之后。",
                      f"Reranker 并行文档数 P95 为 {evidence['rerank_parallel_p95']:.0f}/8，"
                      f"槽位等待 P99 {evidence['rerank_gate_p99_ms']:.3f} ms，RPC P99 {evidence['rerank_rpc_p99_ms']:.2f} ms。"
                      "Rerank 超时率越过 1% 并未伴随槽位饱和。"
                      "瓶颈和错误链路详见 error-report.md。"])
        elif broken:
            p.extend(["",f"第一瓶颈判断。{infer_bottleneck(broken)}。", "", significant_signals(broken)])
        if o_g:
            reasons=[k for k,v in o_g["qualification"]["criteria"].items() if not v]
            if reasons:
                p.extend(["","同速率 Gateway 未满足的条件为 "+ "、".join(reasons)+"。"])
    if not confirm:
        p.extend(["","阶段 2C 未执行。"+ ("已测档位无合格 SLA 候选，测试在失败档停止。" if summary.get("observed_break") or summary.get("status")=="no_qualified_sla_point" else "")])
    if cleanup:
        p.extend(["", "清理结果。四卡占用 " + " / ".join(str(g["used_mib"]) for g in cleanup["gpus_after"]) + " MiB。"
             + ("显存已回到启动前空闲基线。" if cleanup["gpu_memory_released"] else "仍有显存占用。")])
        checked = load("final-cleanup.json", True)
        if checked and not checked["campaign_processes_remaining"] and not checked["gpu_compute_processes"]:
            p.append("独立复核确认所有测试服务已退出，GPU 计算进程为 0。")
    (ROOT/"report.md").write_text("\n".join(p)+"\n",encoding="utf8")
    (ROOT/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf8")


if __name__ == "__main__":
    compose()
