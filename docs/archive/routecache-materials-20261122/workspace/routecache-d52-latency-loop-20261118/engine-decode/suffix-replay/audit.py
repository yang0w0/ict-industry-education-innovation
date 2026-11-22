"""Aggregate-only offline replay of visible D52 origin transcripts."""
import argparse
from collections import Counter, OrderedDict
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re


DRAFTS = (2, 4, 8)
MAX_ROWS = 100_000
MAX_LINE = 16 * 1024 * 1024
MAX_TOKENS = 4_096
MAX_TOTAL_TOKENS = 2_000_000
OMIT = (ValueError, TypeError, KeyError, UnicodeError, RecursionError)
DONE = object()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def strict_json(data):
    # Same duplicate-key and nonfinite-constant policy as runner/export_safe.py.
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "duplicate_key")
        return obj

    def nonfinite(_):
        raise ValueError("nonfinite")

    return json.loads(data, object_pairs_hook=unique, parse_constant=nonfinite)


def rows(paths, counts, source):
    for path in paths:
        with path.open("rb") as stream:
            while line := stream.readline(MAX_LINE + 1):
                counts[source + "_lines"] += 1
                if counts[source + "_lines"] > MAX_ROWS or len(line) > MAX_LINE:
                    raise OverflowError
                try:
                    row = strict_json(line)
                    require(type(row) is dict, "nonobject")
                except OMIT:
                    counts[source + "_malformed"] += 1
                    continue
                yield row


def identifier(value):
    return type(value) is str and 0 < len(value) <= 512 and value.isprintable() and value == value.strip()


def headers(row, key):
    source = row.get(key)
    if source is None:
        return {}
    require(type(source) is dict and all(type(k) is str for k in source), "headers")
    lowered = {k.lower(): v for k, v in source.items()}
    require(len(lowered) == len(source), "headers")
    return lowered


def data_events(raw):
    # D52 helpers/analyze.py groups SSE data lines by native response frame.
    for response in raw["responses"]:
        require(type(response) is dict and type(response.get("packets")) is list, "response")
        parts = []
        for packet in response["packets"]:
            require(type(packet) is dict and type(packet.get("name")) is str, "packet")
            if packet["name"] == "data":
                require(type(packet.get("value")) is str, "packet_value")
                parts.append(packet["value"])
        if not parts:
            continue
        joined = "\n".join(parts)
        try:
            yield DONE if joined.strip() == "[DONE]" else strict_json(joined)
        except ValueError:
            if len(parts) == 1:
                raise
            for part in parts:
                yield DONE if part.strip() == "[DONE]" else strict_json(part)


def transcript(raw):
    require(type(raw["responses"]) is list, "responses")
    parts, finish, usage, done, nonvisible = [], None, None, False, False
    for event in data_events(raw):
        require(not done, "data_after_done")
        if event is DONE:
            done = True
            continue
        require(type(event) is dict and event.get("error") is None, "event")
        choices = event.get("choices", [])
        require(type(choices) is list, "choices")
        seen = False
        for offset, choice in enumerate(choices):
            require(type(choice) is dict, "choice")
            index = choice.get("index", offset)
            require(type(index) is int and index >= 0, "choice_index")
            if index != 0:
                continue
            require(not seen and finish is None, "choice_sequence")
            seen = True
            delta = choice.get("delta")
            require(delta is None or type(delta) is dict, "delta")
            delta = delta or {}
            nonvisible |= any(delta.get(k) for k in ("reasoning_content", "reasoning", "tool_calls", "function_call", "refusal"))
            content = delta.get("content")
            require(content is None or type(content) is str, "content")
            if content:
                parts.append(content)
            finish = choice.get("finish_reason")
        if event.get("usage") is not None and event["usage"] != {}:
            candidate = event["usage"]
            require(type(candidate) is dict and type(candidate.get("completion_tokens")) is int
                    and candidate["completion_tokens"] >= 0, "usage")
            require(usage is None or candidate["completion_tokens"] >= usage["completion_tokens"], "usage_order")
            usage = candidate
    require(done and identifier(finish), "incomplete")
    return "".join(parts), finish, usage or {}, nonvisible


