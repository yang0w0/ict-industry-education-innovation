"""Replay the frozen b216 answer admission guard on private archived native SSE."""

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
CANDIDATE = HERE.parent / "candidate"
BASE = CANDIDATE / "steady-pack" / "src"
B216_PARENT = CANDIDATE / "corroboration-query-close"
B216_SHA = "b2161d2b7c437c69413eb4da6df449ba38d502662971b6c2859beedc1e5ecea8"
INPUT_SHA = "991f2c4dc5905900577ef7e7e4ef491a3923e4f8c97f16b6b711650a464229f9"
LABEL_SHA = "4f9c2b8dcdc0f024f56b688366060c3c1df573389bf6c73db872dba0ce362c16"
REUSED = {"HIT", "MERGED"}

CACHE_BRIDGE = r'''package cache

import "encoding/json"

// ReplayArchivedAnswerGuard is linked only into the temporary read-only replay test.
func ReplayArchivedAnswerGuard(request, value []byte, maxBytes int64) (AnswerCacheDecision, bool) {
    var input struct {
        Model string `json:"model"`
        Messages json.RawMessage `json:"messages"`
    }
    if json.Unmarshal(request, &input) != nil || input.Model == "" {
        return AnswerCacheDecision{}, false
    }
    messages, err := NormalizeMessages(input.Messages)
    if err != nil {
        return AnswerCacheDecision{}, false
    }
    params, err := ExtractParams(request)
    if err != nil {
        return AnswerCacheDecision{}, false
    }
    query := semanticEntryFrom(SemanticInput{
        Model: input.Model, NormalizedMessages: messages, Parameters: params,
    }, "", 32768)
    entry := query
    entry.Value, entry.ContentType = value, "application/json; charset=utf-8"
    opts := SemanticAnswerGuardOptions{Enabled: true, MaxAnswerBytes: maxBytes}
    return semanticCheckAnswer(query, entry, opts), true
}
'''

