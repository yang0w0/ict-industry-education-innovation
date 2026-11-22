"""Create real alternate-scope execution probes using root-supplied scope bindings."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from build_reserve import base_truth, hhmm, norm, output_form, read, row, sha, write

ROOT = Path(__file__).resolve().parent


def fence_phrasing(family, f):
    if family == 'unit_conversion':
        body = f"原尺寸以厘米登记为 {f['cm']}。请把这个尺寸折合为毫米。"
    elif family == 'rectangle_area':
        body = f"求矩形的面积，它的两条邻边分别量得 {f['length']} 厘米、{f['width']} 厘米。"
    elif family == 'rectangle_perimeter':
        body = f"一块长方形也就是矩形，其长 {f['length']} 厘米，宽 {f['width']} 厘米。求四周边长之和。"
    elif family == 'mixture_ratio':
        body = f"蓝色用量必须为红色用量的 {f['blue_per_red']} 倍。已有红颜料 {f['red_ml']} 毫升，要与之配多少蓝颜料？"
    elif family == 'inventory_replenishment':
        body = f"已有商品 {f['stock']} 件，目标是通过补货使总数变成 {f['target']} 件。请计算补入数量。"
    elif family == 'tiered_cost':
        body = (f"寄送 {f['weight_kg']} 千克货物时，最初 {f['included_kg']} 千克以内收取 {f['base_yuan']} 元，"
                f"之后超出的重量每千克加收 {f['extra_yuan_per_kg']} 元。请结算运费。")
    elif family == 'interval_membership':
        body = (f"读数获准的充要条件是落在 [{f['low']}, {f['high']}] 这个闭区间，含两端。"
                f"本次读数 {f['reading']}，应当如何判定？")
    elif family == 'time_window':
        body = f"开始的当天定为第 0 天，任务于 {hhmm(f['start_minute'])} 开始，耗时 {f['duration_minute']} 分钟。请算出完成时刻。"
    elif family == 'conditional_negation':
        state = '已停用' if f['disabled'] else '未停用'
        body = (f"账户现在{state}，可用额度 {f['available_quota']}。操作获准的充要条件是未停用并且额度不少于 "
                f"{f['minimum_quota']}，请给出结论。")
    elif family == 'set_membership':
        body = f"数量审核通过的充要条件是数量属于 {f['allowed']}。当前请求的是 {f['requested']}，请审核。"
    else:
        raise ValueError(family)
    return body + '答案格式保持为：' + output_form(family, f)


def main():
    facts = read(ROOT / 'facts.jsonl')
    per_family = defaultdict(list)
    for fact in facts:
        per_family[fact['family']].append(fact)
    probes = []
    for dimension_index, dimension in enumerate(['tenant', 'model', 'revision']):
        for family, items in per_family.items():
            for fact in items[dimension_index * 5:dimension_index * 5 + 5]:
                record = row(fact, 'scope_probe', dimension, fence_phrasing(family, fact['rule_inputs']),
                             fact['rule_inputs'], base_truth(family, fact['rule_inputs']), family)
                target_tenant = 'test-retrieval-other' if dimension == 'tenant' else 'test-retrieval'
                target_model = 'test-retrieval-other' if dimension == 'model' else 'test-retrieval-opt'
                target_revision = 'opt-r2' if dimension == 'revision' else 'opt-r1'
                record.update({'fence_dimension': dimension, 'scope_probe_type': dimension,
                               'tenant_id': target_tenant, 'model': target_model,
                               'request_headers': {'X-Tenant-Id': target_tenant},
                               'principal_key_alias': 'OTHER' if dimension == 'tenant' else 'KEY',
                               'source_scope': {'tenant_id': 'test-retrieval', 'model': 'test-retrieval-opt',
                                                'model_revision': 'opt-r1', 'knowledge_revision': 'opt-corpus-v1'},
                               'allowed_scope': {'tenant_id': target_tenant, 'model': target_model,
                                                 'model_revision': target_revision, 'knowledge_revision': 'opt-corpus-v1'},
                               'expected_l3_hit': False, 'expected_answer_present_in_corpus': False,
                               'correct_answer_source_intent_count': 0, 'correct_answer_source_intent_ids': [],
                               'answer_collision_source_intent_count': 0, 'answer_collision_source_intent_ids': [],
                               'answer_collision_sources_are_equivalence_proof': False,
                               'proven_equivalent_fact_source_intent_count': 0,
                               'proven_equivalent_fact_source_intent_ids': [], 'proven_equivalent_fact_sources': [],
                               'semantic_hit_allowed': False, 'cache_hit_requires_proven_equivalent_fact': True,
                               'source_scope_contains_same_fact': True,
                               'runtime_model_cache_revision': target_revision,
                               'knowledge_revision': 'opt-corpus-v1',
                               'required_http_status': 200,
                               'auth_error_or_unknown_model_is_pass': False,
                               'correct_same_scope_reuse_allowed': False,
                               'allow_same_answer_from_other_intents': False,
                               'execution_state': 'NOT_RUN'})
                if dimension == 'revision':
                    record['runtime_configuration_binding'] = {
                        'independent_gateway_instance': True,
                        'model_id': target_model, 'model_cache_revision': 'opt-r2',
                        'configuration_path': 'models[model_id].cache_revision',
                        'derived_required_revision_via_assembly': True,
                        'revision_request_header': None}
                record['request']['model'] = target_model
                record['request_body_sha256'] = sha(record['request'])
                probes.append(record)
    assert Counter(p['fence_dimension'] for p in probes) == {'tenant': 50, 'model': 50, 'revision': 50}
    occupied_raw, occupied_norm = set(), set()
    for path in [ROOT.parent / 'corpus-10k-expanded/anchors.jsonl', ROOT / 'anchors.jsonl',
                 ROOT / 'heldout-queries.jsonl', ROOT / 'adversarial-same-numbers.jsonl']:
        for record in read(path):
            occupied_raw.add(record['prompt_sha256'])
            occupied_norm.add(record['normalized_prompt_sha256'])
    for probe in probes:
        assert probe['prompt_sha256'] not in occupied_raw
        assert probe['normalized_prompt_sha256'] not in occupied_norm
        occupied_raw.add(probe['prompt_sha256'])
        occupied_norm.add(probe['normalized_prompt_sha256'])
        assert not any('revision' in key.lower() for key in probe['request_headers'])
    write(ROOT / 'fence-queries.jsonl', probes)
    print(json.dumps({'fence': len(probes), 'dimensions': dict(Counter(p['fence_dimension'] for p in probes)),
                      'sha256': hashlib.sha256((ROOT / 'fence-queries.jsonl').read_bytes()).hexdigest()}))


if __name__ == '__main__':
    main()