def single_key_receipt(arm):
    path = arm / "native/command.json"
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        document = strict_json(stream.read(64 * 1024))
    args = document["argv"]
    return (document.get("key_env") == "RC_BENCH_KEY" and type(args) is list
            and args.count("--url") == 1 and "--streaming" in args
            and args[args.index("--url") + 1:args.index("--url") + 2] == ["http://127.0.0.1:28093"]
            and not any(a.startswith(("--api-key", "--header", "--request-header")) for a in args))


def scope_for(raw, one_key):
    # The D52 wrapper adds one bearer from key_env. A redaction by itself
    # never establishes equality. Supplied tenant overrides fail closed.
    request = headers(raw, "request_headers")
    payload = raw["payload"]
    auth = request.get("authorization")
    if (any(k in request for k in ("x-tenant-id", "x-api-key", "api-key", "cookie", "proxy-authorization"))
            or not identifier(auth) or not identifier(payload.get("model"))):
        return None
    value = auth[7:] if auth.lower().startswith("bearer ") else auth
    redacted = value.strip("[]<>* ").lower() == "redacted"
    if redacted and one_key:
        principal = ("single_launch",)
    elif auth.lower().startswith("bearer ") and not re.search(r"redact|[*<>\[\]\s]", auth[7:], re.I) and auth[7:]:
        principal = ("bearer", sha256(auth[7:].encode()).digest())
    else:
        return None
    header_fields = ("x-session-id", "x-session-affinity", "x-user-id", "x-security-scope", "x-knowledge-version",
                     "x-org-id", "x-project-id", "openai-organization", "openai-project")
    payload_fields = ("model", "user", "session_id", "session", "tenant_id", "tenant", "security_scope", "cache_salt")
    components = tuple(source.get(k) for source, keys in ((request, header_fields), (payload, payload_fields)) for k in keys)
    if any(v is not None and (not identifier(v) or "redact" in v.lower()) for v in components):
        return None
    return principal + components


def verified_join(audit, meta, response):
    client, reply = meta.get("x_request_id"), response.get("x-request-id")
    pairs = ((client, audit.get("client_request_id")), (reply, audit.get("request_id")))
    return (any(value is not None for value, _ in pairs)
            and all(value is None or (identifier(value) and value == audited) for value, audited in pairs))


@dataclass
class Origin:
    start: int
    end: int
    scope: tuple | None
    tokens: tuple
    cohort: str = "exact"