API_TEST = r'''package api

import (
    "bufio"
    "crypto/sha256"
    "encoding/hex"
    "encoding/json"
    "os"
    "strings"
    "testing"

    "maas-smart-gateway/internal/cache"
)

func TestAnswerGuardArchiveReplay(t *testing.T) {
    if os.Getenv("ROUTECACHE_ARCHIVE_REPLAY") != "1" { t.Fatal("replay mode not enabled") }
    scanner := bufio.NewScanner(os.Stdin)
    scanner.Buffer(make([]byte, 64<<10), 16<<20)
    out := json.NewEncoder(os.Stdout)
    for scanner.Scan() {
        var row struct {
            Index int `json:"index"`
            Request json.RawMessage `json:"request"`
            SSE []string `json:"events"`
            AnswerSHA string `json:"answer_sha256"`
            Limit int64 `json:"max_answer_bytes"`
        }
        if json.Unmarshal(scanner.Bytes(), &row) != nil { t.Fatal("invalid archive input") }
        collector := newStreamCollector(1 << 20)
        for _, event := range row.SSE {
            for _, line := range strings.Split(event, "\n") {
                collector.Write([]byte("data: " + line + "\n"))
            }
            collector.Write([]byte("\n"))
        }
        type outcome struct {
            Collected bool `json:"collected"`
            cache.AnswerCacheDecision
        }
        guard := func(value []byte) outcome {
            if value == nil {
                return outcome{AnswerCacheDecision: cache.AnswerCacheDecision{Reason: "stream_envelope_unproved"}}
            }
            var response struct { Choices []struct { Message struct { Content string `json:"content"` } `json:"message"` } `json:"choices"` }
            if json.Unmarshal(value, &response) != nil || len(response.Choices) != 1 { t.Fatal("collector envelope mismatch") }
            digest := sha256.Sum256([]byte(response.Choices[0].Message.Content))
            if hex.EncodeToString(digest[:]) != row.AnswerSHA { t.Fatal("collector answer digest mismatch") }
            verdict, valid := cache.ReplayArchivedAnswerGuard(row.Request, value, row.Limit)
            if !valid { t.Fatal("archived request normalization rejected") }
            return outcome{true, verdict}
        }
        if err := out.Encode(struct {
            Index int `json:"index"`
            Strict outcome `json:"strict"`
            OriginMetadata outcome `json:"origin_metadata"`
        }{row.Index, guard(collector.ExtractChatCompletion(true)), guard(collector.extractChatCompletion(true, true))}); err != nil { t.Fatal("could not emit archive verdict") }
    }
    if scanner.Err() != nil { t.Fatal("archive input could not be read") }
}
'''


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build(go, binary, native=False):
    require(sha(B216_PARENT / "gateway-corroboration-query-close") == B216_SHA, "Original b216 binary digest differs")
    go = Path(go).resolve(strict=True)
    version = subprocess.check_output([go, "version"], text=True).split()
    require(version[2] == "go1.27.4", "Replay build requires Go 1.27.4")
    overlay = json.loads((B216_PARENT / ".build" / "candidate.json").read_bytes())
    require(all(Path(path).is_file() for path in overlay["Replace"].values()), "The original b216 Go overlay is incomplete")
    binary = binary.resolve()
    require(not binary.exists(), "Replay binary output must be new")
    with tempfile.TemporaryDirectory(prefix="rc-guard-") as temporary:
        work = Path(temporary)
        for package, name, content in (
            ("cache", "archive_replay_bridge.go", CACHE_BRIDGE),
            ("api", "archive_replay_test.go", API_TEST),
        ):
            source = work / name
            source.write_text(content, encoding="utf-8", newline="\n")
            overlay["Replace"][str(BASE / "internal" / package / name)] = str(source)
        spec = work / "overlay.json"
        spec.write_text(json.dumps(overlay), encoding="utf-8")
        env = dict(os.environ, GOENV="off", GOWORK="off", GOTOOLCHAIN="local", GOPROXY="off", GOSUMDB="off",
                   GOTELEMETRY="off", GOFLAGS="", GOOS=version[3].split("/")[0] if native else "linux",
                   GOARCH="amd64", GOAMD64="v1", CGO_ENABLED="0")
        if os.name == "nt":
            cache = work / "cache"
            cache.mkdir()
            proxy = CANDIDATE / "cohort-vector-joint" / ".scratch-cache.py"
            env.update(GOCACHE=str(cache), GOTMPDIR=str(work), GOCACHEPROG=subprocess.list2cmdline([
                sys.executable, "-B", str(proxy), str(cache), str(B216_PARENT / ".build" / "cache"),
                str(CANDIDATE / "primary-veto" / ".build" / "cache"), str(CANDIDATE / "qdrant-http-observer" / ".gocache"),
            ]))
        subprocess.run([go, "test", "-c", "-mod=readonly", "-trimpath", "-overlay", spec,
                        "-o", binary, "./internal/api"], cwd=BASE, env=env, check=True)
    return {"binary_sha256": sha(binary), "base_gateway_sha256": B216_SHA, "target": env["GOOS"] + "/amd64"}


def records(path):
    with path.open(encoding="utf-8") as stream:
        yield from (json.loads(line) for line in stream if line.strip())


def payload_hash(payload):
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def visible_events(raw):
    events, found, finish = [], [], []
    done = 0
    for frame in raw.get("responses", []):
        data = ("\n".join(packet.get("value", "") for packet in frame["packets"] if packet.get("name") == "data")
                if "packets" in frame else frame.get("text", ""))
        if not data:
            continue
        events.append(data)
        if data.strip() == "[DONE]":
            done += 1
            continue
        entry = json.loads(data)
        require(not entry.get("error"), "Selected native archive has an SSE error")
        for choice in entry.get("choices", []):
            delta = choice.get("delta") or {}
            if delta.get("content"):
                found.append(delta["content"])
            if choice.get("finish_reason") is not None:
                finish.append(choice["finish_reason"])
    return events, "".join(found), finish, done


