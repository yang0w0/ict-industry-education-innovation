"""Audit a frozen Mooncake workload against the actual local model template."""
from collections import Counter, defaultdict
from itertools import islice, zip_longest
from pathlib import Path
import hashlib
import json
import math
import sys
import time

from jinja2 import TemplateError
from transformers import AutoTokenizer

MAX_CONTEXT = 8192
ALIAS = "routecache-bench"
BATCH = 192

def read_jsonl(path):
    with path.open(encoding="utf-8") as source:
        for line in source:
            yield json.loads(line)

def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def save(path, value):
    tmp = path.with_suffix(path.suffix + ".new")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)

def describe(histogram):
    n = sum(histogram.values())
    if n == 0:
        return {"n": 0}
    ordered = sorted(histogram.items())
    def kth(rank):
        for val, count in ordered:
            if rank < count:
                return val
            rank -= count
    result = {"n": n, "min": ordered[0][0], "max": ordered[-1][0],
              "mean": sum(x*c for x,c in ordered)/n}
    for p in (50, 90, 95, 99):
        index = (n-1)*p/100
        lo, hi = math.floor(index), math.ceil(index)
        a, b = kth(lo), kth(hi)
        result[f"p{p}"] = a + (b-a)*(index-lo)
    return result

def main():
    source, model, output = map(Path, sys.argv[1:4])
    frozen = json.loads((source/"workload-manifest.json").read_text(encoding="utf-8"))
    if frozen["tool_supported"] or any(sha256(source/name)!=digest for name,digest in frozen["sha256"].items()):
        raise RuntimeError("Frozen workload hashes or structured request mode do not match")
    tok = AutoTokenizer.from_pretrained(model, local_files_only=True, trust_remote_code=False, use_fast=True)
    template_path = Path(__file__).resolve().parent / "r1-empty-think.jinja"
    template = template_path.read_text(encoding="utf-8")
    suffix = "<｜Assistant｜><think>\n\n</think>\n"
    hist = defaultdict(lambda: defaultdict(Counter))
    counters = Counter()
    over_by_tier, over_by_kind = Counter(), Counter()
    template_failures, policy_examples, largest = [], [], []
    types_seen = Counter()
    for name in ("requests", "warmup"):
        if name == "requests":
            pairs = zip_longest(read_jsonl(source/"requests.jsonl"), read_jsonl(source/"labels.jsonl"))
        else:
            pairs = ((row, row) for row in read_jsonl(source/"warmup.jsonl"))
        while True:
            group = list(islice(pairs, BATCH))
            if not group:
                break
            rows = []
            for req, label in group:
                if not req or not label or req["session_id"] != label.get("id", label.get("session_id")):
                    raise RuntimeError("Frozen requests and answers did not join")
                body = req["payload"]
                counters[name] += 1
                types_seen.update(body.keys())
                kw = body.get("chat_template_kwargs", {})
                violations = (["model_alias"] if body.get("model") != ALIAS else [])
                violations += ["qwen_only_kwargs"] if "enable_thinking" in kw else []
                violations += ["unexpected_tools"] if body.get("tools") else []
                if violations and len(policy_examples) < 12:
                    policy_examples.append({"id":req["session_id"], "violations":violations})
                counters.update(violations)
                rows.append((req["session_id"], body, label))
            messages = [body["messages"] for _,body,_ in rows]
            try:
                rendered = tok.apply_chat_template(messages, chat_template=template, tokenize=False, add_generation_prompt=True)
            except TemplateError:
                rendered = []
                for (key, _, _), chat in zip(rows, messages, strict=True):
                    try:
                        rendered.append(tok.apply_chat_template(chat, chat_template=template, tokenize=False, add_generation_prompt=True))
                    except TemplateError as error:
                        rendered.append(None)
                        counters["template_failures"] += 1
                        if len(template_failures) < 15:
                            template_failures.append({"id":key,"error":str(error)[:180]})
            valid = [(row, text) for row, text in zip(rows, rendered, strict=True) if text is not None]
            if valid:
                prompt_lens = tok([text for _,text in valid], add_special_tokens=False, return_length=True)["length"]
                answer_lens = tok([row[2]["answer"] for row,_ in valid], add_special_tokens=False, return_length=True)["length"]
                for ((key, body, label), rendered_chat), plen, alen in zip(valid,prompt_lens,answer_lens,strict=True):
                    cap = body["max_tokens"]
                    tier, kind = label["tier"], label.get("kind","anchor")
                    total = plen + cap
                    if not rendered_chat.endswith(suffix):
                        counters["invalid_generation_suffix"] += 1
                    for group_key in (name, f"{name}/{tier}"):
                        for metric, value in (("input",plen),("expected_output",alen),
                            ("max_tokens",cap),("input_plus_max_tokens",total)):
                            hist[group_key][metric][value] += 1
                    if alen >= cap:
                        counters["expected_output_at_or_above_max_tokens"] += 1
                    if alen > cap:
                        counters[f"{name}_expected_output_above_max_tokens"] += 1
                    if total > MAX_CONTEXT:
                        counters[f"{name}_context_overflow"] += 1
                        over_by_tier[f"{name}/{tier}"] += 1
                        over_by_kind[f"{name}/{kind}"] += 1
                    if len(largest) < 12 or total > largest[-1]["input_plus_max_tokens"]:
                        largest.append({"id":key,"tier":tier,"kind":kind,"input_tokens":plen,
                                        "max_tokens":cap,"input_plus_max_tokens":total})
                        largest.sort(key=lambda r:r["input_plus_max_tokens"],reverse=True)
                        del largest[12:]
            if counters[name] % (BATCH*16) < BATCH:
                save(output/"tokenizer-progress.json",{"unix":time.time(),"counts":counters})
    if counters["requests"]!=frozen["count"] or counters["warmup"]!=frozen["warmup_anchors"]:
        raise RuntimeError("Frozen dataset or anchor count mismatch")
    checks = {"contexts_fit_8192":counters["requests_context_overflow"]+counters["warmup_context_overflow"]==0,
              "chat_templates_render":counters["template_failures"]==0,
              "closed_empty_think_generation_prompt":counters["invalid_generation_suffix"]==0,
              "archived_model_matches_served_alias":counters["model_alias"]==0,
              "no_model_incompatible_kwargs":counters["qwen_only_kwargs"]==0,
              "json_fallback_has_no_tools":counters["unexpected_tools"]==0}
    result = {**frozen,"tokenizer_model_dir":str(model),"served_model_name":ALIAS,"max_model_len":MAX_CONTEXT,
              "source_frozen_token_basis":frozen["token_basis"],
              "token_basis":"DeepSeek-R1-Distill-Qwen-32B fast tokenizer, campaign chat template with closed empty think generation prompt, no duplicate special tokens. Output lengths are frozen expected answers.",
              "model_tokenizer_sha256":sha256(model/"tokenizer.json"),
              "model_tokenizer_config_sha256":sha256(model/"tokenizer_config.json"),
              "model_chat_template_sha256":sha256(template_path),
              "token_distributions":{group:{name:describe(v) for name,v in data.items()} for group,data in hist.items()},
              "tokenizer_validation":{"passed":all(checks.values()),"checks":checks,"counts":counters,
              "overflow_by_tier":over_by_tier,"overflow_by_kind":over_by_kind,"largest_records":largest,
              "template_failures":template_failures,"payload_policy_examples":policy_examples,"payload_fields":types_seen}}
    save(output/"workload-manifest.json",result)
    save(output/"tokenizer-progress.json",{"unix":time.time(),"counts":counters,"complete":True,"passed":all(checks.values())})
    print(json.dumps(result["tokenizer_validation"],ensure_ascii=False),flush=True)
    return 0 if all(checks.values()) else 3

if __name__=="__main__":
    raise SystemExit(main())