def read_origins(arm, tokenizer):
    counts, omitted, usage_checks = Counter(), Counter(), Counter()
    audited, audited_ids, ambiguous = {}, {}, set()
    for row in rows([arm / "requests-audited.jsonl"], counts, "audited"):
        session = row.get("session_num")
        if type(session) is not int or session < 0:
            counts["audited_invalid_session"] += 1
            continue
        for key in ("client_request_id", "request_id"):
            value = row.get(key)
            if identifier(value):
                previous = audited_ids.setdefault((key, value), session)
                if previous != session:
                    ambiguous.update((previous, session))
        if session in audited:
            ambiguous.add(session)
            counts["audited_duplicate_session_rows"] += 1
            continue
        keys = ("client_request_id", "request_id", "ok", "status", "cache_status",
                "start_ns", "end_ns", "backend", "output_tokens", "answer_sha256")
        audited[session] = {key: value if identifier(value) or type(value) in (bool, int) or value == ""
                            else False for key in keys if (value := row.get(key)) is not None}

    paths = sorted((arm / "native/artifacts").glob("**/profile_export_raw.jsonl"))
    if not paths:
        raise FileNotFoundError
    try:
        one_key = single_key_receipt(arm)
    except OMIT + (OSError, AttributeError):
        one_key = False
    seen, joined, duplicates, candidates = set(), set(), set(), {}
    held_tokens = 0
    for raw in rows(paths, counts, "raw"):
        meta = raw.get("metadata")
        if type(meta) is dict and meta.get("benchmark_phase") == "warmup":
            counts["raw_warmup"] += 1
            continue
        session = meta.get("session_num") if type(meta) is dict else None
        if type(session) is not int or session < 0:
            counts["raw_invalid_session"] += 1
            continue
        if session in seen:
            duplicates.add(session)
            counts["raw_duplicate_session_rows"] += 1
            continue
        seen.add(session)
        if session not in audited:
            counts["raw_without_audited_session"] += 1
            continue
        if session in ambiguous:
            counts["raw_ambiguous_audited_identity"] += 1
            continue
        row = audited[session]
        try:
            response = headers(raw, "response_headers")
        except OMIT:
            counts["raw_invalid_response_headers"] += 1
            continue
        if not verified_join(row, meta, response):
            counts["raw_unverified_join"] += 1
            continue
        joined.add(session)
        if row.get("ok") is not True or row.get("status") != 200:
            omitted["audited_unsuccessful"] += 1
        elif row.get("cache_status") in ("HIT", "MERGED"):
            omitted["audited_non_origin"] += 1
        elif row.get("cache_status") not in ("MISS", "BYPASS"):
            omitted["audited_origin_unknown"] += 1
        else:
            candidates[session] = build_origin(row, raw, meta, response, tokenizer, one_key, usage_checks)
            origin, _, _ = candidates[session]
            if origin:
                held_tokens += len(origin.tokens)
                if held_tokens > MAX_TOTAL_TOKENS:
                    raise OverflowError

    # Quarantine both sides of duplicate native matches before any replay.
    omitted["duplicate_origin_sessions"] = len(duplicates & candidates.keys())
    origins = []
    for session, (origin, reason, measured) in candidates.items():
        counts["joined_origin_candidates"] += 1
        if measured is None:
            counts["origin_candidates_without_audited_usage"] += 1
        else:
            counts["audited_origin_candidate_usage_tokens"] += measured
        if session in duplicates or origin is None:
            if session not in duplicates:
                omitted[reason] += 1
            if measured is not None:
                counts["omitted_origin_audited_usage_tokens"] += measured
        else:
            origins.append(origin)
            counts["origins_without_cross_request_scope"] += origin.scope is None
    counts["audited_unique_sessions"] = len(audited)
    counts["audited_ambiguous_sessions"] = len(ambiguous)
    counts["audited_without_verified_raw"] = len(audited.keys() - joined)
    counts["raw_audited_first_verified_sessions"] = len(joined)
    counts["verified_sessions_excluded_for_raw_duplicates"] = len(joined & duplicates)
    # Include unmatched successful audited origin candidates in the usage denominator.
    for row in audited.values():
        if row.get("ok") is True and row.get("status") == 200 and row.get("cache_status") in ("MISS", "BYPASS"):
            counts["all_audited_origin_sessions"] += 1
            if positive_int(row.get("output_tokens")):
                counts["all_audited_origin_usage_tokens"] += row["output_tokens"]
            else:
                counts["all_audited_origins_without_usage"] += 1
    counts["replayed_origins"] = len(origins)
    counts["audited_origin_sessions_not_replayed"] = counts["all_audited_origin_sessions"] - len(origins)
    counts["replayed_audited_usage_tokens"] = sum(len(o.tokens) + (o.cohort == "stop_plus_one") for o in origins)
    counts["all_omitted_audited_origin_usage_tokens"] = (
        counts["all_audited_origin_usage_tokens"] - counts["replayed_audited_usage_tokens"])
    return origins, dict(counts), dict(omitted), dict(usage_checks)


def positive_int(value):
    return type(value) is int and value > 0


