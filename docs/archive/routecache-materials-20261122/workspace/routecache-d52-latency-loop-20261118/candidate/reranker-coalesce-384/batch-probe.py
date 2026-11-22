"""Untimed score parity and exact formatted-token checks for the packing trial."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import urlsplit, urlunsplit

from reranker_position_evidence import SCORE_TOLERANCE, probe_scores, scores


SLOT_CONTEXT = 512
GROUPS = (
    ("below", (352,)),
    ("at", (384,)),
    ("above_by_one", (385,)),
    ("long_pair", (432, 432)),
    ("mixed", (432, 60, 96)),
    ("short_straddle", (151, 151, 151, 151)),
    ("slot_limit", (512,)),
)
QUERY = "Which city is the capital of France?"
SUFFIXES = tuple(f" The proposed capital of France is {city}." for city in ("Paris", "Berlin", "Tokyo", "Rome"))
RERANK_PATHS = {"/rerank", "/reranking", "/v1/rerank", "/v1/reranking"}
TASK = rb"\bid\s+(\d+)\s+\|\s+task\s+(\d+)\s+\|\s+"
START = re.compile(TASK + rb"new prompt, n_ctx_slot = (\d+), n_keep = -?\d+, task\.n_tokens = (\d+)\b")
DONE = re.compile(TASK + rb"prompt done, n_tokens = (\d+), batch\.n_tokens = (\d+)\b")
RELEASE = re.compile(TASK + rb"stop processing: n_tokens = (\d+), truncated = (\d+)\b")
LOG_LIMIT = 128 * 1024


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def task_witnesses(log):
    """Prove the original server prepared and completed each observed whole prompt."""
    rows = []
    keyed = [{}, {}, {}]
    for pattern, table in zip((START, DONE, RELEASE), keyed, strict=True):
        for match in pattern.finditer(log):
            slot, task, first, second = map(int, match.groups())
            key = (slot, task)
            require(key not in table, "Duplicate prompt lifecycle marker")
            table[key] = (match.start(), first, second)
    starts, finished, released = keyed
    require(starts and starts.keys() == finished.keys() == released.keys(), "Incomplete prompt lifecycle witness")
    for (slot, task), (start_at, context, tokens) in starts.items():
        done_at, decoded, logical_summary = finished[(slot, task)]
        released_at, released_tokens, truncated = released[(slot, task)]
        require(start_at < done_at < released_at and context == SLOT_CONTEXT and 0 < tokens <= context
                and decoded == released_tokens == tokens and truncated == 0, "Prompt was truncated or its length is unproved")
        rows.append(dict(slot=slot, task=task, slot_context=context, formatted_tokens=tokens,
                         processed_tokens=decoded, truncated=False, logical_batch_tokens=logical_summary))
    return rows


def observe(request, extra, endpoint, payload, budget):
    budget()
    extra.drain()
    path = Path(extra.log)
    with path.open("rb") as stream:
        offset = stream.seek(0, 2)
        status, body = request(endpoint, payload, timeout=10)
        extra.drain()
        require(stream.seek(offset) == offset, "Cannot verify the reranker log cut")
        log = stream.read(LOG_LIMIT + 1)
    require(status == 200, f"Rerank prompt probe returned HTTP {status}")
    require(0 < len(log) <= LOG_LIMIT and log.endswith(b"\n"), "Incomplete prompt log cut")
    observed = task_witnesses(log)
    reply = json.loads(body)
    require(isinstance(reply, dict) and isinstance(reply.get("usage"), dict), "Rerank probe returned no usage envelope")
    usage = reply["usage"]
    total = len(payload["documents"])
    scored = scores(body, total)
    tokens = sum(row["formatted_tokens"] for row in observed)
    require(total == len(observed) and type(usage.get("prompt_tokens")) is int
            and usage["prompt_tokens"] == usage.get("total_tokens") == tokens,
            "HTTP usage does not account for all whole prompts")
    require(-1e6 not in scored["by_index"], "Reranker returned the native missing-embedding sentinel")
    return dict(payload_sha256=digest(payload), formatted_tokens=sorted(row["formatted_tokens"] for row in observed),
                total_prompt_tokens=tokens, http_status=status, scores=scored, tasks=observed)


def tokenize(request, endpoint, text, budget):
    budget()
    status, body = request(endpoint, {"content": text, "add_special": False, "parse_special": False}, timeout=10)
    require(status == 200, f"Tokenizer probe returned HTTP {status}")
    reply = json.loads(body)
    require(isinstance(reply, dict), "Tokenizer returned an invalid envelope")
    tokens = reply.get("tokens")
    require(isinstance(tokens, list) and tokens and all(type(token) is int and token >= 0 for token in tokens),
            "Tokenizer returned an invalid token sequence")
    return tokens


def document(repetitions, suffix):
    return "Reference" + " document" * repetitions + suffix


def payload(model, documents):
    # Jina response keeps the usage field. The frozen warm probes use the gateway's TEI format.
    return {"model": model, "query": QUERY, "documents": documents}


def fit_document(request, endpoint, index, target, calibration, budget):
    baseline_raw, baseline_formatted = calibration[index]
    wanted = baseline_raw + target - baseline_formatted
    repetitions = 16 + target - baseline_formatted
    for _ in range(8):
        require(0 <= repetitions <= SLOT_CONTEXT, "Synthetic token calibration exceeded its fixed budget")
        text = document(repetitions, SUFFIXES[index])
        tokens = tokenize(request, endpoint, text, budget)
        if len(tokens) == wanted:
            return text, (len(tokens), digest(tokens))
        repetitions += wanted - len(tokens)
    raise ValueError(f"Could not construct a fixed {target}-token prompt")


def run_probes(campaign, extra, endpoint, payloads, budget):
    """Return an arm-neutral receipt, including a failed probe before pressure."""
    output = dict(passed=False, warm=[], length_groups=[], error=None)
    url = urlsplit(endpoint)
    require(url.scheme == "http" and url.netloc == "127.0.0.1:18193" and url.path in RERANK_PATHS
            and not url.query and not url.fragment, "Probe endpoint must be the private loopback reranker")
    require(len(payloads) == 8 and len({item["model"] for item in payloads}) == 1, "Eight fixed warm groups required")
    tokenizer = urlunsplit(url._replace(path="/tokenize"))
    model = payloads[0]["model"]
    try:
        for _ in range(2):
            warm = []
            for item in payloads:
                budget()
                extra.drain()
                scored = probe_scores(campaign.request, endpoint, item)
                require(-1e6 not in scored["by_index"], "Warm score returned the missing-embedding sentinel")
                warm.append(dict(payload_sha256=digest(item), scores=scored))
            output["warm"] = warm
        calib = []
        for suffix in SUFFIXES:
            text = document(16, suffix)
            tokens = tokenize(campaign.request, tokenizer, text, budget)
            checked = observe(campaign.request, extra, endpoint, payload(model, [text]), budget)
            calib.append((len(tokens), checked["formatted_tokens"][0]))
        for name, targets in GROUPS:
            docs = [fit_document(campaign.request, tokenizer, idx, target, calib, budget)
                    for idx, target in enumerate(targets)]
            witness = observe(campaign.request, extra, endpoint, payload(model, [text for text, _ in docs]), budget)
            require(Counter(witness["formatted_tokens"]) == Counter(targets), f"Unexpected formatted length in {name}")
            output["length_groups"].append(dict(name=name, target_tokens=list(targets),
                                                raw_document_tokens=[values[0] for _, values in docs],
                                                raw_token_sha256=[values[1] for _, values in docs],
                                                **witness))
        extra.drain()
        output["passed"] = True
    except (OSError, ValueError) as error:
        output["error"] = str(error)
    return output


def compare_probes(a, b):
    comparisons = {}
    for key, count in (("warm", 8), ("length_groups", len(GROUPS))):
        comparisons[key] = []
        if len(a[key]) != count or len(b[key]) != count:
            continue
        for left, right in zip(a[key], b[key], strict=True):
            lhs, rhs = (row["scores"] for row in (left, right))
            deltas = [abs(x - y) for x, y in zip(lhs["by_index"], rhs["by_index"], strict=True)]
            equal_inputs = all(left.get(field) == right.get(field) for field in
                               ("name", "payload_sha256", "formatted_tokens", "raw_token_sha256"))
            passed = equal_inputs and max(deltas) <= SCORE_TOLERANCE and all(
                lhs[field] == rhs[field] for field in ("wire_order", "descending_order"))
            comparisons[key].append(dict(passed=passed, payload_sha256=left["payload_sha256"],
                                         name=left.get("name"), max_abs_score_delta=max(deltas)))
    passed = a["passed"] is True and b["passed"] is True and len(comparisons["warm"]) == 8 and (
        len(comparisons["length_groups"]) == len(GROUPS) and all(row["passed"] for rows in comparisons.values() for row in rows)
    )
    return dict(passed=passed, absolute_score_tolerance=SCORE_TOLERANCE, **comparisons)
