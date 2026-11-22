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


def common_origin(a,b,root=ROOT):
    if not a or not b:
        return None
    def best(result):
        file = root/result["name"]/"requests-verified.csv"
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


def accuracy(counters, prefix="deterministic", denominator="deterministic"):
    total = counters[denominator]
    return (fraction(counters[prefix + "_correct"], total),
            fraction(counters[prefix + "_strict_correct"], total))


def compose():
    summary = load("summary.json",True)
    targeted = load("targeted-preflight.json", True)
    phase0 = load("preflight.json", True)
    pre = phase0 or {"passed": False, "checks": {}}
    cleanup = load("cleanup.json",True)
    deployment = load("deployment.json", True)
    workload = load("workload-manifest.json", True)
    model = deployment.get("model", {})
    topology = deployment.get("topology", {})
    selected = load("selected-build.json")
    runs = summary.get("runs",{})
    c_d,c_g = (runs.get(k) for k in ("closed_direct","closed_gateway"))
    o_d,o_g = (runs.get(k) for k in ("open_direct","open_gateway"))
    confirm = runs.get("ceiling_confirmation")
    staircase = summary.get("sweep",[])
    paired = {"closed":common_origin(c_d,c_g), "open":common_origin(o_d,o_g)}
    summary["common_origin_client_tpot"] = paired
    status = {"targeted_preflight_rejected":"定向核验未通过，阶段 0 与正式压测未启动",
              "setup_failed":"部署或审计中止，阶段 0 与正式压测未启动",
              "preflight_rejected":"阶段 0 未通过，正式压测未发出请求",
              "warmup_failed":"正式预热未通过，停止后续测试",
              "c64_direct_failed":"Direct C64 缺少有效对照数据，流程已停止",
              "c64_aborted":"Gateway C64 触发运行中停止条件，流程已停止",
              "c64_gate_failed":"Gateway C64 未通过硬门禁，阶段 2 未执行",
              "open_comparison_invalid":"开放环路对照未通过轨迹与原始记录校验",
              "open_comparison_gate_failed":"同速率开环对照出现缓存语义门禁违规",
              "open_sweep_safety_failed":"阶梯核验发现实际缓存策略违规，后续测试已停止",
              "no_qualified_sla_point":"阶梯测得的档位均未满足全部 SLA，缺少可做 600 秒复验的合格档位",
              "long_confirmation_pass":"完成 600 秒复验并满足用户给定的 SLA",
              "long_confirmation_failed":"完成 600 秒复验，复验未满足全部 SLA",
              "interrupted":"压测中止，以下列出已核验的阶段",
              "running":"报告整理到以下已核验阶段"}.get(summary.get("status"))
    if phase0 and not pre["passed"]:
        status = "阶段 0 未通过，正式压测未发出请求"
    status = status or "已完成的阶段见下表"
    phase0_display = f"{sum(pre['checks'].values())}/18" if phase0 else "未启动"
    p = ["# RouteCache 四卡 DeepSeek-R1-Distill-Qwen-32B AWQ INT4 综合评测", "", f"**{status}。**",
         "",f"阶段 0 {phase0_display}。使用 AIPerf 0.13.0 与冻结的 150,000 条唯一请求、72 个锚点，冻结语料中的结构化请求使用 JSON。",
         "",f"Linux AMD64 网关 SHA256 为 {selected['gateway_sha256']}。配置、ONNX 侧车和归档数据集的哈希见 selected-build.json。"]
    if model:
        p.extend(["", f"模型为 {model['name']}，AWQ INT4，四个权重分片共 {model['weight_bytes']:,} 字节。各分片 SHA256 见 deployment.json。 [权重来源](https://huggingface.co/{model['repo']}/tree/{model['repo_revision']})",
                  f"统一使用闭合空思考块的模板，SHA256 为 {model['chat_template_sha256']}。",
                  f"四卡每卡一个 {topology['dtype']} 副本，TP={topology['tensor_parallel_size']}，"
                  f"{topology['max_model_len']} 上下文，{topology['max_num_seqs']} 序列，"
                  f"{topology['max_num_batched_tokens']} 批次 token，显存使用上限为 {topology['gpu_memory_utilization']:.2f}。"
                  f"实测 KV 容量为 {deployment.get('kv_capacity_tokens',[])} token。"])
    if workload.get("tokenizer_validation"):
        audit=workload["tokenizer_validation"]
        max_tokens=workload["token_distributions"]["requests"]["input_plus_max_tokens"]["max"]
        p.extend(["",f"用 DeepSeek 原生分词器和实际挂载的闭合模板核验 150,000 条请求与 72 个锚点，"
                     f"最大输入加请求输出上限为 {max_tokens:,} token。"
                     f"标准答案长度大于冻结输出上限的请求共 {audit['counts'].get('requests_expected_output_above_max_tokens',0):,} 条，"
                     f"锚点共 {audit['counts'].get('warmup_expected_output_above_max_tokens',0):,} 条。"
                     "分位及标注口径见 workload-manifest.json。"])
    if pre.get("exception"):
        p.extend(["",f"阶段 0 失败为 `{pre['exception']}`。"])
        if smoke := pre.get("four_origin_smoke"):
            p.append(f"直连四副本精确匹配 {sum(bool(x.get('strict_correct')) for x in smoke)}/{len(smoke)}，"
                     f"输出思考标记或推理字段的副本数为 {sum(bool(x.get('thought_output')) for x in smoke)}。")
    p.extend(["", "两种答案口径从原始 SSE 文本独立计算。事实一致接受一个不改变数字的中文标点微差。"
                  "结构化答案按 JSON 值核对，高温度有效性另计。逐字匹配要求与标准答案原文相同。"
                  "缓存回放还须逐字等于 Redis 实际保存的对应锚点文本。"])
    if summary.get("failure"):
        p.extend(["", "停止原因见 [错误报告](error-report.md)。"])
    if phase0 and not pre["passed"]:
        p.extend(["", f"阶段 0 执行 {len(pre['checks'])} 项，未执行 {18-len(pre['checks'])} 项。"
                      "完整停止原因和请求证据见 [错误报告](error-report.md)。"])
    p.extend(["", "每轮重置前缀缓存并用同一批锚点预热。开环轨迹从原始语料抽样，只添加到达时间戳，Direct 与 Gateway 共用同速率对照轨迹。TTFT 取 AIPerf 原生聚合。客户端 TPOT 按 SSE 首末有效内容间隔除以模型上报生成 token 数减一。纯回源 TPOT 只统计真实回源 SSE 请求。",
              "", "## 表 1　闭环 C64，600 秒", ""])
    p.extend(rows(["组别","成功 RPS","TTFT P99 ms","全量 TPOT 均值 / P99 ms","纯回源 TPOT 均值 / P99 ms",
                   "L3 命中","Hard Negative 误命中","绕过合规","事实一致率","严格逐字匹配率","HTTP/SSE 错误"],
        [[label,*([number(r["success_rps"]),number(r["native_ttft_ms"]["p99"]),tpot(r,"tpot"),tpot(r,"origin_tpot"),
             fraction(c["l3_hits"],c["records"]),c["hard_false_positive"],fraction(c["bypass_compliant"],c["bypass_total"]),
             *accuracy(c),r["http_sse_errors"]]
             if r and (c:=r["counts"]) else ["未执行"]+["—"]*9)]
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
    if o_d and o_g:
        p.extend(["", "同速率确定性请求事实一致率与逐字匹配率"])
        p.extend(rows(["组别","事实一致率","严格逐字匹配率"],
                      [[label,*accuracy(r["counts"])] for label,r in (("Direct ×4",o_d),("Gateway Full",o_g))]))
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
                                  number(g["ttft_ms"]["p99"]),fraction(g["correct"],g["requests"]),fraction(g["strict_correct"],g["requests"])])
    p.extend(rows(["轮次","场景","请求","L3 命中","误命中","TTFT P99 ms","事实一致／有效","严格逐字匹配"],
                  scenario_data or [["—","正式轮缺测",*["—"]*6]]))
    audited_warmup = []
    for receipt in sorted(ROOT.glob("*/warmup-results.json")):
        entries = load(str(receipt.relative_to(ROOT)))
        store = load(str(receipt.parent.relative_to(ROOT) / "cache-anchor-texts.json"), True)
        audited_warmup.append([receipt.parent.name,len(entries),fraction(sum(row["correct"] for row in entries),len(entries)),
                              fraction(sum(row.get("strict_correct",False) for row in entries),len(entries)),
                              f"{len(store)}/72" if "gateway" in receipt.parent.name or receipt.parent.name.startswith(("2B","2C")) else "—"])
    if audited_warmup:
        p.extend(["","预热锚点双口径核验", ""])
        p.extend(rows(["轮次","实测锚点数","事实一致率","严格逐字匹配率","已核对 Redis 写回"],audited_warmup))
    p.extend(["","预检同域负样本", ""])
    negatives = []
    for key, d in pre.get("hard_negatives", {}).items():
        a, trial = d["anchor"], d.get("test")
        negatives.append([alias.get(key,key),a.get("correct"),a.get("strict_correct"),
                          bool(d.get("anchor_writeback")),d["vector_searched"],
                          bool(trial and trial.get("backend_id") and trial.get("cache_outcome")=="MISS"),
                          trial.get("correct") if trial else "未发出",trial.get("strict_correct") if trial else "—",
                          trial.get("semantic_reason") if trial else "—"])
    p.extend(rows(["场景","锚点事实一致","锚点逐字匹配","已核验写回","向量检索","回源",
                   "负样本事实一致","负样本逐字匹配","守卫结果"],negatives))
    p.extend(["","## 表 4　阶梯寻优与 600 秒极限复验",""])
    cap_data=[]
    for r in [*staircase,*([confirm] if confirm else [])]:
        q=r["qualification"]; c=r["counts"]
        cap_data.append([r["name"],number(r["arrival_target_rps"]),number(r["completion_rps_in_window"]),
                         number(r["native_ttft_ms"]["p99"]),tpot(r,"tpot"),r["http_sse_errors"],
                         r["healthy_ejections"],c["hard_false_positive"],
                         fraction(c["l3_hits_fact_correct"],c["l3_hits"]),
                         fraction(c["l3_hits_replay_exact"],c["l3_hits"]),
                         *accuracy(c, "origin_deterministic", "origin_deterministic_complete"),
                         f"{q['l3_timeout_pct']:.2f}% / {q['rerank_timeout_pct']:.2f}%",
                         "通过" if q["qualified"] else "未通过",
                         "是" if q["criteria"]["p99_within_direct_c64"] else "否",
                         "是" if q["ttft_within_1000"] else "否",
                         "是" if q["ttft_within_2x_direct"] else "否",
                         "、".join(q["overload_reasons"]) or "—"])
    p.extend(rows(["轮次","目标 RPS","窗口完成 RPS","TTFT P99 ms","全量 TPOT 均值 / P99","HTTP/SSE 错误",
                   "健康摘除","HN 误命中","L3 事实一致","L3 逐字回放","回源事实一致","回源逐字匹配","L3 / Rerank 超时","SLA",
                   "≤Direct C64 P99","≤1000 ms","≤2×同速 Direct P99","过载信号"],
                   cap_data or [["未执行",*["—"]*17]]))
    bound = summary.get("r_break_rps")
    last = summary.get("last_non_overload_rps")
    peak = summary.get("r_sla_max_rps")
    if staircase:
        p.extend(["", f"R_sla_max 为 {number(peak)} RPS，较 Direct C64 的倍数为 {number(summary.get('relative_ceiling_to_direct_c64'))}。",
                     f"首个实测过载档为 {number(summary.get('r_break_first_observed_rps'),3)} RPS。"
                     f"二分后最后未过载档为 {number(last,3)} RPS，最低已测过载档为 {number(bound,3)} RPS。"
                     f"共完成 {summary.get('binary_refinements',0)} 次二分。",
                     f"主延迟 SLA 为 DeepSeek Direct C64 P99 {number(summary.get('sla',{}).get('max_ttft_p99_ms'))} ms。"])
        broken = next((r for r in staircase if r["name"] == summary.get("r_break_first_arm")),None)
        if broken:
            p.extend(["", f"首个瓶颈判断。{infer_bottleneck(broken)}。", "", significant_signals(broken)])
        if confirm:
            p.append(f"600 秒复验目标为 {number(summary.get('confirmation_target_rps'),3)} RPS，"
                     f"相对 Direct C64 为 {number(summary.get('confirmation_multiple_of_direct_c64'))} 倍。")
    if not confirm:
        p.extend(["","阶段 2C 未执行。"+ ("已测档位无合格候选。" if summary.get("status")=="no_qualified_sla_point" else "")])
    prior = load("qwen-comparison.json",True)
    if prior:
        fixed = prior["runs"]
        def p99(r):
            return r["native_ttft_ms"]["p99"] if r else None
        def drop(d,g):
            v = delta(p99(d),p99(g))
            return number(v)+"%" if v is not None else "未测"
        def fmt(v):
            return number(v) if v is not None else "未测"
        p.extend(["","## 与 Qwen36-27B INT4 的同口径简表",""])
        p.extend(rows(["指标","Qwen36-27B INT4","R1-Distill-Qwen-32B AWQ INT4"],[
            ["阶段 0 通过项","18/18",phase0_display],
            ["C64 Direct TTFT P99（ms）",fmt(p99(fixed["closed_direct"])),fmt(p99(c_d))],
            ["C64 Direct 成功 RPS",fmt(fixed["closed_direct"]["success_rps"]),fmt(c_d["success_rps"] if c_d else None)],
            ["C64 Gateway 成功 RPS",fmt(fixed["closed_gateway"]["success_rps"]),fmt(c_g["success_rps"] if c_g else None)],
            ["C64 Gateway TTFT P99（ms）",fmt(p99(fixed["closed_gateway"])),fmt(p99(c_g))],
            ["2A 同速率目标 RPS",fmt(prior["r0_rps"]),fmt(summary.get("r0_rps"))],
            ["2A TTFT P99 降幅",drop(fixed["open_direct"],fixed["open_gateway"]),drop(o_d,o_g)],
            ["2B 首个过载档（RPS）",fmt(prior["r_break_rps"]),fmt(summary.get("r_break_first_observed_rps"))],
        ]))
        p.extend(["", "两组各自按 Direct C64 标定 2A 到达速率。2B 的 SLA 口径在本次按要求改为 Direct C64 的 TTFT P99，表中比较首个过载档。"])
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