def build_origin(row, raw, meta, response, tokenizer, one_key, checks):
    measured = row.get("output_tokens")
    measured = measured if positive_int(measured) else None
    backend = row.get("backend")
    start, end = row.get("start_ns"), row.get("end_ns")
    if (not positive_int(start) or not positive_int(end) or start > end
            or start != meta.get("request_start_ns") or end != meta.get("request_end_ns")):
        return None, "unverified_time", measured
    if (raw.get("status") != 200 or raw.get("error")
            or response.get("x-cache-status", row["cache_status"]) != row["cache_status"]):
        return None, "raw_status_conflict", measured
    if not identifier(backend) or backend.lower() in ("cache", "unknown") or response.get("x-backend-id", backend) != backend:
        return None, "missing_or_conflicting_backend", measured
    try:
        text, finish, usage, nonvisible = transcript(raw)
        digest = sha256(text.encode("utf-8")).hexdigest()
    except OMIT + (AttributeError,):
        return None, "malformed_or_incomplete_sse", measured
    audited_hash = row.get("answer_sha256")
    if audited_hash not in (None, "") and audited_hash != digest:
        checks["sha_mismatch"] += 1
        return None, "sha_mismatch", measured
    checks["sha_verified" if audited_hash else "sha_unavailable"] += 1
    if not text:
        return None, "empty_content", measured
    count = usage.get("completion_tokens")
    if not positive_int(count) or measured is None:
        return None, "missing_usage", measured
    if count != measured:
        return None, "sse_audited_usage_mismatch", measured
    details = usage.get("completion_tokens_details") or {}
    if (nonvisible or finish not in ("stop", "length") or type(details) is not dict
            or details.get("reasoning_tokens") not in (None, 0)):
        checks["nonvisible_output_or_usage"] += 1
        return None, "nonvisible_output_or_usage", measured
    try:
        tokens = tuple(tokenizer.encode(text, add_special_tokens=False).ids)
        if not tokens or tokenizer.decode(list(tokens), skip_special_tokens=False) != text:
            return None, "tokenizer_non_roundtrip", measured
    except Exception:
        return None, "tokenizer_error", measured
    if count == len(tokens):
        cohort = "exact"
    elif count == len(tokens) + 1 and finish == "stop":
        cohort = "stop_plus_one"
    else:
        checks["usage_length_mismatch"] += 1
        return None, "usage_length_mismatch", measured
    checks[cohort] += 1
    if len(tokens) > MAX_TOKENS:
        return None, "per_origin_token_cap", measured
    payload = raw.get("payload")
    if (type(payload) is not dict or type(payload.get("temperature")) not in (int, float)
            or payload["temperature"] != 0 or type(payload.get("n", 1)) is not int or payload.get("n", 1) != 1):
        return None, "unverified_greedy_request", measured
    try:
        scope = scope_for(raw, one_key)
    except OMIT:
        scope = None
    return Origin(start, end, (backend, scope) if scope is not None else None, tokens, cohort), None, measured


def ratio(num, den):
    return num / den if den else None


class Tally:
    def __init__(self, cap):
        self.cap = cap
        self.origins = self.positions = self.decode = self.iterations = 0
        self.covered = self.next_match = 0
        self.offsets = [Counter() for _ in range(cap)]

    def observe(self, pos, tokens, draft, verifying):
        visible = 0
        accepted = 0
        for offset, token in enumerate(draft):
            counter = self.offsets[offset]
            counter["proposed"] += 1
            counter["at_verification"] += verifying
            target = pos + offset
            if target < len(tokens):
                visible += 1
                counter["visible"] += 1
                if offset == accepted and token == tokens[target]:
                    accepted += 1
                    counter["accepted"] += 1
                    counter["accepted_at_verification"] += verifying
        self.covered += visible > 0
        self.next_match += accepted > 0
        return accepted

    def result(self):
        return dict(origins=self.origins, visible_output_positions=self.positions,
                    covered_next_positions=self.covered, matched_next_positions=self.next_match,
                    covered_fraction=ratio(self.covered, self.positions),
                    matched_fraction=ratio(self.next_match, self.positions),
                    baseline_decode_iterations=self.decode, equivalent_verified_decode_iterations=self.iterations,
                    draft_offsets=[dict(offset=i, proposed=c["proposed"], proposed_visible=c["visible"],
                                        proposed_beyond_visible=c["proposed"] - c["visible"], accepted=c["accepted"],
                                        proposed_at_verification=c["at_verification"],
                                        accepted_at_verification=c["accepted_at_verification"],
                                        acceptance_fraction=ratio(c["accepted"], c["visible"]))
                                   for i, c in enumerate(self.offsets, 1)])


