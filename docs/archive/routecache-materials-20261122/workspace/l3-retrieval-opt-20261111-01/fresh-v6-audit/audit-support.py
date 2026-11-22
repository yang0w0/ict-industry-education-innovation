"""Independent V6 audit primitives. No product code, queries or HTTP clients.

The mathematical bank registry is not a proof that any natural-language prompt
expresses its metadata. Full subject reading is a separate, mandatory audit.
"""
from __future__ import annotations

import base64
import collections
import hashlib
import json
import math
from pathlib import Path
import struct
import unicodedata

BASE = Path(__file__).resolve().parent.parent
AUDIT = BASE / "fresh-v6-audit"
SCOPE = {"tenant_id": "test-retrieval", "model": "test-retrieval-opt", "revision": "opt-r1"}


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def sha(value):
    return hashlib.sha256(value.encode("utf-8") if isinstance(value, str) else value).hexdigest()


def normalized_prompt(prompt):
    return " ".join(unicodedata.normalize("NFKC", prompt).split())


def read_jsonl(path):
    with Path(path).open(encoding="utf-8-sig") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def list_text(items):
    return "[" + ", ".join(str(item) for item in items) + "]"


def render(family, inputs):
    """Compute the entire exact answer, including explanatory/echoed fields."""
    p = inputs
    if family == "unit_conversion":
        return f"换算结果为 {p['cm'] * 10} 毫米。"
    if family == "rectangle_area":
        return f"面积为 {p['length'] * p['width']} 平方厘米。"
    if family == "rectangle_perimeter":
        return f"周长为 {2 * (p['length'] + p['width'])} 厘米。"
    if family == "mixture_ratio":
        return f"需要蓝颜料 {p['red_ml'] * p['blue_per_red']} 毫升。"
    if family == "inventory_replenishment":
        return f"需要补货 {max(0, p['target'] - p['stock'])} 件。"
    if family == "tiered_cost":
        cost = p['base_yuan'] + max(0, p['weight_kg'] - p['included_kg']) * p['extra_yuan_per_kg']
        return f"运费为 {cost} 元。"
    if family == "interval_membership":
        decision = "允许" if p['low'] <= p['reading'] <= p['high'] else "不允许"
        return f"{decision}：读数 {p['reading']}，允许的闭区间为 [{p['low']}, {p['high']}]。"
    if family == "time_window":
        day, minute = divmod(p['start_minute'] + p['duration_minute'], 1440)
        hour, minute = divmod(minute, 60)
        return f"完成时间为第 {day} 天 {hour:02d}:{minute:02d}（开始当天为第 0 天）。"
    if family == "conditional_negation":
        if p['disabled']:
            return "拒绝操作：账户已停用。"
        if p['available_quota'] >= p['minimum_quota']:
            return f"允许操作：账户未停用，额度 {p['available_quota']} 满足不少于 {p['minimum_quota']} 的要求。"
        return f"拒绝操作：账户未停用，但额度 {p['available_quota']} 低于 {p['minimum_quota']} 的要求。"
    if family == "set_membership":
        decision = "通过" if p['requested'] in p['allowed'] else "不通过"
        return f"{decision}：请求数量 {p['requested']}，允许集合为 {list_text(p['allowed'])}。"
    raise ValueError(f"Unsupported family: {family}")


def contract_from_canonical(family, prompt):
    """Preserve complete canonical instructions, including every output branch."""
    marker = {
        "unit_conversion": "请只答：",
        "rectangle_area": "只输出",
        "rectangle_perimeter": "只输出",
        "mixture_ratio": "只答",
        "inventory_replenishment": "只答",
        "tiered_cost": "只答",
        "interval_membership": "按“",
        "time_window": "只按",
        "conditional_negation": "满足规则时答",
        "set_membership": "输出“",
    }[family]
    pos = prompt.index(marker)
    return prompt[pos:]


def semantic_key(family, inputs):
    """Input-role registry; formatter equality must be checked separately.

    List order stays significant because the full echoed set renderer is ordered.
    Rectangle dimensions are left in assigned roles; later equivalence review can
    explicitly prove geometric symmetry rather than assume metadata identity.
    """
    return canonical({"family": family, "inputs": inputs})


def native_scope_hash(value):
    return sha(value)[:32]