def cohort(case, labels, expected_wrong, correct_limit):
    first_pass = {}
    selected, complete_controls = {}, Counter()
    wrong, skipped, reused = [], Counter(), {}
    fields = ("session_num", "kind", "payload_sha256", "answer_sha256", "oracle_ok", "truncated",
              "finish_reasons", "client_request_id", "end_ns")
    for row in records(case / "requests-audited.jsonl"):
        session = row.get("session_num")
        if type(session) is not int or session < 0 or row.get("ok") is not True:
            continue
        if session < len(labels) and row.get("cache_status") not in REUSED:
            require(session not in first_pass, "Duplicate first-pass archive session")
            first_pass[session] = {key: row.get(key) for key in fields}
        elif session >= len(labels) and row.get("cache_status") in REUSED and row.get("oracle_ok") is False and type(row.get("start_ns")) is int:
            key = (row.get("payload_sha256"), row.get("answer_sha256"))
            reused[key] = max(reused.get(key, 0), row["start_ns"])
    for session, row in sorted(first_pass.items()):
        kind = row.get("kind")
        require(kind in {"new", "semantic"} and kind == labels[session]["kind"]
                and row.get("payload_sha256") == labels[session]["payload_sha256"], "First-pass payload, kind or label differs")
        if row.get("oracle_ok") is False:
            if row.get("truncated") is True or "length" in (row.get("finish_reasons") or ()):
                skipped[kind] += 1
                continue
            wrong.append(row)
        elif row.get("oracle_ok") is True and row.get("finish_reasons") == ["stop"] and complete_controls[kind] < correct_limit:
            require(session not in selected, "Duplicate first-pass archive session")
            complete_controls[kind] += 1
            selected[session] = ("correct_control", row)
    require(len(wrong) == expected_wrong, "Remaining first-pass wrong origin count differs")
    for row in wrong:
        session = row["session_num"]
        require(session not in selected, "Duplicate first-pass archive session")
        selected[session] = ("wrong", row)
    same_answer_expected = sum(type(row.get("end_ns")) is int and row["end_ns"] > 0
                               and reused.get((row.get("payload_sha256"), row.get("answer_sha256")), 0) >= row["end_ns"]
                               for row in wrong)
    return selected, {"wrong_by_input_kind": dict(Counter(row["kind"] for row in wrong)),
                      "excluded_length_wrong_by_input_kind": dict(skipped), "correct_controls_by_input_kind": dict(complete_controls),
                      "wrong_with_later_exact_payload_and_answer_match": same_answer_expected,
                      "original_selected_cache_source_applicable": 0}


