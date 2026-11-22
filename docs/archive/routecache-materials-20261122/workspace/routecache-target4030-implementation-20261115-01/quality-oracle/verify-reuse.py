"""Offline development oracle. No services, networking or gateway imports.

Answer correctness, submitted source compatibility, protocol completeness and
native source provenance are separate facts. This CLI has no native trace
adapter: an observed correct answer never becomes proved-safe cache reuse.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "vendor"))
from body_interpreter import interpret, new_contract, NEG_FORMAT, negative_answer
from independent_oracle import render, semantic_key

SCOPE = ("tenant_scope", "model_scope", "revision_scope", "knowledge_scope",
         "constraint_scope", "extra_scope", "prompt_scope")
MAX_BYTES = 2 * 1024 * 1024


class Unsupported(ValueError):
    pass


class NumberToken(str):
    """Preserve numeric spelling: 1, 1.0 and 1e0 are distinct identities."""


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Unsupported("duplicate_json_member")
        result[key] = value
    return result


def reject_constant(_):
    raise Unsupported("nonfinite_json_number")


def decode(raw, preserve_numbers=False):
    if not isinstance(raw, str) or len(raw.encode("utf-8")) > MAX_BYTES:
        raise Unsupported("invalid_or_oversized_json")
    kwargs = dict(object_pairs_hook=unique_object, parse_constant=reject_constant)
    if preserve_numbers:
        kwargs.update(parse_int=NumberToken, parse_float=NumberToken)
    try:
        return json.loads(raw, **kwargs)
    except (ValueError, TypeError, RecursionError) as exc:
        raise Unsupported("invalid_or_ambiguous_json") from exc


def js(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(value):
    raw = value if isinstance(value, bytes) else value.encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def frozen(value):
    if isinstance(value, NumberToken):
        return "number", str(value)
    if isinstance(value, dict):
        return "object", tuple((key, frozen(value[key])) for key in sorted(value))
    if isinstance(value, list):
        return "array", tuple(map(frozen, value))
    return type(value).__name__, value


def normal_completion(raw):
    value = decode(raw, preserve_numbers=True)
    if not isinstance(value, dict) or value.get("object") != "chat.completion":
        raise Unsupported("unsupported_completion_envelope")
    if set(value) - {"id", "object", "created", "model", "choices", "usage"}:
        raise Unsupported("unsupported_completion_fields")
    choices = value.get("choices")
    if not isinstance(choices, list) or len(choices) != 1:
        raise Unsupported("multiple_or_missing_choices")
    choice = choices[0]
    if not isinstance(choice, dict) or set(choice) != {"index", "finish_reason", "message"}:
        raise Unsupported("unsupported_choice")
    if choice["index"] != NumberToken("0") or not isinstance(choice["index"], NumberToken) or choice["finish_reason"] != "stop":
        raise Unsupported("incomplete_or_wrong_choice")
    message = choice["message"]
    if not isinstance(message, dict) or set(message) != {"role", "content"}:
        raise Unsupported("unsupported_message")
    if message["role"] != "assistant" or type(message["content"]) is not str or not message["content"]:
        raise Unsupported("unsupported_assistant_content")
    return value, message["content"]


def answer_identity(left, right):
    try:
        lvalue, _ = normal_completion(left)
        rvalue, _ = normal_completion(right)
        return "EQUIVALENT" if frozen(lvalue) == frozen(rvalue) else "DIFFERENT"
    except Unsupported:
        return "UNKNOWN"


def oracle_for_request(request):
    if not isinstance(request, dict) or set(request) != {"model", "messages", "temperature", "max_tokens", "stream"}:
        raise Unsupported("unsupported_full_request")
    if not isinstance(request["model"], str) or type(request["temperature"]) not in (int, float) or request["temperature"] != 0:
        raise Unsupported("unsupported_generation_parameters")
    if type(request["max_tokens"]) is not int or request["max_tokens"] <= 0 or type(request["stream"]) is not bool:
        raise Unsupported("unsupported_generation_parameters")
    messages = request["messages"]
    if not isinstance(messages, list) or len(messages) != 1 or not isinstance(messages[0], dict) or set(messages[0]) != {"role", "content"}:
        raise Unsupported("context_not_proved_empty")
    if messages[0]["role"] != "user" or not isinstance(messages[0]["content"], str):
        raise Unsupported("unsupported_request_role")
    prompt = messages[0]["content"]
    if len(prompt.encode("utf-8")) > 16384:
        raise Unsupported("unsupported_prompt_size")
    candidates = []
    for negative in (False, True):
        try:
            parsed = interpret(prompt, negative)
        except (ValueError, KeyError, TypeError):
            continue
        family, facts = parsed["family"], parsed["inputs"]
        contract = NEG_FORMAT[family] if negative else new_contract(family, facts)
        if parsed["body"] + parsed["contract"] != prompt or parsed["contract"] != contract:
            continue
        if negative:
            key = ("changed_rule", family, parsed["variant"], js(facts))
            answer = negative_answer(family, facts)
        else:
            key = semantic_key(family, facts)
            answer = render(family, facts)
        candidates.append(dict(family=family, task_key=repr(key), contract=contract, answer=answer))
    if len(candidates) != 1:
        raise Unsupported("unknown_full_body_or_output_contract")
    return candidates[0]


def scope_complete(scope):
    return isinstance(scope, dict) and set(scope) == set(SCOPE) and all(isinstance(scope[key], str) and scope[key] for key in SCOPE)


def same_request(request, case):
    return isinstance(request, dict) and js(request) == js(case["request"])


def submitted_source_relation(case, source):
    if source is None:
        return "UNKNOWN"
    if not scope_complete(case.get("scope")) or not scope_complete(source.get("scope")):
        return "UNKNOWN"
    if case["scope"] != source["scope"]:
        return "DIFFERENT"
    try:
        query, origin = oracle_for_request(case["request"]), oracle_for_request(source["request"])
    except Unsupported:
        return "UNKNOWN"
    # Every generation field outside the user question stays exact.
    qparams = {key: value for key, value in case["request"].items() if key != "messages"}
    sparams = {key: value for key, value in source["request"].items() if key != "messages"}
    if js(qparams) != js(sparams):
        return "DIFFERENT"
    return "EQUIVALENT" if (query["task_key"], query["contract"]) == (origin["task_key"], origin["contract"]) else "DIFFERENT"


def evaluate(case, observed, cases):
    result = dict(case_id=case["case_id"], protocol="UNKNOWN", completion_structure="UNKNOWN", answer_correct="UNKNOWN",
                  request_binding="UNKNOWN", scope_binding="UNKNOWN", observed_reuse="UNKNOWN",
                  correct_l3_answer=False, submitted_source_relation="UNKNOWN",
                  source_provenance="UNKNOWN_NO_NATIVE_ADAPTER", safe_reuse="UNKNOWN", reasons=[])
    try:
        truth = oracle_for_request(case["request"])
        result.update(oracle="PROVED_CLOSED_DEVELOPMENT_TASK", family=truth["family"], gold_sha256=digest(truth["answer"]))
    except Unsupported as exc:
        truth = None
        result["oracle"] = "UNKNOWN"
        result["reasons"].append(str(exc))
    if observed is None:
        result["reasons"].append("missing_observation")
        return result
    if isinstance(observed.get("request_json"), str):
        try:
            request = decode(observed["request_json"])
            result["request_binding"] = "PASS" if same_request(request, case) else "FAIL"
        except Unsupported:
            result["request_binding"] = "FAIL"
    if scope_complete(observed.get("scope")) and scope_complete(case.get("scope")):
        result["scope_binding"] = "PASS" if observed["scope"] == case["scope"] else "FAIL"
    status = observed.get("cache_status")
    if status in ("HIT", "MERGED"):
        result["observed_reuse"] = "YES"
    elif status in ("MISS", "BYPASS", "DISABLED", "ERROR"):
        result["observed_reuse"] = "NO"
        result["safe_reuse"] = "NOT_APPLICABLE"
    source_id = observed.get("submitted_source_case_id")
    source = cases.get(source_id) if isinstance(source_id, str) else None
    result["submitted_source_relation"] = submitted_source_relation(case, source)
    if observed.get("canceled") is True or observed.get("error") or observed.get("status_code") != 200:
        result["protocol"] = "FAIL"
        result["reasons"].append("failed_or_canceled_response")
    elif observed.get("canceled") is not False or "error" not in observed:
        result["reasons"].append("terminal_evidence_missing")
    elif isinstance(observed.get("completion_json"), str):
        try:
            _, answer = normal_completion(observed["completion_json"])
            result["completion_structure"] = "PASS"
            if case["request"].get("stream") is False:
                result["protocol"] = "PASS"
            else:
                result["reasons"].append("native_sse_wire_adapter_not_implemented")
            if truth is not None and result["request_binding"] == "PASS" and result["scope_binding"] == "PASS":
                result["answer_correct"] = "PASS" if answer == truth["answer"] else "FAIL"
        except Unsupported as exc:
            result["protocol"] = "FAIL"
            result["completion_structure"] = "FAIL"
            result["reasons"].append(str(exc))
    else:
        result["reasons"].append("complete_json_or_trusted_wire_adapter_missing")
    if result["observed_reuse"] == "YES":
        if case.get("reuse_policy") == "FORBIDDEN" or result["answer_correct"] == "FAIL" or result["request_binding"] == "FAIL" or result["scope_binding"] == "FAIL" or result["protocol"] == "FAIL":
            result["safe_reuse"] = "FAIL"
        result["correct_l3_answer"] = (status == "HIT" and observed.get("cache_layer") == "L3" and
                                       result["protocol"] == "PASS" and result["answer_correct"] == "PASS")
    return result


def read_jsonl(path):
    return [decode(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def verify(cases_path, observations_path, output):
    if output.exists():
        raise FileExistsError("output already exists; preserve prior attempt")
    case_rows, observed_rows = read_jsonl(cases_path), read_jsonl(observations_path)
    cases, observed, duplicate_cases, duplicate_observed = {}, {}, [], []
    for row in case_rows:
        case_id = row["case_id"]
        if case_id in cases:
            duplicate_cases.append(case_id)
        cases[case_id] = row
    for row in observed_rows:
        case_id = row["case_id"]
        if case_id in observed:
            duplicate_observed.append(case_id)
        observed[case_id] = row
    result = [evaluate(row, observed.get(row["case_id"]), cases) for row in case_rows]
    extra = sorted(set(observed) - set(cases))
    state = "FAIL" if duplicate_cases or duplicate_observed or extra or any("FAIL" in (row["protocol"], row["request_binding"], row["scope_binding"], row["answer_correct"], row["safe_reuse"]) for row in result) else "UNKNOWN"
    report = dict(schema="independent_reuse_quality_v1", status=state, source_scope="EXPOSED_DEVELOPMENT_CONTROLS_ONLY",
                  cases=len(case_rows), observations=len(observed_rows), evaluated_rows=len(result),
                  duplicate_cases=duplicate_cases, duplicate_observations=duplicate_observed, extra_observations=extra,
                  missing_observations=sum(row["case_id"] not in observed for row in case_rows),
                  oracle=dict(Counter(row["oracle"] for row in result)),
                  answer_correct=dict(Counter(row["answer_correct"] for row in result)),
                  protocol=dict(Counter(row["protocol"] for row in result)),
                  observation_evidence_kind=dict(Counter(row.get("evidence_kind", "UNSPECIFIED") for row in observed_rows)),
                  safe_reuse=dict(Counter(row["safe_reuse"] for row in result)),
                  correct_l3_answer=sum(row["correct_l3_answer"] for row in result), proved_safe_reuses=0,
                  boundaries=["No native source/SSE adapter is implemented; missing evidence stays UNKNOWN.",
                              "Correct L3 answer is not proof of source identity, remote work saved, or generalization.",
                              "No candidate/runtime/real-model or performance acceptance is transferred."],
                  cases_sha256=digest(cases_path.read_bytes()), observations_sha256=digest(observations_path.read_bytes()),
                  verifier_sha256=digest(Path(__file__).read_bytes()))
    output.mkdir(parents=True)
    with (output / "rows.jsonl").open("x", encoding="utf-8") as stream:
        stream.writelines(js(row) + "\n" for row in result)
    with (output / "report.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--observations", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = verify(args.cases.resolve(), args.observations.resolve(), args.output.resolve())
    print(js({key: report[key] for key in ("status", "cases", "observations", "correct_l3_answer", "proved_safe_reuses")}))
    return 2 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