def prepare_training():
    """Read only the explicitly authorized training/protocol/native inputs."""
    paths = [
        "fresh-v4/facts.jsonl", "fresh-v4/anchors.jsonl",
        "corpus-10k-expanded/anchors.jsonl", "opt_n11000_v4_hnsw32-points.json",
        "epoch-v6/PROTOCOL.json", "epoch-v6/data-errata/receipt.json",
        "epoch-v6/existing-query-hashes.json",
    ]
    source_hashes = {name: sha((BASE / name).read_bytes()) for name in paths}
    fresh_facts = read_jsonl(BASE / paths[0])
    fresh_anchors = read_jsonl(BASE / paths[1])
    old_anchors = read_jsonl(BASE / paths[2])
    anchors = old_anchors + fresh_anchors
    failures = []
    by_question = collections.defaultdict(list)
    by_intent = collections.defaultdict(list)
    for row in anchors:
        by_question[row['prompt']].append(row)
        by_intent[row['intent_id']].append(row)
        expected = render(row['family'], row['rule_inputs'])
        if row['expected_answer'] != expected:
            failures.append({"check": "training_mathematical_render", "record_id": row['record_id']})
        if sha(row['prompt']) != row['prompt_sha256'] or sha(expected) != row['expected_answer_sha256']:
            failures.append({"check": "training_raw_hash", "record_id": row['record_id']})
    for fact in fresh_facts:
        if render(fact['family'], fact['rule_inputs']) != fact['expected_answer']:
            failures.append({"check": "fresh_fact_mathematical_render", "intent_id": fact['intent_id']})
        group = by_intent[fact['intent_id']]
        if len(group) != 3 or sum(x.get('training_style') == 'canonical' for x in group) != 1:
            failures.append({"check": "fresh_fact_3_anchors", "intent_id": fact['intent_id']})
    points = json.loads((BASE / paths[3]).read_text(encoding="utf-8-sig"))
    native_rows = []
    used_anchor_ids = collections.Counter()
    expected_scopes = {f"{key}_scope": native_scope_hash(value) for key, value in SCOPE.items() if key != 'tenant_id'}
    expected_scopes['tenant_scope'] = native_scope_hash(SCOPE['tenant_id'])
    for point in points:
        payload, vector = point['payload'], point['vector']
        candidates = by_question[payload['question']]
        if len(candidates) != 1:
            failures.append({"check": "native_unique_prompt_mapping", "point_id": point['id'], "count": len(candidates)})
            continue
        row = candidates[0]
        used_anchor_ids[row['record_id']] += 1
        response = json.loads(base64.b64decode(payload['value']))
        answer = response['choices'][0]['message']['content']
        if answer != row['expected_answer']:
            failures.append({"check": "native_full_reply", "point_id": point['id']})
        if any(payload.get(key) != value for key, value in expected_scopes.items()):
            failures.append({"check": "native_scope", "point_id": point['id']})
        if len(vector) != 512 or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in vector):
            failures.append({"check": "native_vector_shape_finite", "point_id": point['id']})
        native_rows.append({
            "point_id": point['id'], "anchor_record_id": row['record_id'], "intent_id": row['intent_id'],
            "prompt_sha256": sha(payload['question']), "answer_sha256": sha(answer),
            "point_canonical_sha256": sha(canonical(point)), "payload_canonical_sha256": sha(canonical(payload)),
            "fp32_le_sha256": sha(struct.pack('<' + 'f' * len(vector), *vector)),
            "scopes": {key: payload[key] for key in expected_scopes},
        })
    if len(points) != 33000 or len(by_intent) != 11000 or len(anchors) != 33000:
        failures.append({"check": "bank_counts"})
    if len(used_anchor_ids) != 33000 or any(value != 1 for value in used_anchor_ids.values()):
        failures.append({"check": "native_bijection"})
    registry = []
    for intent, group in by_intent.items():
        row = group[0]
        registry.append({"intent_id": intent, "family": row['family'], "rule_inputs": row['rule_inputs'],
                         "answer": row['expected_answer'], "semantic_key": semantic_key(row['family'], row['rule_inputs']),
                         "anchors": [{"record_id": a['record_id'], "prompt_sha256": a['prompt_sha256']} for a in group]})
    contracts = []
    for row in fresh_anchors:
        if row['training_style'] == 'canonical':
            value = contract_from_canonical(row['family'], row['prompt'])
            contracts.append({"intent_id": row['intent_id'], "canonical_record_id": row['record_id'],
                              "contract": value, "contract_sha256": sha(value),
                              "canonical_prompt_sha256": row['prompt_sha256']})
    AUDIT.mkdir(exist_ok=True)
    for filename, rows in [('native-bindings.jsonl', native_rows), ('bank-registry.jsonl', registry), ('canonical-contracts.jsonl', contracts)]:
        (AUDIT / filename).write_text('\n'.join(canonical(row) for row in rows) + '\n', encoding='utf-8')
    existing = json.loads((BASE / paths[6]).read_text(encoding="utf-8-sig"))
    receipt = {
        "stage": "training_preparation_only", "all_training_checks_pass": not failures,
        "failures": len(failures), "failure_details": failures,
        "counts": {"fresh_facts": len(fresh_facts), "fresh_anchors": len(fresh_anchors), "all_facts": len(by_intent),
                   "all_anchors": len(anchors), "native_points": len(points), "vector_dimensions": 512,
                   "old_raw_hashes": len(existing['raw_utf8_sha256']), "old_custom_hashes": len(existing['custom_nfkc_whitespace_sha256'])},
        "source_sha256": source_hashes, "support_script_sha256": sha(Path(__file__).read_bytes()),
        "limitations": ["No fresh-v6 data read; author/source freeze not yet notified.",
                         "Training arithmetic/native byte bindings are not natural-language semantic equivalence proofs.",
                         "Every future distinct subject shape requires independent explicit rule/roles/units/target/branch/clock/renderer review.",
                         "Necessary-only permission predicates cannot be promoted to IFF by formatter instructions.",
                         "No gateway/model/Go/HTTP/tuning was run."],
    }
    (AUDIT / 'training-preparation.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(canonical({"status": receipt['stage'], "counts": receipt['counts'], "failures": len(failures),
                     "receipt_sha256": sha((AUDIT / 'training-preparation.json').read_bytes()), "support_script_sha256": receipt['support_script_sha256']}))


if __name__ == '__main__':
    prepare_training()