def replay(origins, suffix=3, entries=32_768, own_prefix=False):
    history = OrderedDict()
    starts = sorted(range(len(origins)), key=lambda i: origins[i].start)
    finished = iter(sorted(range(len(origins)), key=lambda i: origins[i].end))
    ready = next(finished, None)
    totals = {cohort: {cap: Tally(cap) for cap in DRAFTS} for cohort in ("all", "exact", "stop_plus_one")}
    for index in starts:
        origin = origins[index]
        while ready is not None and origins[ready].end < origin.start:
            prior = origins[ready]
            if prior.scope is not None:
                for pos in range(suffix, len(prior.tokens)):
                    key = prior.scope, prior.tokens[pos - suffix:pos]
                    history[key] = prior.tokens[pos:pos + DRAFTS[-1]]
                    history.move_to_end(key)
                    if len(history) > entries:
                        history.popitem(last=False)
            ready = next(finished, None)

        tokens = origin.tokens
        tallies = [(totals[cohort][cap], 1) for cohort in ("all", origin.cohort) for cap in DRAFTS]
        for tally, _ in tallies:
            tally.origins += 1
            tally.positions += len(tokens)
            tally.decode += len(tokens) - 1
        own = {}
        for pos in range(len(tokens)):
            draft = ()
            if pos >= suffix:
                if own_prefix and pos > suffix:
                    own[tokens[pos - suffix - 1:pos - 1]] = pos - 1
                tail = tokens[pos - suffix:pos]
                draft = history.get((origin.scope, tail), ())
                if not draft and tail in own:
                    start = own[tail]
                    draft = tokens[start:min(start + DRAFTS[-1], pos)]
            # Both proposal construction and its dynamic length use known data only.
            for i, (tally, cursor) in enumerate(tallies):
                accepted = tally.observe(pos, tokens, draft[:tally.cap], pos == cursor)
                if pos == cursor:
                    tally.iterations += 1
                    tallies[i] = (tally, pos + accepted + 1)
    return {cohort: {cap: tally.result() for cap, tally in group.items()} for cohort, group in totals.items()}


class Parser(argparse.ArgumentParser):
    def error(self, _):
        self.exit(2, '{"status":"invalid_arguments"}\n')


def main():
    parser = Parser(description=__doc__)
    parser.add_argument("arm", type=Path)
    parser.add_argument("tokenizer", type=Path)
    parser.add_argument("--suffix", type=int, choices=range(2, 9), default=3)
    parser.add_argument("--entries", type=int, default=32_768)
    parser.add_argument("--own-prefix", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.entries <= 131_072 or not args.arm.name.endswith("-G") or args.tokenizer.name != "tokenizer.json":
        parser.error(None)
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    os.environ["RAYON_NUM_THREADS"] = "1"
    try:
        from tokenizers import Tokenizer

        if args.tokenizer.stat().st_size > 64 * 1024 * 1024:
            raise OverflowError
        tokenizer = Tokenizer.from_file(str(args.tokenizer))
        origins, counts, omitted, checks = read_origins(args.arm, tokenizer)
        result = dict(status="replayed" if origins else "no_replayable_origins", counts=counts, omitted=omitted,
                      checks=checks, suffix=args.suffix, history_entry_cap=args.entries, own_prefix=args.own_prefix,
                      replay=replay(origins, args.suffix, args.entries, args.own_prefix))
    except OverflowError:
        result = {"status": "resource_limit"}
    except FileNotFoundError:
        result = {"status": "missing_input"}
    except ImportError:
        result = {"status": "tokenizer_dependency_unavailable"}
    except Exception:
        # Parser/tokenizer exceptions can embed input text and paths.
        result = {"status": "audit_failed"}
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0 if result["status"] == "replayed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
