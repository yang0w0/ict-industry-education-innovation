"""Compare model answers and read committed anchor transcripts from benchmark Redis."""
from base64 import b64decode
from collections import defaultdict
from hashlib import sha256
import json
import subprocess


CHINESE_PUNCTUATION = frozenset("。，、；：？！")
SAME_PUNCTUATION = frozenset(frozenset(pair) for pair in ("，,", "；;", "：:", "？?", "！!"))


def one_punctuation_difference(answer, expected):
    """Recognize a single display punctuation edit with every other codepoint equal."""
    if not answer or not expected or answer == expected or abs(len(answer) - len(expected)) > 1:
        return None
    index = next((i for i, (a, b) in enumerate(zip(answer, expected)) if a != b),
                 min(len(answer), len(expected)))
    drop_answer = int(len(answer) >= len(expected))
    drop_expected = int(len(expected) >= len(answer))
    a = answer[index:index + drop_answer]
    e = expected[index:index + drop_expected]
    if answer[index + drop_answer:] != expected[index + drop_expected:]:
        return None
    if a and e:
        display = frozenset((a, e)) in SAME_PUNCTUATION or {a, e} <= set("。，；")
        if not display:
            return None
    elif (a or e) not in CHINESE_PUNCTUATION:
        return None
    before, after = expected[max(0, index - 1):index], expected[index + drop_expected:index + drop_expected + 1]
    if before.isdecimal() and after.isdecimal():
        return None
    return {"position_1_indexed": index + 1, "expected": e, "actual": a}


def compare(answer, expected, *, hot=False, structured=False):
    strict = bool(expected) and answer == expected
    difference = None
    if hot:
        facts = len(answer) >= 10 and any(ch.isalnum() for ch in answer) and "秒" in answer
    elif structured:
        try:
            facts = json.loads(answer) == json.loads(expected)
        except (TypeError, ValueError):
            facts = False
    else:
        difference = one_punctuation_difference(answer, expected)
        facts = strict or difference is not None
    return facts, strict, difference


def completion_text(payload):
    choices = payload["choices"]
    if len(choices) != 1 or choices[0].get("finish_reason") != "stop":
        raise ValueError("Stored anchor is not a single completed choice")
    return choices[0]["message"]["content"]


def user_question(body):
    return next(msg["content"].strip() for msg in reversed(body["messages"]) if msg["role"] == "user")


def committed_anchors(redis_port, entries):
    """Tie each frozen anchor to its actual persisted Redis text in the isolated run."""
    import native

    runner = [str(native.REDIS / "bin/redis-cli"), "-h", "127.0.0.1", "-p", str(redis_port), "--raw"]
    wanted = {user_question(body): (key, text) for key, (body, text) in entries.items()}
    if len(wanted) != len(entries):
        raise RuntimeError("Anchor lookup questions are ambiguous")
    keys = subprocess.check_output(
        [*runner, "--scan", "--pattern", "routecache:sem-v*:doc:*"], timeout=10
    ).decode("utf-8").splitlines()
    by_question = defaultdict(list)
    for key in sorted(set(keys)):
        value = subprocess.check_output([*runner, "HGET", key, "payload"], timeout=4).strip()
        if not value:
            continue
        data = json.loads(value)
        question = data.get("question")
        if question not in wanted:
            continue
        text = completion_text(json.loads(b64decode(data["value"], validate=True)))
        if not isinstance(text, str):
            raise ValueError("Stored anchor transcript must be text")
        by_question[question].append({"redis_key": key, "text": text,
                                      "text_sha256": sha256(text.encode("utf-8")).hexdigest()})
    verified = {}
    for question, (key, answer) in wanted.items():
        records = by_question[question]
        if len(records) != 1 or records[0]["text"] != answer:
            raise RuntimeError(f"Unverified Redis anchor {key}: {len(records)} stored records, expected exact origin text")
        verified[key] = records[0]
    return verified
