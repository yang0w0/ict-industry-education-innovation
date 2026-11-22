"""Closed-window report only; never starts services or reads/reparses raw SSE."""
from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import statistics

HERE = Path(__file__).resolve().parent
MIB = 1024 ** 2
GIB = 1024 ** 3
ROLES = ("gateway", "embedding", "reranker", "qdrant", "mock", "aiperf_client", "controller_capture")
ROLE_NAMES = {"gateway": "Gateway", "embedding": "embedding", "reranker": "reranker", "qdrant": "Qdrant",
              "mock": "Mock", "aiperf_client": "客户端/未单列受控子进程", "controller_capture": "控制器/采集"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def number(value, digits=4):
    return "未测" if value is None else f"{value:.{digits}f}"


def stat(values):
    ordered = sorted(values)
    if not ordered:
        return {"count": 0, "mean": None, **{p: None for p in ("p50", "p90", "p95", "p99")}}
    return {"count": len(values), "mean": statistics.fmean(values),
            **{"p"+str(p): ordered[math.ceil(len(ordered)*p/100)-1] for p in (50, 90, 95, 99)}}


def csv_groups(path, independent):
    groups = collections.defaultdict(lambda: {"requests": 0, "successful": 0, "units": 0,
        "backend_units": 0, "ttft": [], "tpot": [], "decode": []})
    ids = set()
    paths = collections.Counter()
    cohorts = collections.Counter()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            identity = row["session_id"]
            if identity in ids:
                raise ValueError("Duplicate classified request ID")
            ids.add(identity)
            cohort, actual = row["cohort"], row["path"]
            paths[actual] += 1
            cohorts[cohort] += 1
            keys = [("ALL", "ALL"), (cohort, "ALL"), ("ALL", actual), (cohort, actual)]
            if row["cache_status"] == "HIT":
                keys.append(("ALL", "HIT"))
            for key in keys:
                group = groups[key]
                group["requests"] += 1
                if row["success"] != "True":
                    continue
                group["successful"] += 1
                group["units"] += int(row["completion_units"])
                group["ttft"].append(float(row["ttft_content_ms"]))
                group["tpot"].append(float(row["delivery_tpot_ms"]))
                if row["mock_generation_status"] == "completed":
                    group["backend_units"] += int(row["completion_units"])
                    group["decode"].append(float(row["mock_decode_ms_per_unit"]))
    assert len(ids) == independent["expected_count"]
    assert dict(paths) == independent["path_counts"] and dict(cohorts) == independent["cohort_counts"]
    assert groups[("ALL", "ALL")]["units"] == independent["counts"]["completion_units"]
    assert math.isclose(statistics.fmean(groups[("ALL", "ALL")]["tpot"]),
                        independent["independent_request_arithmetic_mean_tpot_ms"], abs_tol=1e-10)
    result = {}
    for key, group in groups.items():
        result["/".join(key)] = {"requests": group["requests"], "successful": group["successful"],
            "failed": group["requests"]-group["successful"], "units": group["units"],
            "backend_units": group["backend_units"], "ttft_ms": stat(group["ttft"]),
            "request_tpot_mean_ms": statistics.fmean(group["tpot"]) if group["tpot"] else None,
            "request_tpot_p99_ms": stat(group["tpot"])["p99"],
            "mock_decode_mean_ms_per_unit": statistics.fmean(group["decode"]) if group["decode"] else None,
            "mock_decode_requests": len(group["decode"])}
    return result


def resource_summary(path):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    identities = {}
    role_rss = collections.defaultdict(list)
    issues = []
    for row in rows:
        rss = collections.Counter()
        seen = set()
        for process in row["processes"]:
            key = (process["pid"], process["create_time"])
            if key in seen:
                raise ValueError("Duplicate PID+creation identity in resource sample")
            seen.add(key)
            role = process["role"]
            rss[role] += process["rss"]
            series = identities.setdefault(key, {"role": role, "samples": []})
            assert series["role"] == role
            series["samples"].append({"at_utc": row["at_utc"], "cpu_seconds": process["cpu_seconds"]})
        for role in ROLES:
            if role in rss:
                role_rss[role].append(rss[role])
    result = {}
    for role in ROLES:
        selected = [(key, v) for key,v in identities.items() if v["role"] == role]
        intervals = []
        for key, value in selected:
            samples = value["samples"]
            delta = samples[-1]["cpu_seconds"]-samples[0]["cpu_seconds"] if len(samples)>1 else None
            if delta is not None and delta < 0:
                issues.append({"identity": list(key), "reason": "nonmonotone CPU counter"})
                delta = None
            intervals.append({"pid": key[0], "create_time": key[1], "samples": len(samples),
                              "first_observed_utc": samples[0]["at_utc"], "last_observed_utc": samples[-1]["at_utc"],
                              "observed_cpu_delta_seconds": delta})
        observed = [v["observed_cpu_delta_seconds"] for v in intervals if v["observed_cpu_delta_seconds"] is not None]
        result[role] = {"observed": bool(selected), "identities": len(selected),
            "rss_sum_sample_peak_bytes": max(role_rss[role]) if role_rss[role] else None,
            "rss_sum_sample_mean_bytes": statistics.fmean(role_rss[role]) if role_rss[role] else None,
            "observed_cpu_delta_sum_seconds": math.fsum(observed) if observed else None,
            "cpu_delta_measured_identities": len(observed),
            "single_sample_cpu_unmeasured_identities": sum(v["samples"]<2 for v in intervals),
            "identity_intervals": intervals}
    first, last = rows[0]["at_utc"], rows[-1]["at_utc"]
    return {"source": str(path), "sha256": sha(path), "samples": len(rows),
            "first_observed_utc": first, "last_observed_utc": last,
            "observed_span_seconds": (dt.datetime.fromisoformat(last)-dt.datetime.fromisoformat(first)).total_seconds(),
            "cpu_scope": "Sum of last-first cumulative CPU for each PID+creation identity inside its sampled interval; not lifetime CPU, excludes unsampled process creation/exit tails; interval includes client export/drain observation",
            "rss_scope": "At each sample sum RSS by recorded role; report sampled sum peak/mean, not continuous peak or physical unique memory",
            "collector_role_limitation": "aiperf_client is the collector fallback for controlled descendants without a named native role; not proof every included helper is an AIPerf worker",
            "roles": result, "issues": issues,
            "minimum_available_memory_bytes": min(v["available_memory_bytes"] for v in rows),
            "minimum_volume_free_bytes": min(v["volume_free_bytes"] for v in rows),
            "maximum_sampled_arm_evidence_bytes": max(v["evidence_bytes"] for v in rows),
            "maximum_sampled_aggregate_evidence_bytes": max(v["aggregate_evidence_bytes"] for v in rows),
            "inventory_error_samples": sum(bool(v.get("inventory_errors")) for v in rows),
            "host_cpu_percent_sample_mean": statistics.fmean(v["host_cpu_percent"] for v in rows),
            "host_cpu_percent_sample_peak": max(v["host_cpu_percent"] for v in rows)}


def link(path, label=None):
    return "["+(label or path.name)+"](<"+path.as_posix()+">)"


def generate(screen):
    screen = screen.resolve(strict=True)
    if HERE not in screen.parents:
        raise ValueError("Only this task's owned closed screen directories may be reported")
    protocol_path = screen / "protocol.json"
    protocol = read(protocol_path)
    candidate_paths = [p for p in screen.parent.glob('candidate-v*.json')
                       if sha(p) == protocol["candidate"]["candidate_receipt_sha256"]]
    if len(candidate_paths) != 1:
        raise ValueError('Protocol must bind exactly one candidate receipt')
    candidate_path = candidate_paths[0]
    candidate = read(candidate_path)
    revision = int(candidate_path.stem.split('-v')[-1])
    round_number = int(screen.parent.name.split('-')[-1])
    hypothesis_description = {
        4: "显式中文基数词缓存层名绑定cache_layer，减少与其他层级事实混淆造成的REPEAT拒绝",
        7: "只对完整覆盖的等价配置属性问题复用真实embedding计算，同时保持原始记录身份、rerank输入、真实向量检索和每请求独立判定；预期降低重复计算和准入占用"
    }.get(revision, candidate.get('main_hypothesis','未记录'))
    assert sha(candidate_path) == protocol["candidate"]["candidate_receipt_sha256"]
    assert candidate["binary"]["sha256"] == protocol["candidate"]["binary"]["sha256"]
    producer_path = screen / "summary.json"
    producer = read(producer_path)
    producer_by_arm = {v["arm"]:v for v in producer["arms"]}
    sources = [protocol_path, candidate_path, producer_path]
    review_path=screen.parent/f'independent-review-v{revision}.json'
    if review_path.exists() and protocol['candidate'].get('independent_review_sha256'):
        assert sha(review_path)==protocol['candidate']['independent_review_sha256']
        sources.append(review_path)
    for patch in candidate.get('patch_chain',[candidate['patch']]):
        patch_path=Path(patch['path'])
        assert sha(patch_path)==patch['sha256']
        sources.append(patch_path)
    arms = {}
    for arm in ("baseline", "l3"):
        folder = screen / "batches" / ("c1024-"+arm)
        native_path = folder / "artifacts/profile_export_aiperf.json"
        verification_path = folder / "independent-verification.json"
        window_path = folder / "window.json"
        final_path = folder / "final-resource-check.json"
        v, n, w, f = read(verification_path), read(native_path), read(window_path), read(final_path)
        assert v["passed"] and f["passed"] and w["state"] == "complete" and w["exit_code"] == 0
        assert v["native_export_original"] == n and not v["integrity_issues"]
        assert v["inputs"][str(native_path)]["sha256"] == sha(native_path)
        assert n["is_complete"] and not n["was_cancelled"] and not n["error_summary"]
        assert v['counts']['successful_complete'] == 65536 and v['valid_tpot_requests'] == 65536
        assert not v['request_error_classification']
        groups = csv_groups(folder / "classified-requests.csv", v)
        assert groups["ALL/ALL"]["backend_units"] == v["counts"]["backend_new_mock_work_units_observed"]
        new_producer = next(g for g in producer_by_arm[arm]["groups"] if g["cohort"] == "NEW" and g["path"] == "ALL")
        assert math.isclose(groups["NEW/ALL"]["request_tpot_p99_ms"], new_producer["new_window_p99_ms"], abs_tol=1e-12)
        resources = resource_summary(folder / "resources.jsonl")
        arms[arm] = {"folder": folder, "native": n, "verification": v, "window": w, "final": f,
                     "groups": groups, "resources": resources, "producer": producer_by_arm[arm]}
        sources += [native_path, verification_path, window_path, final_path, folder/"resources.jsonl", folder/"classified-requests.csv"]
    fingerprints = {str(path):sha(path) for path in sources}
    config_path = screen/'batches/c1024-l3/native/gateway-config-redacted.json'
    l3_config = read(config_path)['cache']['l3']
    fingerprints[str(config_path)] = sha(config_path)
    lifecycle_path = screen/'native-stack/lifecycle.jsonl'
    lifecycle = [json.loads(line) for line in lifecycle_path.read_text(encoding='utf-8').splitlines() if line.strip()]
    mock_commands = [v['argv'] for v in lifecycle if v.get('event')=='PROCESS_PREPARED' and v.get('name')=='mock']
    assert len(mock_commands)==2
    normalized_commands = []
    for command in mock_commands:
        normalized_commands.append(command[:command.index('-addr')]+command[command.index('-addr')+2:])
    assert normalized_commands[0]==normalized_commands[1]
    fingerprints[str(lifecycle_path)] = sha(lifecycle_path)
    d, o = arms["baseline"], arms["l3"]
    comparisons = []
    for name, left, right, target in (
        ("TTFT P99（原生，主指标）", d["native"]["time_to_first_token"]["p99"], o["native"]["time_to_first_token"]["p99"], .5),
        ("TTFT P99（raw最近秩保护项）", d["verification"]["independent_ttft_ms"]["p99"], o["verification"]["independent_ttft_ms"]["p99"], .5),
        ("全请求TPOT算术均值（主指标）", d["groups"]["ALL/ALL"]["request_tpot_mean_ms"], o["groups"]["ALL/ALL"]["request_tpot_mean_ms"], .2),
        ("NEW正文窗口P99（独立附加项）", d["groups"]["NEW/ALL"]["request_tpot_p99_ms"], o["groups"]["NEW/ALL"]["request_tpot_p99_ms"], .3)):
        improvement = 1-right/left
        comparisons.append({"name":name, "baseline":left, "candidate":right, "reduction":improvement,
                            "required_reduction":target, "allowed_candidate_upper_bound":left*(1-target),
                            "gap_percentage_points":(target-improvement)*100, "passed":improvement>=target})
    result = {"schema":"closed_screen_detailed_resource_report_v1", "created_at_utc":dt.datetime.now(dt.timezone.utc).isoformat(),
              "screen":str(screen), "producer_script_sha256":sha(Path(__file__)), "input_sha256":fingerprints,
              "metric_comparisons":comparisons, "formal_independent_pair_count":0,
              "both_arm_mock_commands_match_except_address":True, "mock_command":normalized_commands[0],
              "resources":{arm:a["resources"] for arm,a in arms.items()},
              "groups":{arm:a["groups"] for arm,a in arms.items()},
              "sources_unchanged_during_generation":True, "all_targets_passed":all(v["passed"] for v in comparisons)}
    previous_path = HERE/'round-001/screen/resource-summary.json'
    previous = read(previous_path) if round_number > 1 else None
    if previous:
        fingerprints[str(previous_path)] = sha(previous_path)
        comparison_rows = []
        for arm in ('baseline', 'l3'):
            for role in ROLES:
                before = previous['resources'][arm]['roles'][role]
                after = arms[arm]['resources']['roles'][role]
                row = {'arm': arm, 'role': role}
                for field in ('observed_cpu_delta_sum_seconds', 'rss_sum_sample_peak_bytes', 'rss_sum_sample_mean_bytes'):
                    old, new = before[field], after[field]
                    row[field] = {'round001': old, 'current': new,
                                  'change_percent': (new/old-1)*100 if old and new is not None else None}
                comparison_rows.append(row)
        result['previous_round_resource_comparison'] = {
            'source': str(previous_path), 'sha256': fingerprints[str(previous_path)],
            'scope': 'Same collector role, sampled RSS and per-identity last-minus-first CPU definitions; observation spans and identities differ. Absolute sampled-interval comparison is descriptive and does not identify a causal source change.',
            'observation_spans': {arm: {'round001_seconds': previous['resources'][arm]['observed_span_seconds'],
                                      'current_seconds': arms[arm]['resources']['observed_span_seconds'],
                                      'round001_samples': previous['resources'][arm]['samples'],
                                      'current_samples': arms[arm]['resources']['samples']}
                                  for arm in ('baseline', 'l3')},
            'rows': comparison_rows}
    lines = [f"# 第{round_number:03d}轮 C1024 严格50/50完整报告", "",
        "本轮完整配对有效、两臂各65536请求且零请求错误；性能目标未通过。原生TTFT P99恶化，TPOT请求均值只有小幅改善，NEW正文窗口P99也未达到独立30%门槛。候选不得标为完成。正式600秒长稳与同候选至少3次独立正式配对均为0次。", "",
        "## 冻结口径与版本", "",
        "主比较D为直连Mock、O为完整Gateway；两臂串行、闭环并发上限1024、同一固定65536条序列单次顺序发送，NEW/REPEAT各32768；不循环抽样。四条相同预置请求、探针与预热不计成绩。L3按臂使用新collection，相关依赖实际共存成本见资源表。", "",
        "主TPOT = 每个完整请求的(最后非空正文时间−首个非空正文时间)/(usage输出工作单位数−1)，再对全体完整请求取算术均值；单正文回放的实测区间可为0，缺失时间不能补0。NEW附加指标对同一公式仅选NEW请求取最近秩P99，既不是NEW TTFT，也不是start→last或TPOT总体P99。", "",
        "TTFT主P99采用AIPerf原生线性插值，raw分组分位数采用最近秩，两者均保留。单位均为合成Mock工作单位；缓存回放交付与后端新生成分列，不能解读为真实模型token或后端推理加速。官方原文没有明确TPOT聚合定义，本地阈值不能冒称官方验收。", "",
        f"受测源码提交 `{candidate['source_commit']}`，工作树带补丁；基础受测提交 `{candidate['base_tested_source_commit']}`。受测二进制SHA-256 `{candidate['binary']['sha256']}`；补丁SHA-256 `{candidate['patch']['sha256']}`。仅该封存二进制与补丁身份对应本轮成绩。", "",
        f"构建命令：`{candidate['build']['command']}`；环境 `CGO_ENABLED=0,GOMAXPROCS=4`。配置差异 `{json.dumps(candidate['configuration_difference'])}`。本轮主假设：{hypothesis_description}；冻结原文、补丁范围和验证见{link(candidate_path)}及{link(Path(candidate['patch']['path']))}。", "",
        f"输入SHA-256 `{protocol['input_sha256']}`；标签SHA-256 `{protocol['labels_sha256']}`。采集器两臂一致：native进程日志gzip6、AIPerf原生JSONL使用任务内gzip1存储适配、相同原生字段与序列化、WARNING日志、完整HTTP trace和raw SSE。采集器源文件哈希、固定依赖模型/Mock二进制见{link(protocol_path)}。", "",
        "固定Mock曲线：基础120ms，queue阈值16、每档30ms、上限800ms；基础decode 8ms/单位，batch阈值6、斜率0.08、最高4倍；输出20–80工作单位，prefix容量64、命中因子0.25；max-inflight=1024，错误率/过载注入率均0，seed=2026110101。模型显示别名DeepSeek33BV3指向Mock，并非真实DeepSeek推理。相同配置/seed不代表两臂每个请求实际输出逐一等长，实际长度分布和总量完整列出。", "",
        f"L3实测配置：max_concurrent_queries={l3_config['max_concurrent_queries']}、query_budget_ms={l3_config['query_budget_ms']}、embedding/reranker timeout分别{l3_config['embedding']['timeout_ms']}/{l3_config['reranker']['timeout_ms']}ms、rerank_candidates={l3_config['rerank_candidates']}、dense/sparse/fused={l3_config['dense_candidates']}/{l3_config['sparse_candidates']}/{l3_config['fused_candidates']}、Qdrant search_concurrency={l3_config['vector_store']['search_concurrency']}；分数threshold={l3_config['score']['threshold']}、margin={l3_config['score']['margin']}。这些配置不是本轮调整变量；完整脱敏配置见{link(config_path)}。", "",
        "## 主验收与差距", "", "|指标|D|O|改善率|门槛|O必须不超过|差距百分点|结果|", "|---|---:|---:|---:|---:|---:|---:|---|"]
    for c in comparisons:
        lines.append(f"|{c['name']}|{number(c['baseline'],6)}|{number(c['candidate'],6)}|{c['reduction']*100:.6f}%|{c['required_reduction']*100:.0f}%|{number(c['allowed_candidate_upper_bound'],6)}|{c['gap_percentage_points']:.6f}|{'通过' if c['passed'] else '未通过'}|")
    lines += ["", "裁决使用未四舍五入原值。TPOT均值门槛独立保留，NEW窗口P99不替代主均值。", "", "## TTFT与交付", "",
              "|路径|原生TTFT均值ms|P50|P90|P95|P99|全请求TPOT均值ms/单位|", "|---|---:|---:|---:|---:|---:|---:|"]
    for arm,a in arms.items():
        t=a["native"]["time_to_first_token"]
        lines.append("|"+arm+"|"+"|".join(number(t[k],6) for k in ("avg","p50","p90","p95","p99"))+"|"+number(a['groups']['ALL/ALL']['request_tpot_mean_ms'],8)+"|")
    lines += ["", "|路径|原生请求吞吐req/s|原生交付工作单位/s|交付总工作单位|其中缓存交付|关联后端新生成量|后端生成量/原生窗口s|输出长度均值/最小/最大|正文事件数|正文UTF-8字节|", "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for arm,a in arms.items():
        n,v=a['native'],a['verification'];c=v['counts'];duration=n['benchmark_duration']['avg'];length=n['output_sequence_length']
        lines.append(f"|{arm}|{n['request_throughput']['avg']:.6f}|{n['output_token_throughput']['avg']:.6f}|{c['completion_units']}|{c.get('cache_delivery_units',0)}|{c['backend_new_mock_work_units_observed']}|{c['backend_new_mock_work_units_observed']/duration:.6f}|{length['avg']:.6f}/{length['min']:.0f}/{length['max']:.0f}|{c['content_events']}|{c['output_bytes']}|")
    lines += ["", "生成量来自成绩请求的精确请求ID后端诊断关联，不含预置/探针。‘后端生成量/窗口’只是该配对成绩窗口内工作量归一化，不是单个模型decode速率。", "", "## 全分组（raw最近秩）", "",
              "|路径|类别/交付路径|请求/成功/失败|TTFT均值ms|P50|P90|P95|P99|TPOT请求均值|NEW窗口P99|", "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for arm,a in arms.items():
        for key,g in a['groups'].items():
            lines.append(f"|{arm}|{key}|{g['requests']}/{g['successful']}/{g['failed']}|"+"|".join(number(g['ttft_ms'][k]) for k in ('mean','p50','p90','p95','p99'))+f"|{number(g['request_tpot_mean_ms'],6)}|{number(g['request_tpot_p99_ms'],6) if key.startswith('NEW/') else '不适用'}|")
        for missing in ('HIT','MISS','L1_HIT','L2_HIT','L3_HIT','MERGED'):
            if 'ALL/'+missing not in a['groups']:
                lines.append(f"|{arm}|ALL/{missing}|0/0/0|无样本|无样本|无样本|无样本|无样本|无样本|不适用|")
    lines += ["", "ALL/HIT是L3_HIT等命中路径的汇总别名，不能与叶路径再次相加。空组写无样本而非性能0。D直连无缓存；L1/L2/MERGED零污染并不单独证明语义答案正确。", "", "|路径|类别/交付路径|交付单位|后端新生成单位|有后端decode样本的请求数|Mock decode均值ms/单位|", "|---|---|---:|---:|---:|---:|"]
    for arm,a in arms.items():
        for key,g in a['groups'].items():
            lines.append(f"|{arm}|{key}|{g['units']}|{g['backend_units']}|{g['mock_decode_requests']}|{number(g['mock_decode_mean_ms_per_unit'],6)}|")
    lines += ["", "## 错误、完整性与真实命中", "", "|核验|D|O|", "|---|---:|---:|"]
    rows = [('计划/完整成功', '65536/65536','65536/65536'),('失败','0','0'),('超时','0','0'),('取消','0','0'),('拒绝429/503','0/0','0/0'),('连接错误','0','0'),('其他HTTP错误','0','0'),('SSE不完整/缺失usage','0/0','0/0'),('缺失/重复/额外ID','0/0/0','0/0/0'),('NEW/REPEAT','32768/32768','32768/32768'),('NEW意外HIT或MERGED','不适用','0'),('L1/L2/MERGED','不适用','0/0/0'),('响应头→访问日志冲突','不适用','0'),('原生usage总量与独立逐请求差额','0','0')]
    lines += ['|'+'|'.join(row)+'|' for row in rows]
    hit=o['verification']['repeat_real_l3_hit_rate']
    lines += ["", f"O真实REPEAT L3命中率 **{hit['hits']}/{hit['denominator']}={hit['percent']:.8f}%**；全部计划请求命中率 {hit['hits']}/65536={hit['hits']/65536*100:.8f}%。REPEAT未命中 {32768-hit['hits']}；输入标签50/50不是实际命中50%。状态仅来自真实响应头并精确关联Gateway请求ID，非单个SSE事件猜测。", "",
        "错误零值来自完整65536计划ID和独立全量raw/trace/access核验，不将原生error_request_count缺失字段填0。原生error_summary为空且is_complete=true、was_cancelled=false。四条不属于成绩ID的预置访问日志独立排除。语义答案数学/事实正确性、真实生成模型及语义drain仍未验证，不能用Mock零误复用替代。", "",
        "## 实际时长与并发", "", "|路径|原生完成窗口s|客户端含启动/导出墙钟s|控制器单臂完整墙钟s|HTTP区间s|成功HTTP操作平均/峰值|≥1000累计秒/占比/最长连续秒|=1024累计秒/占比/最长连续秒|", "|---|---:|---:|---:|---:|---|---|---|"]
    for arm,a in arms.items():
        h=a['verification']['http_observed_concurrency_successful_complete'];x=h['thresholds']['1000'];y=h['thresholds']['1024']
        control_wall=(dt.datetime.fromisoformat(a['window']['finished_at_utc'])-dt.datetime.fromisoformat(a['window']['started_at_utc'])).total_seconds()
        lines.append(f"|{arm}|{a['native']['benchmark_duration']['avg']:.6f}|{a['window']['benchmark_wall_seconds']:.6f}|{control_wall:.6f}|{h['span_seconds']:.6f}|{h['average']:.6f}/{h['peak']}|{x['duration_seconds']:.6f}/{x['fraction_of_full_span']*100:.6f}%/{x['longest_continuous_seconds']:.6f}|{y['duration_seconds']:.6f}/{y['fraction_of_full_span']*100:.6f}%/{y['longest_continuous_seconds']:.6f}|")
    hit_chain=o['verification'].get('l3_hit_response_source_intent')
    if hit_chain:
        assert hit_chain['passed'] and hit_chain['hit_count']==hit['hits']
        counts=hit_chain['counts']
        assert counts['intent_verified_same']==hit['hits']
        result['l3_hit_response_source_intent'] = {'source':str(o['folder']/'independent-verification.json'),
            'passed':hit_chain['passed'],'hit_count':hit_chain['hit_count'],'counts':counts,
            'details_field':'l3_hit_response_source_intent.per_hit_records'}
        lines += ["", f"独立validator已对全部{hit_chain['hit_count']}次L3-HIT逐一核验响应正文SHA与合法同intent来源：预置{counts.get('prime',0)}次、本臂更早完整MISS {counts.get('measured_miss_prior',0)}次，全部{counts['intent_verified_same']}次来源意图一致。逐HIT标签ID、客户端UUID、Gateway RID、正文SHA、来源ID和先后关系直接保留在{link(o['folder']/'independent-verification.json')}的 `l3_hit_response_source_intent.per_hit_records`；本报告引用核验结果，不重解原始响应。来源一致不证明Mock生成答案的数学/事实正确性。", ""]
    lines += ["", "HTTP操作区间按真实start_perf_ns到最后收到响应perf_ns半开区间扫描，含连接建立；是成功完整HTTP操作存活期，不是TCP已连接socket占用率。原生effective_concurrency端点统计可出现1025/1026，不能直接当真实HTTP超过1024；独立HTTP峰值两臂均1024。峰值和配置上限均不证明持续1024成功连接。", "",
              "## 资源与观察区间CPU", "", "RSS为每次采样按role求和后的样本峰值/均值；CPU按每个PID+create_time身份最后与首次观测累计CPU之差求和。进程未采样的创建/退出尾段不补0；这里不是全生命周期CPU，也不是纯发压阶段CPU。观察范围含客户端导出/收尾，不将它与原生完成窗口混用。客户端role是采集器对未命名受控子进程的fallback，不能声称所有这些进程都是AIPerf worker。", "",
              "|路径|组件|采样RSS峰值MiB|采样RSS均值MiB|已观察CPU差值累计秒|进程身份数/CPU可测数|仅1次采样CPU未测数|", "|---|---|---:|---:|---:|---:|---:|"]
    for arm,a in arms.items():
        for role in ROLES:
            q=a['resources']['roles'][role]
            lines.append(f"|{arm}|{ROLE_NAMES[role]}|{number(q['rss_sum_sample_peak_bytes']/MIB if q['rss_sum_sample_peak_bytes'] is not None else None,3)}|{number(q['rss_sum_sample_mean_bytes']/MIB if q['rss_sum_sample_mean_bytes'] is not None else None,3)}|{number(q['observed_cpu_delta_sum_seconds'],6)}|{q['identities']}/{q['cpu_delta_measured_identities']}|{q['single_sample_cpu_unmeasured_identities']}|")
    lines += ["", "|路径|资源采样数/跨度s|最低可用内存GiB|最低磁盘空闲GiB|单臂样本证据峰值MiB/最终MiB|聚合样本峰值GiB/最终GiB|资源最终门|", "|---|---:|---:|---:|---|---|---|"]
    for arm,a in arms.items():
        q,f=a['resources'],a['final']
        lines.append(f"|{arm}|{q['samples']}/{q['observed_span_seconds']:.6f}|{q['minimum_available_memory_bytes']/GIB:.6f}|{q['minimum_volume_free_bytes']/GIB:.6f}|{q['maximum_sampled_arm_evidence_bytes']/MIB:.3f}/{f['window']['gate_bytes']/MIB:.3f}|{q['maximum_sampled_aggregate_evidence_bytes']/GIB:.6f}/{f['aggregate']['gate_bytes']/GIB:.6f}|{'通过' if f['passed'] else '失败'}|")
    for arm,a in arms.items():
        q=a['resources']; local=dt.timezone(dt.timedelta(hours=8))
        first=dt.datetime.fromisoformat(q['first_observed_utc']).astimezone(local).isoformat()
        last=dt.datetime.fromisoformat(q['last_observed_utc']).astimezone(local).isoformat()
        lines += ["", f"{arm}资源观察时间（Asia/Shanghai）：{first} 至 {last}。"]
    if previous:
        lines += ["", f"与第001轮同口径资源比较（来源{link(previous_path)}）：CPU仍是每个进程身份观测区间的累计差，RSS仍是采样role之和。采样时长、进程身份、负载轨迹、输出长度和独立后台波动均可不同，不能把这些差异单独因果归给embedding修改，也不能称CPU全生命周期消耗。", "",
                  "|路径|第001轮/本轮资源样本数|第001轮/本轮观察跨度s|", "|---|---|---|"]
        for arm, scope in result['previous_round_resource_comparison']['observation_spans'].items():
            lines.append(f"|{arm}|{scope['round001_samples']}/{scope['current_samples']}|{scope['round001_seconds']:.6f}/{scope['current_seconds']:.6f}|")
        lines += ["", "|路径|组件|第001轮/本轮观察CPU秒|CPU变化|第001轮/本轮RSS峰值MiB|峰值变化|第001轮/本轮RSS均值MiB|", "|---|---|---|---:|---|---:|---|"]
        for row in result['previous_round_resource_comparison']['rows']:
            c,p,m=(row[k] for k in ('observed_cpu_delta_sum_seconds','rss_sum_sample_peak_bytes','rss_sum_sample_mean_bytes'))
            pair=lambda x,scale=1: number(x['round001']/scale if x['round001'] is not None else None,3)+'/'+number(x['current']/scale if x['current'] is not None else None,3)
            lines.append(f"|{row['arm']}|{ROLE_NAMES[row['role']]}|{pair(c)}|{number(c['change_percent'],3)}%|{pair(p,MIB)}|{number(p['change_percent'],3)}%|{pair(m,MIB)}|")
    lines += ["", "连续瞬时峰值不能由离散采样保证。证据门使用max(logical,AllocationSize)；现有归档副本完整计入聚合，并未排除。冻结门：实时可用内存7GiB，动作前额外512MiB；启动8GiB；磁盘空闲32GiB；单臂768MiB提前/1GiB硬限；聚合24/32GiB；审核112MiB和收尾64MiB保留；900秒外层超时。每个进程的具体采样起止时刻及身份见resource-summary.json。", "",
              "## 阶段指标与未达标归因", "",
              "|路径|客户端http connecting均值/P99 ms|HTTP waiting均值/P99 ms|http blocked均值/P99 ms|后端Mock decode均值ms/单位|", "|---|---|---|---|---:|"]
    for arm,a in arms.items():
        n=a['native']; vals=[]
        for key in ('http_req_connecting','http_req_waiting','http_req_blocked'):
            v=n.get(key,{});vals.append(number(v.get('avg'),6)+'/'+number(v.get('p99'),6))
        lines.append(f"|{arm}|"+'|'.join(vals)+f"|{number(a['groups']['ALL/ALL']['mock_decode_mean_ms_per_unit'],6)}|")
    lines += ["", "HTTP waiting/blocked属于客户端HTTP trace计时，不能直接命名为Gateway排队、embedding、向量检索或reranker耗时，也不以不同总体P99相减推导因果。首正文用本报告TTFT；Mock decode仅对已关联的真实后端生成请求报告。", ""]
    cause_path=screen.parent/'cause-update.json'
    if cause_path.exists():
        cause=read(cause_path)
        fingerprints[str(cause_path)] = sha(cause_path)
        result['cause_update_source']={'path':str(cause_path),'sha256':fingerprints[str(cause_path)]}
        pair_review_path=screen.parent/'independent-pair-review.json'
        if pair_review_path.exists():
            pair_review=read(pair_review_path)
            assert pair_review['evidence_consistency_passed'] and not pair_review['performance_targets_passed']
            fingerprints[str(pair_review_path)]=sha(pair_review_path)
            result['independent_pair_review_source']={'path':str(pair_review_path),'sha256':fingerprints[str(pair_review_path)]}
            lines += [f"完整配对独立审阅：{link(pair_review_path)}。其冻结v{revision}二进制/补丁/协议/launch及来源哈希；后续源码变更不被倒算为本轮采集时漂移。", ""]
        hit_source=cause.get('hit_response_source_intent_audit')
        if hit_source and not hit_chain:
            assert hit_source['passed'] and hit_source['hit_count']==hit['hits'] and not hit_source['issues']
            learned=cause['learning_during_active_window']
            lines += [f"独立HIT来源审计：{hit_source['hit_count']}次真实L3-HIT全部正文SHA匹配合法同intent来源，{learned['prime_content_replays']}次来自四条预置，{learned['proved_prior_measured_miss_content_replays']}次来自本臂更早已经完整交付的MISS；错intent/来源未解析为{learned['wrong_or_unresolved_intent']}。这证明活跃业务期间发生了自然学习回放，不证明Mock回答数学或事实正确，也不识别每个Qdrant点/低margin竞争者。", ""]
        reason_rows=cause['cohort_path_reason_counts']
        assert sum(v['count'] for v in reason_rows if v['cohort']=='REPEAT' and v['path']=='MISS')==32768-hit['hits']
        lines += [f"以下独立逐请求归因来自{link(cause_path)}，按分类ID→客户端UUID→响应X-Request-Id→Gateway访问日志关联，未把单个SSE事件作为命中来源。", "",
                  "|标签|路径|访问日志终态原因|请求数|占该标签全部32768请求|", "|---|---|---|---:|---:|"]
        for row in reason_rows:
            lines.append(f"|{row['cohort']}|{row['path']}|{row['reason']}|{row['count']}|{row['count']/32768*100:.6f}%|")
        if cause.get('round001_vs_v7_reason_deltas'):
            lines += ["", "以下为REPEAT全部32768请求的终态与第001轮比较，各类是互斥终态。NEW和REPEAT不混合：本轮NEW的slot_conflict仍是MISS，不是误命中；不能把ALL冲突数当REPEAT拒绝数。", "",
                      "|REPEAT终态|第001轮v4|本轮v7|数量差|", "|---|---:|---:|---:|"]
            for row in cause['round001_vs_v7_reason_deltas']:
                assert row['v7']==sum(v['count'] for v in reason_rows if v['cohort']=='REPEAT' and v['reason']==row['reason'])
                lines.append(f"|{row['reason']}|{row['v4']}|{row['v7']}|{row['delta']:+d}|")
            lines += ["", "准入拒绝减少与真实命中增加同时发生，但no_key_overlap/low_margin终态也增多；这些是冻结序列两轮的实测分布差异，不自动证明某个底层原因或每次拒绝均可安全转HIT。", ""]
        lines += ["", "终态reason提供已观察的分类，不自动证明stage2_admission_rejected内部究竟是并发槽、预算耗尽还是其他准入分支；missing_slot/slot_conflict/target_mismatch也不能直接全部当作误拒绝。具体细分与置信边界保留在归因文件。", "",
                  "|O分组|阶段字段|样本数|均值ms|P50|P90|P95|P99|", "|---|---|---:|---:|---:|---:|---:|---:|"]
        for row in cause['access_timing_stats_ms']:
            if row['reason']!='ALL' or (row['cohort'],row['path']) not in [('ALL','MISS'),('REPEAT','MISS'),('NEW','MISS'),('REPEAT','L3_HIT')]:
                continue
            for field in ('semantic_query_ms','gateway_dispatch_started_elapsed_ms','first_visible_ttft_ms','stage_queue_wait_ms','stage_prefill_ms','decode_ms'):
                s=row['fields'].get(field)
                if s:
                    lines.append(f"|{row['cohort']}/{row['path']}|{field}|{s['n']}|"+'|'.join(number(s[k],6) for k in ('mean','p50','p90','p95','p99'))+'|')
        lines += ["", "阶段名沿用日志：semantic_query_ms是整段语义查询观测，不能再拆成未记录的embedding/向量/reranker时间；stage_queue_wait_ms和stage_prefill_ms属于后端阶段证据，不是Gateway排队；gateway_dispatch_started_elapsed_ms是请求起点至派发的累计时间，不单独等同队列；first_visible_ttft_ms是Gateway计时，不能替换客户端TTFT；decode_ms仅在有生成路径的样本中统计。embedding/向量查询/reranker分阶段计时与Gateway独立队列等待时间仍未测。", "",
                  "|路径|连接阶段总体|样本数|TCP connect均值ms|P50|P90|P95|P99|", "|---|---|---:|---:|---:|---:|---:|---:|"]
        for arm in ('baseline','l3'):
            for phase in ('initial1024','later64512'):
                s=cause['initial_tcp_connect_stats_ms'][arm][phase]['tcp_connect_ms']
                lines.append(f"|{arm}|{phase}|{s['n']}|"+'|'.join(number(s[k],6) for k in ('mean','p50','p90','p95','p99'))+'|')
        points=cause['points_count_snapshots'][f'v{revision}']
        native_end=o['native']['end_time']
        lag=points['after_unix_ns']/1e9-dt.datetime.fromisoformat(native_end).replace(tzinfo=dt.timezone(dt.timedelta(hours=8))).timestamp()
        lines += ["", "首1024次连接的额外建立耗时有同客户端HTTP trace证据，后续连接复用样本另列，但所有65536请求仍完整纳入成绩，不剔除初始慢请求或用后续子集取代主指标。连接观测不能单独证明具体OS/backlog实现根因。", "",
                  f"Qdrant points_count快照为{points['before']}→{points['after']}；after快照晚于原生业务完成约{lag:.3f}s，覆盖导出/排空时间，不能把全部新增点归为活跃测量期，也不能把points_count当候选数或真实命中率。", ""]
        if cause.get('low_margin_evidence'):
            margin_count=sum(v['count'] for v in reason_rows if v['cohort']=='REPEAT' and v['reason']=='low_margin')
            lines += [f"low_margin补充边界：REPEAT中{margin_count}次终态来自真实日志。独立审阅依据冻结实现与threshold/margin的关系推得存在Value字节不同的竞争者；这是代码+终态的推论，候选ID、具体分数、AnswerDigest比较、语义答案差异以及竞争频率增长的原因均未实测。不同Mock正文不等于语义答案不同，不能据此放松误命中保护。", ""]
    else:
        lines += ["独立逐请求归因文件尚未产出；本报告不重复解压访问日志。Gateway排队、embedding、向量查询、reranker分解及semantic_query分位数在本正文暂标未测，待cause-update.json闭合后补入；不把未导出的阶段补成0或已证根因。", ""]
    curve_path=HERE/'mock-curve-bound-audit.json'
    if round_number > 1 and curve_path.exists():
        curve=read(curve_path);fingerprints[str(curve_path)]=sha(curve_path)
        assert previous['mock_command']==normalized_commands[0]
        projection=curve['counterfactual_preserve_observed_backend_trajectory']
        relaxed=curve['more_optimistic_rule_only_same_queue_prefill_envelope']
        result['prior_mock_curve_audit']={'path':str(curve_path),'sha256':fingerprints[str(curve_path)],
            'same_mock_command_as_round001':True,'scope':'Counterfactual values use Round001 actual backend trajectories, not newly measured Round002 bounds.'}
        lines += [f"固定Mock曲线独立审计见{link(curve_path)}。本轮实际两臂命令除地址外一致，且与第001轮曲线相同。配置8ms是基础值；每步按后端当前在途数I计算8×min(4,1+0.08×(I−6))ms，在I≥44时为32ms，首正文聚合8个工作单位后发送，不能把配置8ms当高并发实测decode。", "",
                  f"该审计的**第001轮**同请求反事实：保持每个NEW实测后端轨迹、移除所有Gateway/网络额外耗时并令全部REPEAT免费即时交付，全量TTFT P99投影{projection['projected_linear_p99_ms']:.6f}ms；进一步只保留当时queue/prefill规则、把首8步全部降至基础8ms，投影仍为{relaxed['projected_linear_p99_ms']:.6f}ms。二者都依赖保留第001轮后端轨迹或排队的额外假设，不是本轮重新测得的下限，也不约束能改变后端到达/在途量的合法Gateway策略。27条亚毫秒负残差被原样保留，未裁0；不能据此宣称任意新候选数学不可能或把性能失败标blocked。", ""]
    if revision == 7:
        hypothesis_verdict = "本轮假设判定：仅在完整覆盖的等价配置属性问题上复用真实embedding计算，保持原始记录身份、rerank输入、真实向量检索和每请求独立判定。本轮实际命中较第001轮增加，但‘解除主要MISS并同时达标’的性能假设未成立；资源表中的观察CPU/RSS变化仅提供相关证据，不能把命中或总体性能差异单独归给此修改。v5/v6和v7初始反例均保留，v7独立离线47/47通过只覆盖离线正确性筛选，不能替代真实BGE质量与本轮全量证据。"
    else:
        hypothesis_verdict = "本轮假设判定：该缓存层名称抽取修复作为‘解除主要MISS并达标’的性能假设不成立；它只覆盖一类候选过滤，当前完整实测仍保留大量准入/过滤拒绝与尾延迟退化。不能把整体差异单独归因到此解析修改，也不能由一个语义case的修复推断全部自然改写正确。"
    lines += [f"观测事实：O的REPEAT仅{hit['hits']}次L3命中，{32768-hit['hits']}次仍MISS；O NEW窗口P99与总体TTFT尾部仍未达门槛。仅这些完整配对数据已经否定‘本候选满足全部目标’，不证明所有后续候选不可达标。", "",
        hypothesis_verdict+"该版本不保留为最终达标候选；补丁和全部窗口保留作诊断，不挑选HIT子集或历史最好结果宣布成功。", "",
        "下一轮：以独立诊断区分可修复槽位/目标/分数过滤与真正并发准入拒绝，选择一个可证伪主假设；最小改动先独立正确性/NEW误命中验证，阈值不随成绩放松；重建并冻结新的二进制及补丁哈希，重新准入完整AIPerf配对。本候选当前仅完成一次短筛，正式3次600秒独立配对、长稳、真实模型与广泛语义答案正确性均未完成；本报告不创建新负载预留或执行压测。", "",
        "## 原生完整指标与物证附录", "",
        f"冻结协议：{link(protocol_path)}；基础报告：{link(screen/'REPORT.md')}；基础汇总：{link(producer_path)}；完整资源与分组重算：{link(screen/'resource-summary.json')}。", ""]
    for arm,a in arms.items():
        f=a['folder']; lines += [f"- {arm}：{link(f/'artifacts/profile_export_aiperf.json','原生完整JSON')}、{link(f/'artifacts/profile_export_aiperf.csv','原生完整CSV')}、{link(f/'artifacts/profile_export_raw.jsonl.gz','全量raw SSE')}、{link(f/'artifacts/profile_export.jsonl.gz','原生HTTP trace/records')}、{link(f/'independent-verification.json','独立全量核验')}、{link(f/'classified-requests.csv','逐请求分类')}、{link(f/'resources.jsonl','原始资源样本')}、{link(f/'final-resource-check.json','最终资源门')}。"]
    lines += ["", "所有原生诊断性能指标保持在上述导出，未被正文筛除；本报告未新增压测、未改原生或producer导出。所有失败窗口及未测事项保留；本轮结果未达标，不标记完成。", ""]
    assert all(sha(Path(path))==digest for path,digest in fingerprints.items())
    (screen/'resource-summary.json').write_text(json.dumps(result,ensure_ascii=True,indent=1)+'\n',encoding='utf-8')
    (screen/'DETAILS.md').write_text('\n'.join(lines),encoding='utf-8')
    return result


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--screen',type=Path,default=HERE/'round-001/screen')
    args=parser.parse_args()
    result=generate(args.screen)
    print(json.dumps({'screen':str(args.screen),'all_targets_passed':result['all_targets_passed'],
                      'formal_pairs':0,'input_sources_stable':result['sources_unchanged_during_generation'],
                      'resource_issues':{a:r['issues'] for a,r in result['resources'].items()}},ensure_ascii=True))