def replay(case, label_path, binary, max_answer_bytes, expected_wrong, correct_limit):
    manifest = json.loads((case / "manifest.json").read_bytes())
    require((manifest.get("role"), manifest.get("concurrency"), manifest.get("issue_seconds"),
             manifest.get("gateway_sha256"), manifest.get("input_sha256")) == ("G", 64, 600, B216_SHA, INPUT_SHA),
            "Input is not the original pinned C64 600s G arm")
    require(sha(label_path) == LABEL_SHA, "Sealed workload labels differ")
    labels = list(records(label_path))
    require(len(labels) == 20_000 and all(row["index"] == i for i, row in enumerate(labels)), "Frozen label sequence differs")
    selected, counts = cohort(case, labels, expected_wrong, correct_limit)
    unique = set()
    totals = Counter()
    paths = sorted((case / "native" / "artifacts").rglob("profile_export_raw.jsonl")) or sorted(
        (case / "native" / "artifacts").rglob("raw_records_*.jsonl"))
    require(bool(paths), "Private native raw SSE archive is missing")
    with subprocess.Popen([binary.resolve(strict=True), "-test.run", "^TestAnswerGuardArchiveReplay$"],
                          env=dict(os.environ, ROUTECACHE_ARCHIVE_REPLAY="1"), stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        for path in paths:
            for raw in records(path):
                metadata = raw.get("metadata") or {}
                session = metadata.get("session_num")
                if metadata.get("benchmark_phase") != "profiling" or session not in selected:
                    continue
                group, audited = selected[session]
                require(session not in unique and metadata.get("x_request_id") == audited.get("client_request_id")
                        and raw.get("status") == 200, "Ambiguous native raw/audited identity")
                unique.add(session)
                payload = raw["payload"]
                label = labels[session]
                require(payload_hash(payload) == label["payload_sha256"], "Native raw payload does not match its frozen label")
                events, answer, finish, done = visible_events(raw)
                answer_sha = hashlib.sha256(answer.encode()).hexdigest()
                require(answer_sha == audited.get("answer_sha256") and finish == audited.get("finish_reasons") and done == 1,
                        "Original SSE does not match audited answer or terminal signals")
                try:
                    result = json.loads(answer)
                    oracle = isinstance(result, dict) and type(result.get("result")) is int and result["result"] == label["answer"]
                except ValueError:
                    oracle = False
                require(oracle == audited["oracle_ok"], "Archived oracle disagrees with independent reparse of sealed labels")
                index = len(unique)
                wire = dict(index=index, request=payload, events=events, answer_sha256=answer_sha, max_answer_bytes=max_answer_bytes)
                process.stdin.write((json.dumps(wire, ensure_ascii=False, separators=(",", ":")) + "\n").encode())
                process.stdin.flush()
                item = json.loads(process.stdout.readline())
                require(item.get("index") == index, "Go guard reply identity mismatch")
                terminal = "ordinary_stop" if finish == ["stop"] else "other_complete_terminal"
                for parser in ("strict", "origin_metadata"):
                    verdict = item[parser]
                    status = "math_verified" if verdict["MathVerified"] else "schema_only" if verdict["Allowed"] else "rejected"
                    totals[parser, group, label["kind"], terminal, verdict["collected"], status, verdict["Reason"]] += 1
        process.stdin.close()
        require(process.stdout.read().strip() == b"PASS" and process.wait() == 0, "Pinned Go guard replay failed")
    require(unique == selected.keys(), "Private SSE does not cover every selected origin")
    return {
        "base_gateway_sha256": B216_SHA, "guard_binary_sha256": sha(binary), "input_labels_sha256": LABEL_SHA,
        "max_answer_bytes": max_answer_bytes, "cohort": counts,
        "scope": "Offline query-side replay of observed downstream SSE through both existing b216 parsers. The answer guard ran only when that parser reconstructed the archived answer. No production guard activation, historical cache write, or selected entry is asserted.",
        "parsers": {"strict": "ExtractChatCompletion(true)",
                    "origin_metadata": "extractChatCompletion(true, true), permitting only the baseline's specific null vLLM metadata placeholders"},
        "independent_workload_oracle": {"verified_private_sse_and_labels": len(unique),
                                        "does_not_supply_production_guard_proof": True},
        "outcomes": [{"parser": parser, "cohort": group, "input_kind": kind, "terminal": terminal,
                      "semantic_guard_evaluated": collected, "guard_verdict": status, "reason": reason, "count": count}
                     for (parser, group, kind, terminal, collected, status, reason), count in sorted(totals.items())],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    compile_parser = commands.add_parser("build")
    compile_parser.add_argument("--go", type=Path, required=True)
    compile_parser.add_argument("--binary", type=Path, required=True)
    compile_parser.add_argument("--native", action="store_true", help="Build a native host binary for an offline fixture")
    replay_parser = commands.add_parser("replay")
    replay_parser.add_argument("--case", type=Path, required=True)
    replay_parser.add_argument("--input-labels", type=Path, required=True)
    replay_parser.add_argument("--guard-binary", type=Path, required=True)
    replay_parser.add_argument("--max-answer-bytes", type=int, required=True)
    replay_parser.add_argument("--expected-wrong", type=int, default=215)
    replay_parser.add_argument("--correct-limit-per-kind", type=int, default=128)
    args = parser.parse_args()
    if args.command == "build":
        result = build(args.go, args.binary, args.native)
    else:
        require(args.max_answer_bytes > 0 and args.expected_wrong >= 0 and args.correct_limit_per_kind >= 0,
                "Replay limits must be positive or zero where applicable")
        result = replay(args.case, args.input_labels, args.guard_binary, args.max_answer_bytes,
                        args.expected_wrong, args.correct_limit_per_kind)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
