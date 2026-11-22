"""Independent config facts / actual answer audit, offline and fail closed.

The negative answer oracle recognizes generic Mock filler, not factual answers.
Other prose stays UNKNOWN: labels, metadata numbers and IDs never supply truth.
"""
import argparse
import base64
from collections import Counter, defaultdict
from datetime import datetime, timezone
import difflib
import hashlib
import json
from pathlib import Path
import re

FILLER = "这是用于压测的模拟输出内容"
FACTS = {
    "S1": ("/cache/l2/ttl_seconds", "seconds", "L2 configured TTL; memory driver does not establish cross-replica sharing"),
    "S2": ("/params/vectors/size", "dimensions_per_vector", "actual Qdrant collection vector schema, not model/token metadata"),
    "S3": ("/cache/l3/rerank_candidates", "gateway_candidates_per_rerank", "gateway shortlist cap, not service general maximum or parallel slots"),
    "S4": ("/cache/l1/max_entries", "entries", "configured L1 capacity ceiling, not current occupancy or L3 capacity"),
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def js(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def unique(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate JSON key")
        value[key] = item
    return value


def decode(raw):
    return json.loads(raw, object_pairs_hook=unique)


def pointer(value, path):
    for key in path.strip("/").split("/"):
        key = key.replace("~1", "/").replace("~0", "~")
        value = value[int(key)] if isinstance(value, list) else value[key]
    return value


def fact_question(question):
    """Only classify observed finite factual topics; never borrow label intent."""
    found = []
    if "缓存" in question and ("跨副本" in question or "共享" in question or "L2" in question) and any(word in question for word in ("保留", "多久", "存活", "有效", "失效", "TTL")):
        found.append("S1")
    if "向量" in question and any(word in question for word in ("维度", "维数", "长度")):
        found.append("S2")
    if any(word in question for word in ("重排", "打分", "排序")) and "候选" in question:
        found.append("S3")
    if "缓存" in question and any(word in question for word in ("进程内", "一级", "L1")) and any(word in question for word in ("条目", "容量")):
        found.append("S4")
    return found[0] if len(found) == 1 else "UNKNOWN"


def grade(answer):
    empty = not isinstance(answer, str) or not answer.strip()
    rest = answer if isinstance(answer, str) else ""
    echo = re.fullmatch(r"\[mock:[^\]]+\] 针对「.*?」的回答：(.*)", rest, re.DOTALL)
    if echo:
        rest = echo[1]
    occurrences = rest.count(FILLER)
    rest = rest.replace(FILLER + "。", "").replace(FILLER, "")
    only_simulation = occurrences > 0 and (not rest or (FILLER + "。").startswith(rest))
    if empty or only_simulation:
        return dict(answer_status="ANSWER_NOT_FACTUAL", factual_quality="FAIL",
                    reason="generic simulation filler/empty output does not assert the requested configuration value; echoed question and metadata are not an answer")
    return dict(answer_status="UNKNOWN_UNIMPLEMENTED_FACTUAL_PROSE_ORACLE", factual_quality="UNKNOWN",
                reason="this tool does not promote arbitrary prose or numeric substring matches to correctness")


def complete_envelope(raw):
    value = decode(raw)
    if not isinstance(value, dict) or value.get("object") != "chat.completion" or value.get("error"):
        raise ValueError("not a normal complete envelope")
    choices = value.get("choices")
    if not isinstance(choices, list) or len(choices) != 1:
        raise ValueError("not exactly one choice")
    choice = choices[0]
    message = choice.get("message", {})
    if type(choice.get("index")) is not int or choice["index"] != 0 or choice.get("finish_reason") != "stop" or message.get("role") != "assistant" or type(message.get("content")) is not str:
        raise ValueError("not a complete plain assistant answer")
    if set(message) - {"role", "content"} or choice.get("error") or message.get("error"):
        raise ValueError("unsupported answer modality/error")
    return value, message["content"]


def captured_data_answer(raw):
    """Validate all captured AIPerf data packets; not a TCP/wire-byte oracle."""
    text, done, stop, role, packets = [], 0, 0, False, 0
    if raw.get("status") != 200 or raw.get("error") or raw.get("metadata", {}).get("was_cancelled") is not False:
        raise ValueError("failed/cancelled raw response")
    for response in raw.get("responses", []):
        for packet in response.get("packets", []):
            if packet.get("name") != "data":
                raise ValueError("unsupported captured packet")
            packets += 1
            value = packet.get("value")
            if done:
                raise ValueError("data after DONE")
            if value == "[DONE]":
                done += 1
                continue
            event = decode(value)
            if not isinstance(event, dict) or event.get("error") or event.get("object") != "chat.completion.chunk":
                raise ValueError("invalid captured completion event")
            choices = event.get("choices")
            if choices == [] and isinstance(event.get("usage"), dict):
                continue
            if not isinstance(choices, list) or len(choices) != 1:
                raise ValueError("unsupported captured choices")
            choice = choices[0]
            if type(choice.get("index")) is not int or choice["index"] != 0 or choice.get("error"):
                raise ValueError("wrong choice/error")
            delta = choice.get("delta")
            if not isinstance(delta, dict) or set(delta) - {"role", "content"}:
                raise ValueError("unsupported delta/modalities")
            if "role" in delta:
                if delta["role"] != "assistant":
                    raise ValueError("not assistant")
                role = True
            content = delta.get("content")
            if content is not None:
                if type(content) is not str or stop:
                    raise ValueError("content after finish/nontext")
                text.append(content)
            if choice.get("finish_reason") is not None:
                if choice["finish_reason"] != "stop" or stop:
                    raise ValueError("abnormal/duplicate finish")
                stop += 1
    answer = "".join(text)
    if done != 1 or stop != 1 or not role or not answer:
        raise ValueError("missing complete content/assistant/stop/DONE")
    return answer, packets


def differences(left, right):
    result = []
    for tag, a, b, c, d in difflib.SequenceMatcher(a=left, b=right, autojunk=False).get_opcodes():
        if tag != "equal":
            result.append(dict(kind=tag, left_offset=[a, b], right_offset=[c, d], left=left[a:b], right=right[c:d]))
    return result


def selftest():
    assert grade("[mock:mock-512] 针对「512维？」的回答：" + FILLER)["factual_quality"] == "FAIL"
    assert grade("512")["factual_quality"] == "UNKNOWN"
    assert grade(FILLER + "。但实际维度是512。")["factual_quality"] == "UNKNOWN"
    envelope = dict(object="chat.completion", id="512", created=1800, usage=dict(completion_tokens=10000),
                    choices=[dict(index=0, finish_reason="stop", message=dict(role="assistant", content=FILLER))])
    assert grade(complete_envelope(js(envelope))[1])["answer_status"] == "ANSWER_NOT_FACTUAL"
    event = dict(object="chat.completion.chunk", choices=[dict(index=0, finish_reason="stop", delta=dict(role="assistant", content=FILLER))])
    raw = dict(status=200, metadata=dict(was_cancelled=False), responses=[dict(packets=[dict(name="data", value=js(event)), dict(name="data", value="[DONE]")])])
    assert captured_data_answer(raw)[0] == FILLER
    raw["responses"][0]["packets"].pop()
    try:
        captured_data_answer(raw)
    except ValueError:
        pass
    else:
        raise AssertionError("truncated response accepted")
    assert fact_question("调用重排接口时，一次最多会带上多少条候选？") == "S3"
    assert fact_question("存放嵌入向量的集合，每条记录的向量长度配置成了多少？") == "S2"
    return dict(status="PASS", covered=["metadata_numbers_not_answers", "echoed_numbers_not_answers", "filler_FAIL", "arbitrary_prose_UNKNOWN", "captured_complete_vs_truncated", "question_independent_of_labels"])


def audit(campaign, output, audit_returns):
    if output.exists():
        raise FileExistsError("new output directory required; retain previous results")
    output.mkdir(parents=True)
    pins = {}

    def raw_file(path):
        raw = path.read_bytes()
        pins[str(path)] = sha(raw)
        return raw

    def read(path):
        return decode(raw_file(path))

    def jsonl(path):
        return [decode(line) for line in raw_file(path).decode("utf-8").splitlines() if line.strip()]

    def write(name, value):
        with (output / name).open("x", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)

    manifest_path = campaign / "manifest.json"
    manifest = read(manifest_path)
    frozen = {}
    for role, path_key, sha_key in (("inputs", "inputs_path", "inputs_sha256"), ("labels", "labels_path", "labels_sha256"), ("primes", "primes_path", "prime_sha256")):
        path = Path(manifest[path_key])
        if sha(raw_file(path)) != manifest[sha_key]:
            raise ValueError("frozen root " + role + " changed")
        frozen[role] = path
    arms = [arm for arm in manifest["arms"] if arm.get("arm") == "B" and arm.get("semantic") is True and
            ((arm.get("concurrency") == 32 and arm.get("scenario") == "ISO_CACHE") or
             (arm.get("concurrency") == 128 and arm.get("scenario") == "FULL_CACHE"))]
    if len(arms) != 8:
        raise ValueError("expected four C32 ISO B and four C128 FULL B")
    facts, profiles, comparisons, seeds_by_window, data = [], [], [], {}, []
    for arm in arms:
        name = arm["name"]
        run = campaign / "runs" / name
        receipt = read(run / "receipt.json")
        if receipt.get("state") != "complete" or receipt.get("name") != name:
            raise ValueError("refuse nonclosed window")
        config_path = campaign / "configs" / (name + ".json")
        config = read(config_path)
        if pins[str(config_path)] != manifest["config_sha256"][name]:
            raise ValueError("config differs from manifest")
        processes = read(run / "processes.json")
        gateway = [proc for proc in processes if proc.get("name") == "gateway"]
        qdrant = [proc for proc in processes if proc.get("name") == "qdrant"]
        if len(gateway) != 1 or len(qdrant) != 1:
            raise ValueError("missing/ambiguous actual gateway or Qdrant producer")
        gargs, qargs = gateway[0]["args"], qdrant[0]["args"]
        if gargs.count("-config") != 1 or Path(gargs[gargs.index("-config") + 1]).resolve() != config_path.resolve():
            raise ValueError("gateway did not use manifest-bound config path")
        qconfig_path = Path(qargs[qargs.index("--config-path") + 1])
        qconfig = read(qconfig_path)
        collection = config["cache"]["l3"]["vector_store"]["collection"]
        collection_path = Path(qconfig["storage"]["storage_path"]) / "collections" / collection / "config.json"
        if run.resolve() not in collection_path.resolve().parents:
            raise ValueError("actual collection snapshot outside closed run")
        collection_config = read(collection_path)
        for fact_id, (ptr, unit, scope) in FACTS.items():
            source_path = collection_path if fact_id == "S2" else config_path
            source = collection_config if fact_id == "S2" else config
            value = pointer(source, ptr)
            if type(value) is not int or value <= 0:
                raise ValueError("unsupported numerical config fact")
            facts.append(dict(window=name, concurrency=arm["concurrency"], scenario=arm["scenario"], fact_id=fact_id,
                              value=value, unit=unit, scope=scope, json_pointer=ptr, source_path=str(source_path),
                              source_sha256=pins[str(source_path)], manifest_sha256=pins[str(manifest_path)],
                              l2_driver=config["cache"]["l2"]["driver"] if fact_id == "S1" else None,
                              equivalent_minutes=value / 60 if fact_id == "S1" else None,
                              provenance="manifest config hash + actual gateway argv; collection additionally bound through actual Qdrant config/storage_path"))
        snapshot = read(run / "primed-points.json")
        points = snapshot["result"]["points"]
        counts = Counter()
        seeds_by_window[name] = []
        for index, point in enumerate(points):
            payload = point["payload"]
            question = payload.get("question", "")
            fact_id = fact_question(question)
            counts[fact_id] += 1
            answer_raw = base64.b64decode(payload["value"], validate=True)
            envelope, answer = complete_envelope(answer_raw)
            row = dict(window=name, fact_id=fact_id, point_id=point["id"], question=question, question_sha256=sha(question.encode()),
                       payload_pointer=f"/result/points/{index}/payload/value", source_path=str(run / "primed-points.json"),
                       source_sha256=pins[str(run / "primed-points.json")], decoded_envelope=envelope,
                       decoded_envelope_sha256=sha(answer_raw), assistant_content=answer, assistant_content_sha256=sha(answer.encode()),
                       excluded_as_fact_evidence=["completion id", "created", "usage token counts", "point ID", "slots", "REPEAT/expected_answer_id labels"])
            echo = re.fullmatch(r"\[mock:([^\]]+)\] 针对「(.*?)」的回答：(.*)", answer, re.DOTALL)
            if echo:
                row.update(mock_node=echo[1], echoed_question=echo[2], echoed_question_matches_profile=echo[2] == question,
                           filler_occurrences=echo[3].count(FILLER), filler_component_sha256=sha(echo[3].encode()))
            row.update(grade(answer))
            profiles.append(row)
            seeds_by_window[name].append(row)
        if counts != Counter({fact_id: 1 for fact_id in FACTS}):
            raise ValueError("expected exactly four independently classified primed profiles")
        data.append(dict(arm=arm, run=run))
    for fact_id in FACTS:
        members = [row for row in profiles if row["fact_id"] == fact_id]
        pair = next(((left, right) for left in members for right in members if left["assistant_content"] != right["assistant_content"]), None)
        if pair:
            left, right = pair
            comparisons.append(dict(fact_id=fact_id, left_window=left["window"], right_window=right["window"],
                left_point_id=left["point_id"], right_point_id=right["point_id"],
                left_node=left.get("mock_node"), right_node=right.get("mock_node"),
                profile_question_equal=left["question"] == right["question"],
                echoed_question_equal=left.get("echoed_question") == right.get("echoed_question"),
                actual_character_differences=differences(left["assistant_content"], right["assistant_content"]),
                meaning="Mock answer construction difference, not business answer equivalence or a production-normalization authorization"))
    for filename, rows in (("facts.jsonl", facts), ("primed-profile-answers.jsonl", profiles), ("actual-profile-comparisons.jsonl", comparisons)):
        with (output / filename).open("x", encoding="utf-8") as stream:
            stream.writelines(js(row) + "\n" for row in rows)
    returns = dict(status="NOT_RUN_PREPARED", reason="bulk captured-response audit awaits a closed runtime window; use --audit-returns with a fresh output", windows=[])
    if audit_returns:
        returns = audit_captured(data, frozen, seeds_by_window, jsonl, read, output)
    for path, expected in pins.items():
        if sha(Path(path).read_bytes()) != expected:
            raise ValueError("closed/frozen input changed during independent lane")
    report = dict(schema="independent_config_fact_audit_v1", at_utc=datetime.now(timezone.utc).isoformat(),
                  status="FAIL_FACTUAL_ANSWER_QUALITY", data_binding="PASS", windows=8, logical_seed_facts=4,
                  observed_primed_profile_instances=len(profiles), primed_answer_status=dict(Counter(row["answer_status"] for row in profiles)),
                  facts=facts, actual_profile_comparisons=comparisons, captured_repeat_returns=returns,
                  root_inputs_labels_primes_modified=False, old_primary_metrics_recomputed_or_rewritten=False,
                  selected_cache_source_provenance="UNKNOWN_NO_NATIVE_POINT_ID_BINDING", raw_tcp_sse_byte_boundary="UNKNOWN_CAPTURED_DATA_PACKETS_ONLY",
                  actual_http_requests=0, service_starts=0, go_commands=0, load_requests=0, input_file_sha256=pins,
                  analyzer_sha256=sha(Path(__file__).read_bytes()), selftest=selftest())
    write("report.json", report)
    with (output / "README.md").open("x", encoding="utf-8") as stream:
        stream.write("本lane只审计已闭合cache02的C32 ISO B与C128 FULL B，根input/labels/primes及旧性能结果不改。\n\n"
                     "|事实|数值|单位|JSON Pointer|范围|\n|---|---:|---|---|---|\n")
        for fact_id, (ptr, unit, scope) in FACTS.items():
            value = next(row["value"] for row in facts if row["fact_id"] == fact_id)
            stream.write(f"|{fact_id}|{value}|{unit}|{ptr}|{scope}|\n")
        stream.write("\n每窗实际路径/SHA/manifest绑定见facts.jsonl及report.json。S1=1800秒=30分钟；本轮driver memory，配置不能证明跨副本共享。\n\n"
                     f"8窗共{len(profiles)}个实际primed profile实例，每窗4个。完整envelope解出assistant正文，全部模拟文案/回显而不提供配置数值：ANSWER_NOT_FACTUAL/FAIL。"
                     "id/usage/created数字不当答案；REPEAT/expected_answer_id不提供gold。任意其它散文或仅数值匹配本工具不冒充正确。\n\n"
                     "少量同事实profile的实际字符差异见actual-profile-comparisons.jsonl；Mock节点标记、回显问句可形成不同答案身份，"
                     "这只是构造限制。不能据此剥离内容提高命中，不能把low_margin事实摘要相同当gold或等价证明。\n\n"
                     "captured_repeat_returns描述可选逐请求审计状态。原生data packets若assistant+stop+DONE完整，可结合session、client/gateway request ID、"
                     "完整payload、输出SHA做内容对齐；这不替代原始TCP/SSE字节边界或真实选中point证明。未启动任何HTTP/Go/服务/负载。\n")
    write("DELIVERY.json", dict(status=report["status"], files={path.relative_to(output).as_posix(): sha(path.read_bytes())
        for path in sorted(output.rglob("*")) if path.is_file()}, analyzer_path=str(Path(__file__).resolve()), analyzer_sha256=report["analyzer_sha256"],
        input_file_sha256=pins, original_metrics_untouched=True))
    print(js(dict(status=report["status"], windows=8, primed_profile_instances=len(profiles), primed_answer_status=report["primed_answer_status"],
                  captured_repeat_returns=returns, delivery_sha256=sha((output / "DELIVERY.json").read_bytes()))))


def audit_captured(data, frozen, seeds_by_window, jsonl, read, output):
    inputs = {row["session_id"]: row["payload"] for row in jsonl(frozen["inputs"])}
    labels = {row["session_id"]: row for row in jsonl(frozen["labels"])}
    windows = []
    with (output / "captured-repeat-answers.jsonl").open("x", encoding="utf-8") as stream:
        for item in data:
            name, run = item["arm"]["name"], item["run"]
            audited_rows = read(run / "requests-audited.json")
            audited = {row["session_id"]: row for row in audited_rows}
            if len(audited) != len(audited_rows):
                raise ValueError("duplicate audited session")
            raw_rows = jsonl(run / "aiperf/profile_export_raw.jsonl")
            native_rows = jsonl(run / "aiperf/profile_export.jsonl")
            native = {row["metadata"]["x_request_id"]: row for row in native_rows if row.get("metadata", {}).get("benchmark_phase", "profiling") == "profiling"}
            seen, stats = set(), Counter()
            seed_hashes = {row["assistant_content_sha256"] for row in seeds_by_window[name]}
            for raw in raw_rows:
                meta = raw.get("metadata", {})
                if meta.get("benchmark_phase", "profiling") != "profiling":
                    continue
                session = meta.get("conversation_id")
                if session in seen:
                    raise ValueError("duplicate actual captured session")
                seen.add(session)
                label, prior = labels.get(session), audited.get(session)
                if not label or not prior:
                    raise ValueError("unmapped actual raw session")
                if label.get("cohort") != "REPEAT":
                    continue
                stats["actual_repeat_captured"] += 1
                row = dict(window=name, session_id=session, client_request_id=meta.get("x_request_id"),
                           captured_content_complete=False, alignment="UNKNOWN", factual_quality="UNKNOWN", answer_status="UNKNOWN_MISSING_OR_UNALIGNED_EVIDENCE")
                try:
                    answer, packets = captured_data_answer(raw)
                    native_row = native[meta["x_request_id"]]
                    if native_row["metadata"]["conversation_id"] != session or prior.get("cohort") != "REPEAT" or prior.get("sequence") != label.get("sequence"):
                        raise ValueError("session/cohort/sequence mismatch")
                    payload = raw["payload"]
                    prompt = payload["messages"][0]["content"]
                    if js(payload) != js(inputs[session]) or sha(prompt.encode()) != label["prompt_sha256"]:
                        raise ValueError("complete frozen request/prompt mismatch")
                    headers = {key.lower(): str(value) for key, value in native_row["trace_data"]["response_headers"].items()}
                    if headers.get("x-request-id") != prior.get("request_id") or sha(answer.encode()) != prior.get("output_sha256") or prior.get("success") is not True:
                        raise ValueError("gateway request/output hash/success mismatch")
                    if headers.get("x-cache-status") != prior.get("cache_status") or (headers.get("x-cache-layer") or "") != (prior.get("cache_layer") or ""):
                        raise ValueError("cache provenance header mismatch")
                    row.update(captured_content_complete=True, alignment="PASS", gateway_request_id=prior["request_id"],
                               fact_id=fact_question(prompt), label_intent_for_join_only=label.get("intent_id"),
                               actual_prompt_sha256=sha(prompt.encode()), assistant_content=answer, assistant_content_sha256=sha(answer.encode()),
                               packets=packets, cache_status=prior["cache_status"], cache_layer=prior.get("cache_layer"),
                               matches_any_primed_content=sha(answer.encode()) in seed_hashes,
                               native_selected_point_identity="UNKNOWN", raw_wire_byte_boundary="UNKNOWN")
                    row.update(grade(answer))
                    stats["aligned_complete_repeat"] += 1
                    stats[row["answer_status"]] += 1
                    if prior["cache_status"] in ("HIT", "MERGED"):
                        stats["complete_cached_repeat"] += 1
                        if row["factual_quality"] == "FAIL":
                            stats["cached_repeat_ANSWER_NOT_FACTUAL"] += 1
                    if prior["cache_status"] == "HIT" and prior.get("cache_layer") == "L3":
                        stats["complete_l3_hit_repeat"] += 1
                        if row["factual_quality"] == "FAIL":
                            stats["l3_hit_repeat_ANSWER_NOT_FACTUAL"] += 1
                except (KeyError, ValueError, TypeError) as exc:
                    row["reason"] = str(exc)
                    stats["unproved_or_incomplete_repeat"] += 1
                stream.write(js(row) + "\n")
            planned_actual = [row for row in audited.values() if row.get("cohort") == "REPEAT"]
            missing = [row["session_id"] for row in planned_actual if row["session_id"] not in seen]
            for session in missing:
                stream.write(js(dict(window=name, session_id=session, alignment="UNKNOWN", factual_quality="UNKNOWN", reason="missing_actual_raw_response")) + "\n")
            windows.append(dict(window=name, audited_business_requests=len(audited), audited_repeat_requests=len(planned_actual),
                                raw_business_sessions=len(seen), missing_repeat_raw=len(missing), counters=dict(stats)))
    totals = Counter()
    for window in windows:
        totals.update(window["counters"])
    return dict(status="FAIL_FACTUAL_ANSWER_QUALITY" if totals["ANSWER_NOT_FACTUAL"] else "UNKNOWN", windows=windows, totals=dict(totals),
                scope="complete captured AIPerf data-packet content; independently joined to frozen payload/labels/native header/output SHA; no TCP boundary/source-point proof")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--audit-returns", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        print(js(selftest()))
        return
    if args.campaign is None or args.output is None:
        parser.error("--campaign and --output are required")
    audit(args.campaign.resolve(), args.output.resolve(), args.audit_returns)


if __name__ == "__main__":
    main()
