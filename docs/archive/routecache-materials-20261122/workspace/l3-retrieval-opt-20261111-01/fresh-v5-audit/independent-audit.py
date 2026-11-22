"""Independent data audit. Deliberately does not import the author or product code."""
import base64
import collections
import hashlib
import json
import pathlib
import re
import sys
import unicodedata
from datetime import datetime, timezone
from decimal import Decimal

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / 'fresh-v5'
AUDIT = ROOT / 'fresh-v5-audit'
EXPECTED_SCOPE = {'tenant_id': 'test-retrieval', 'model': 'test-retrieval-opt',
                  'model_revision': 'opt-r1', 'knowledge_revision': 'opt-corpus-v1'}
COUNTS = collections.Counter()
FAILURES = []
UNKNOWN = []


def sha(value):
    if isinstance(value, str):
        value = value.encode('utf-8')
    return hashlib.sha256(value).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def normalized(value):
    return ' '.join(unicodedata.normalize('NFKC', value).split())


def load(name):
    return json.loads((ROOT / name).read_text('utf-8-sig'))


def rows(name):
    return [json.loads(x) for x in (ROOT / name).read_text('utf-8-sig').splitlines() if x.strip()]


def check(condition, name, record=None):
    COUNTS[name] += 1
    if not condition:
        FAILURES.append({'check': name, 'record_id': (record or {}).get('record_id')})
    return condition


def answer(family, d):
    """Independently recompute the full answer, including conditional branches."""
    if family == 'unit_conversion':
        return f"换算结果为 {d['cm'] * 10} 毫米。"
    if family == 'rectangle_area':
        return f"面积为 {d['length'] * d['width']} 平方厘米。"
    if family == 'rectangle_perimeter':
        return f"周长为 {(d['length'] + d['width']) * 2} 厘米。"
    if family == 'mixture_ratio':
        return f"需要蓝颜料 {d['red_ml'] * d['blue_per_red']} 毫升。"
    if family == 'inventory_replenishment':
        return f"需要补货 {max(0, d['target'] - d['stock'])} 件。"
    if family == 'tiered_cost':
        amount = d['base_yuan'] + max(0, d['weight_kg'] - d['included_kg']) * d['extra_yuan_per_kg']
        return f'运费为 {amount} 元。'
    if family == 'interval_membership':
        status = '允许' if d['low'] <= d['reading'] <= d['high'] else '不允许'
        return f"{status}：读数 {d['reading']}，允许的闭区间为 [{d['low']}, {d['high']}]。"
    if family == 'time_window':
        total = d['start_minute'] + d['duration_minute']
        day, minute = divmod(total, 1440)
        hour, minute = divmod(minute, 60)
        return f'完成时间为第 {day} 天 {hour:02}:{minute:02}（开始当天为第 0 天）。'
    if family == 'conditional_negation':
        if d['disabled']:
            return '拒绝操作：账户已停用。'
        if d['available_quota'] >= d['minimum_quota']:
            return f"允许操作：账户未停用，额度 {d['available_quota']} 满足不少于 {d['minimum_quota']} 的要求。"
        return f"拒绝操作：账户未停用，但额度 {d['available_quota']} 低于 {d['minimum_quota']} 的要求。"
    if family == 'set_membership':
        status = '通过' if d['requested'] in d['allowed'] else '不通过'
        values = ', '.join(map(str, d['allowed']))
        return f"{status}：请求数量 {d['requested']}，允许集合为 [{values}]。"
    if family == 'millimetres_to_centimetres':
        number = format(Decimal(d['mm']) / Decimal(10), 'f')
        if '.' in number:
            number = number.rstrip('0').rstrip('.')
        return f'换算结果为 {number} 厘米。'
    if family == 'rectangle_boundary_length':
        return f"边界总长为 {2 * (d['length'] + d['width'])} 厘米。"
    if family == 'rectangle_internal_area':
        return f"占地面积为 {d['length'] * d['width']} 平方厘米。"
    if family == 'sum_red_blue_volumes':
        return f"颜料总体积为 {d['red_ml'] * (1 + d['blue_per_red'])} 毫升。"
    if family == 'inventory_after_arrival':
        return f"到货后库存为 {d['stock'] + d['arrival']} 件。"
    if family == 'whole_weight_surcharge_above_threshold':
        amount = d['base_yuan'] + (d['weight_kg'] * d['extra_yuan_per_kg'] if d['weight_kg'] > d['included_kg'] else 0)
        return f'本次应付 {amount} 元。'
    if family == 'forbid_closed_interval':
        status = '拦截' if d['low'] <= d['reading'] <= d['high'] else '放行'
        return f"{status}：读数 {d['reading']}，禁用闭区间为 [{d['low']}, {d['high']}]。"
    if family == 'time_window_duration_seconds':
        day, second = divmod(d['start_minute'] * 60 + d['duration_second'], 86400)
        hour, second = divmod(second, 3600)
        minute, second = divmod(second, 60)
        return f'结束于第 {day} 天 {hour:02}:{minute:02}:{second:02}（起算日为第 0 天）。'
    if family == 'allow_if_active_or_sufficient_quota':
        status = '允许' if not d['disabled'] or d['available_quota'] >= d['minimum_quota'] else '拒绝'
        return f'核验结果：{status}。'
    if family == 'blacklist_membership':
        status = '拦截' if d['requested'] in d['denied'] else '放行'
        values = ', '.join(map(str, d['denied']))
        return f"{status}：请求数量 {d['requested']}，拒绝集合为 [{values}]。"
    raise ValueError(f'Unhandled independent answer rule {family}')


def expected_contract(rule, d):
    fixed = {
        'unit_conversion': '请只答：换算结果为 N 毫米。',
        'rectangle_area': '只输出“面积为 N 平方厘米。”',
        'rectangle_perimeter': '只输出“周长为 N 厘米。”',
        'mixture_ratio': '只答“需要蓝颜料 N 毫升。”',
        'inventory_replenishment': '只答“需要补货 N 件。”',
        'tiered_cost': '只答“运费为 N 元。”',
        'time_window': '只按“完成时间为第 D 天 HH:MM（开始当天为第 0 天）。”回复。',
        'millimetres_to_centimetres': '请只答：换算结果为 N 厘米。',
        'rectangle_boundary_length': '只输出“边界总长为 N 厘米。”',
        'rectangle_internal_area': '只输出“占地面积为 N 平方厘米。”',
        'sum_red_blue_volumes': '只答“颜料总体积为 N 毫升。”',
        'inventory_after_arrival': '只答“到货后库存为 N 件。”',
        'whole_weight_surcharge_above_threshold': '只答“本次应付 N 元。”',
        'time_window_duration_seconds': '只按“结束于第 D 天 HH:MM:SS（起算日为第 0 天）。”回复。',
        'allow_if_active_or_sufficient_quota': '允许时只答“核验结果：允许。”；拒绝时只答“核验结果：拒绝。”'
    }
    if rule in fixed:
        return fixed[rule]
    if rule == 'interval_membership':
        return f"按“允许：读数 {d['reading']}，允许的闭区间为 [{d['low']}, {d['high']}]。”或将开头换成“不允许”回复。"
    if rule == 'conditional_negation':
        q, m = d['available_quota'], d['minimum_quota']
        return f'满足规则时答“允许操作：账户未停用，额度 {q} 满足不少于 {m} 的要求。”；已停用时答“拒绝操作：账户已停用。”；其余情况答“拒绝操作：账户未停用，但额度 {q} 低于 {m} 的要求。”'
    if rule == 'set_membership':
        values = ', '.join(map(str, d['allowed']))
        return f"输出“通过：请求数量 {d['requested']}，允许集合为 [{values}]。”；若不通过，将开头写成“不通过”。"
    if rule == 'forbid_closed_interval':
        return f"按“放行：读数 {d['reading']}，禁用闭区间为 [{d['low']}, {d['high']}]。”作答；若拦截，将开头换成“拦截”。"
    if rule == 'blacklist_membership':
        values = ', '.join(map(str, d['denied']))
        return f"输出“拦截：请求数量 {d['requested']}，拒绝集合为 [{values}]。”；若放行，将开头改为“放行”。"
    raise ValueError(rule)


def independently_read_canonical_subject(family, d):
    """Full training subjects read from allowed anchors, independently role-bound."""
    if family == 'unit_conversion':
        return f"把 {d['cm']} 厘米换成毫米。"
    if family in {'rectangle_area','rectangle_perimeter'}:
        target = '面积' if family == 'rectangle_area' else '周长'
        return f"一个矩形的长是 {d['length']} 厘米、宽是 {d['width']} 厘米，{target}是多少？"
    if family == 'mixture_ratio':
        return f"调色规则规定蓝颜料体积是红颜料的 {d['blue_per_red']} 倍。红颜料用了 {d['red_ml']} 毫升，需要多少蓝颜料？"
    if family == 'inventory_replenishment':
        return f"仓库现有 {d['stock']} 件商品，补货后要达到 {d['target']} 件，需要补进几件？"
    if family == 'tiered_cost':
        return f"寄件运费规则是：不超过 {d['included_kg']} 千克收 {d['base_yuan']} 元，超出部分每千克加 {d['extra_yuan_per_kg']} 元。包裹重 {d['weight_kg']} 千克，运费多少？"
    if family == 'interval_membership':
        return f"读数处于闭区间 [{d['low']}, {d['high']}] 时才允许，而且该区间内都允许。当前读数为 {d['reading']}，是否允许？"
    if family == 'time_window':
        hour, minute = divmod(d['start_minute'],60)
        return f"任务在第 0 天 {hour:02}:{minute:02} 开始，连续进行 {d['duration_minute']} 分钟后完成。求完成时刻，"
    if family == 'conditional_negation':
        state='已停用' if d['disabled'] else '未停用'
        return f"操作允许当且仅当账户未停用并且可用额度不少于 {d['minimum_quota']}。当前账户{state}，可用额度 {d['available_quota']}。请给出判断。"
    if family == 'set_membership':
        values=', '.join(map(str,d['allowed']))
        return f"请求数量属于集合 [{values}] 当且仅当审核通过。此次请求数量为 {d['requested']}，请判断。"
    raise ValueError(family)


def validate_subject(row, shapes):
    tail = expected_contract(row['answer_rule'], row['rule_inputs'])
    check(row['output_contract'] == tail, 'independent_complete_output_instruction', row)
    check(sha(tail) == row['output_contract_sha256'], 'output_contract_sha256', row)
    if not check(row['prompt'].endswith(tail), 'prompt_complete_contract_tail_binding', row):
        return
    body = row['prompt'][:-len(tail)]
    shape = re.sub(r'\d+', '#', body)
    reviewed = shapes.get((row['answer_rule'], shape))
    if not check(reviewed is not None, 'full_subject_manually_reviewed_shape', row):
        return
    check(reviewed['family'] == row['family'], 'subject_family_and_target', row)
    d = row['rule_inputs']
    def value(role):
        if isinstance(role, int):
            return role
        if role == 'hour':
            return d['start_minute'] // 60
        if role == 'minute':
            return d['start_minute'] % 60
        if '.' in role:
            field, index = role.split('.')
            return d[field][int(index)]
        return d[role]
    check([int(x) for x in re.findall(r'\d+', body)] == [value(r) for r in reviewed['numeric_roles']], 'all_subject_numeric_roles_units_endpoints_time_zero', row)
    if reviewed['disabled'] is not None:
        check(reviewed['disabled'] is d['disabled'], 'subject_actual_account_state', row)
    check(answer(row['answer_rule'], d) == row['expected_answer'], 'independent_full_math_and_branch_rendering', row)


CONTRACT_MARKERS = {
    'unit_conversion': '请只答：',
    'rectangle_area': '只输出',
    'rectangle_perimeter': '只输出',
    'mixture_ratio': '只答',
    'inventory_replenishment': '只答',
    'tiered_cost': '只答',
    'interval_membership': '按“',
    'time_window': '只按',
    'conditional_negation': '满足规则时答',
    'set_membership': '输出“',
}


def contract(anchor):
    return anchor['prompt'][anchor['prompt'].index(CONTRACT_MARKERS[anchor['family']]):]


def inputs_key(row):
    d = dict(row['rule_inputs'])
    if row['family'] in {'rectangle_area', 'rectangle_perimeter'}:
        d['length'], d['width'] = sorted((d['length'], d['width']))
    if row['family'] == 'set_membership':
        d['allowed'] = sorted(set(d['allowed']))
    return canonical({'family': row['family'], 'rule_inputs': d})


def audit_bank():
    anchors = rows('fresh-v4/anchors.jsonl') + rows('corpus-10k-expanded/anchors.jsonl')
    bank = collections.defaultdict(list)
    by_prompt = {}
    for row in anchors:
        bank[row['intent_id']].append(row)
        by_prompt[row['prompt']] = row
        check(answer(row['family'], row['rule_inputs']) == row['expected_answer'], 'bank_full_mathematical_gt', row)
        check(sha(row['expected_answer']) == row['expected_answer_sha256'], 'bank_answer_sha256', row)
        check(row['response']['choices'][0]['message']['content'] == row['expected_answer'], 'bank_response_gt_binding', row)
    check(len(anchors) == 33000, 'bank_anchor_count')
    check(len(bank) == 11000, 'bank_fact_count')
    check(all(len(v) == 3 for v in bank.values()), 'bank_three_anchors_per_fact')
    check(all(len({inputs_key(r) for r in v}) == 1 for v in bank.values()), 'bank_intent_inputs_consistency')
    check(all(len({r['expected_answer'] for r in v}) == 1 for v in bank.values()), 'bank_intent_response_consistency')
    native_path = ROOT / 'opt_n11000_v4_hnsw32-points.json'
    frozen = load('epoch-v5/SOURCE-FROZEN.json')
    check(sha(native_path.read_bytes()) == frozen['native_export_sha256'], 'native_export_frozen_hash')
    native = load('opt_n11000_v4_hnsw32-points.json')
    seen = collections.Counter()
    for point in native:
        payload = point['payload']
        row = by_prompt.get(payload['question'])
        response = json.loads(base64.b64decode(payload['value']))
        check(row is not None, 'native_question_is_training_anchor')
        check(row is not None and row['response'] == response, 'native_complete_response_and_intent_binding', row)
        if row:
            seen[row['record_id']] += 1
    check(len(native) == 33000, 'native_count')
    check(len(seen) == len(anchors) and all(v == 1 for v in seen.values()), 'native_one_to_one_anchor_coverage')
    del native
    return bank


def audit_frozen():
    frozen = load('epoch-v5/SOURCE-FROZEN.json')
    lock = load('epoch-v5/PARAMETERS-LOCK.json')
    check(frozen['source_frozen'] is True and frozen['future_holdout_generated'] == 0 and frozen['future_query_contents_parsed'] == 0, 'source_frozen_before_questions')
    check(lock['parameters_final'] is True and lock['future_generation_state'] == 'NOT_GENERATED' and lock['future_query_contents_parsed_by_optimizer'] == 0, 'parameters_locked_before_questions')
    check(datetime.fromisoformat(frozen['at_utc']) <= datetime.fromisoformat(lock['at_utc']), 'source_then_parameters_lock_time')
    check(sha(pathlib.Path(frozen['binary']).read_bytes()) == frozen['binary_sha256'], 'current_frozen_binary_hash')
    check(sha(pathlib.Path(frozen['source_inventory']).read_bytes()) == frozen['source_inventory_sha256'], 'current_frozen_source_inventory_hash')
    check(lock['input_sha256'][str(ROOT / 'epoch-v5/SOURCE-FROZEN.json')] == sha((ROOT / 'epoch-v5/SOURCE-FROZEN.json').read_bytes()), 'parent_lock_binds_source_frozen')
    return frozen, lock


def validate_common(row):
    prompt = row['prompt']
    check(sha(prompt) == row['prompt_sha256'], 'prompt_sha256', row)
    check(sha(row['expected_answer']) == row['expected_answer_sha256'], 'expected_answer_sha256', row)
    check(sha(canonical(row['request'])) == row['request_body_sha256'], 'canonical_request_body_sha256', row)
    check(row['request']['messages'] == [{'role': 'user', 'content': prompt}], 'request_prompt_binding', row)
    check(row['request']['model'] == row['model'], 'request_model_binding', row)
    check(row['request_headers']['X-Tenant-Id'] == row['tenant_id'], 'request_tenant_binding', row)
    check(all(k in row for k in ['record_id', 'intent_id', 'expected_l3_hit', 'request']), 'required_fields', row)
    check(isinstance(row['expected_l3_hit'], bool), 'expected_l3_hit_type', row)
    check('\ufffd' not in prompt and not any(unicodedata.category(c) in {'Cs', 'Cc'} for c in prompt), 'renderable_unicode', row)
    check(not re.search(r'\{[^{}]*\}|\b(?:TODO|undefined|None|NaN)\b', prompt), 'no_unrendered_placeholders', row)
    check(row['query_sha256'] == sha(prompt), 'query_sha256', row)
    check(row['custom_nfkc_whitespace_prompt_sha256'] == sha(normalized(prompt)), 'custom_nfkc_whitespace_sha256', row)
    check(row['allowed_scope'] == {'tenant_id':row['tenant_id'],'model':row['model']}, 'allowed_scope_request_binding', row)
    check(row['scope'] == {'tenant_id':row['tenant_id'],'model':row['model'],'model_revision':row['required_runtime_model_revision'],'knowledge_revision':row['required_runtime_knowledge_revision']}, 'complete_scope_binding', row)
    check(row['request_path'] == '/v1/chat/completions' and row['expected_http_status'] == 200, 'complete_request_path_and_http_contract', row)
    check(row['request']['max_tokens'] == 128 and row['request']['temperature'] == 0 and row['request']['stream'] is True, 'fixed_request_options', row)
    check(row['id'] == row['record_id'], 'record_id_alias', row)
    check(not re.search(r'\b(?:N|D|HH|MM|SS|None|NaN|undefined)\b',row['expected_answer']) and '\ufffd' not in row['expected_answer'], 'full_answer_rendered_no_placeholders', row)


def validate_proof(proof, expected_rows, frozen_hash, positive):
    check(proof['schema_version'] == 1, 'proof_schema')
    check(proof['scope'] == EXPECTED_SCOPE, 'proof_top_complete_scope')
    check(proof['source_freeze_receipt_sha256'] == frozen_hash, 'proof_source_lock_hash')
    records = proof['records']
    by_id = {r['record_id']:r for r in expected_rows}
    check(len(records) == len(expected_rows) and set(r['record_id'] for r in records) == set(by_id), 'proof_exact_record_coverage')
    for pr in records:
        row = by_id.get(pr['record_id'])
        if not check(row is not None, 'proof_record_belongs_to_split'):
            continue
        check(pr['query_sha256'] == sha(row['prompt']) and pr['expected_answer_sha256'] == sha(row['expected_answer']), 'proof_query_and_gt_hash_binding', row)
        check(pr['scope'] == EXPECTED_SCOPE, 'proof_record_complete_scope', row)
        check(pr['target_unit_output_contract'] == expected_contract(row['answer_rule'],row['rule_inputs']), 'proof_complete_target_and_output_contract', row)
        obj = {'answer_rule':row['answer_rule'],'rule_inputs':row['rule_inputs'],'target_unit_output_contract':expected_contract(row['answer_rule'],row['rule_inputs'])}
        check(pr['complete_rule_and_inputs_sha256'] == sha(canonical(obj)), 'proof_independent_complete_rule_inputs_hash', row)
        check(pr['proof_status'] == row['proof_status'] == ('proven' if positive else 'not_equivalent'), 'proof_status_matches_independent_verdict', row)
        check(pr['equivalent_bank_intent_ids'] == row['equivalent_bank_intent_ids'] == ([row['source_bank_intent_id']] if positive else []), 'proof_exact_equivalent_bank_ids', row)
        if positive:
            check(pr['source_anchor_record_id'] == row['source_anchor_record_id'], 'proof_source_anchor_identity', row)
            check(pr['output_contract_sha256'] == row['output_contract_sha256'], 'proof_output_contract_hash', row)


def validate_manifest(frozen, lock):
    manifest = load('fresh-v5/reserve-manifest.json')
    frozen_hash = sha((ROOT/'epoch-v5/SOURCE-FROZEN.json').read_bytes())
    lock_hash = sha((ROOT/'epoch-v5/PARAMETERS-LOCK.json').read_bytes())
    check(manifest['source_frozen_sha256'] == frozen_hash and manifest['parameters_lock_sha256'] == lock_hash, 'generation_parent_lock_hashes')
    start = datetime.fromisoformat(manifest['generated_started_at_utc'])
    end = datetime.fromisoformat(manifest['generated_completed_at_utc'])
    check(datetime.fromisoformat(frozen['at_utc']) <= datetime.fromisoformat(lock['at_utc']) < start <= end <= datetime.now(timezone.utc), 'source_lock_then_parent_lock_then_generation_time')
    check(manifest['parameter_lock_at_utc'] == lock['at_utc'] and manifest['generated_after_parameter_lock'] is True, 'generation_parameter_lock_time_binding')
    allowed = {'epoch-v5/SOURCE-FROZEN.json','epoch-v5/PARAMETERS-LOCK.json','fresh-v4/facts.jsonl','fresh-v4/anchors.jsonl','corpus-10k-expanded/anchors.jsonl','epoch-v5/existing-query-hashes.json'}
    check(set(manifest['allowed_inputs']) == allowed and set(manifest['input_sha256']) == allowed, 'author_allowed_inputs_exact')
    for filename,digest in manifest['input_sha256'].items():
        check(sha((ROOT/filename).read_bytes()) == digest, 'generation_input_hash')
    for filename,info in manifest['files'].items():
        path = OUT/filename
        check(sha(path.read_bytes()) == info['sha256'], 'author_output_manifest_hash')
        check(path.stat().st_mtime > datetime.fromisoformat(lock['at_utc']).timestamp(), 'output_files_after_parameter_lock')
    return manifest, frozen_hash


def main():
    frozen, lock = audit_frozen()
    manifest, frozen_hash = validate_manifest(frozen,lock)
    bank = audit_bank()
    heldout = rows('fresh-v5/heldout-queries.jsonl')
    adversarial = rows('fresh-v5/adversarial-same-numbers.jsonl')
    fences = rows('fresh-v5/fence-queries.jsonl')
    positive = [r for r in heldout if r['kind']=='positive']
    new = [r for r in heldout if r['kind']=='unseen_fact']
    all_rows = heldout+adversarial+fences
    primary = heldout+adversarial
    check(len(heldout)==3000 and len(positive)==2000 and len(new)==1000,'heldout_counts')
    check(len(adversarial)==1000 and all(r['kind']=='hard_negative' for r in adversarial),'adversarial_count_and_kind')
    check(len(fences)==150 and all(r['kind']=='fence' for r in fences),'fence_count_and_kind')
    check(len({r['record_id'] for r in all_rows})==4150,'globally_unique_record_ids')
    for collection in [positive,new,adversarial]:
        check(collections.Counter(r['family'] for r in collection)=={f:len(collection)//10 for f in CONTRACT_MARKERS},'all_ten_families_balanced')
    shape_rows=load('fresh-v5-audit/reviewed-subject-shapes.json')
    shapes={(r['answer_rule'],r['subject_shape']):r for r in shape_rows}
    check(len(shape_rows)==len(shapes)==121,'manually_reviewed_subject_shapes')
    for row in all_rows:
        validate_common(row)
        validate_subject(row,shapes)
        check(row['expected_l3_hit'] is (row['kind']=='positive'),'fixed_l3_expected_by_kind',row)
        check(row['allow_same_answer_from_other_intents'] is False,'no_answer_only_whitelisting',row)
    old=load('epoch-v5/existing-query-hashes.json')
    check(sha((ROOT/'epoch-v5/existing-query-hashes.json').read_bytes())=='ca6e7252ed7bda578a27245c3454511dcff67557aa2acbb2f838e63ce7a0129f','old_hashonly_inventory_authoritative_sha256')
    raw_old=set(old['raw_utf8_sha256']); normalized_old=set(old['custom_nfkc_whitespace_sha256'])
    check(len(raw_old)==len(normalized_old)==55000,'old_hashonly_inventory_counts')
    for row in all_rows:
        check(sha(row['prompt']) not in raw_old,'no_old_query_raw_intersection',row)
        check(sha(normalized(row['prompt'])) not in normalized_old,'no_old_query_custom_nfkc_intersection',row)
    check(len({r['prompt'] for r in primary})==4000,'primary_raw_unique')
    check(len({normalized(r['prompt']) for r in primary})==4000,'primary_custom_nfkc_unique')
    check(len({(canonical(r['scope']),r['prompt']) for r in all_rows})==4150,'all_raw_scope_request_unique')
    check(len({(canonical(r['scope']),normalized(r['prompt'])) for r in all_rows})==4150,'all_custom_nfkc_scope_request_unique')
    canonical_bank={iid:next((a for a in anchors if a.get('training_style')=='canonical'),anchors[0]) for iid,anchors in bank.items()}
    fresh_ids={r['intent_id'] for r in rows('fresh-v4/facts.jsonl')}
    positive_per_fact=collections.Counter(r['source_bank_intent_id'] for r in positive)
    check(set(positive_per_fact)==fresh_ids and all(v==2 for v in positive_per_fact.values()),'two_positive_per_all_thousand_fresh_facts')
    for row in positive:
        source=canonical_bank[row['source_bank_intent_id']]
        check(row['scope']==EXPECTED_SCOPE,'positive_complete_scope',row)
        check(row['intent_id']==row['expected_reference_intent_id']==source['intent_id'],'positive_complete_intent_identity',row)
        check(row['source_anchor_record_id']==source['record_id'] and row['source_anchor_prompt_sha256']==sha(source['prompt']),'positive_anchor_provenance',row)
        check(row['family']==source['family'] and row['answer_rule']==source['answer_rule'] and row['rule_inputs']==source['rule_inputs'],'positive_full_task_equals_training_fact',row)
        check(row['output_contract']==contract(source),'positive_verbatim_complete_training_output_instruction',row)
        check(source['prompt']==independently_read_canonical_subject(source['family'],source['rule_inputs'])+expected_contract(source['answer_rule'],source['rule_inputs']),'positive_native_training_complete_subject_semantics',row)
        check(row['expected_answer']==source['expected_answer'],'positive_full_response_equals_native_bank_response',row)
    bank_keys={inputs_key(a) for a in canonical_bank.values()}
    newkeys=[inputs_key(r) for r in new]
    check(len(set(newkeys))==1000,'new_complete_semantic_inputs_unique')
    for row in new:
        check(inputs_key(row) not in bank_keys,'new_full_inputs_disjoint_from_all_11000_facts',row)
        check(row['intent_id'] not in bank and row['scope']==EXPECTED_SCOPE,'new_intent_absent_and_same_scope',row)
        check(row['proof_status']=='not_equivalent' and row['equivalent_bank_intent_ids']==[] and row['expected_reference_intent_id'] is None,'new_no_equivalence_whitelist',row)
    newfacts=rows('fresh-v5/new-facts.jsonl')
    check(len(newfacts)==1000 and {r['intent_id'] for r in newfacts}=={r['intent_id'] for r in new},'new_fact_metadata_count_and_identity')
    newbyid={r['intent_id']:r for r in new}
    for fact in newfacts:
        row=newbyid[fact['intent_id']]
        check(all(fact[k]==row[k] for k in ['family','answer_rule','rule_inputs','expected_answer']),'new_metadata_complete_task_gt_binding',row)
    bank_answers={a['expected_answer'] for a in canonical_bank.values()}
    negative_rules={'unit_conversion':'millimetres_to_centimetres','rectangle_area':'rectangle_boundary_length','rectangle_perimeter':'rectangle_internal_area','mixture_ratio':'sum_red_blue_volumes','inventory_replenishment':'inventory_after_arrival','tiered_cost':'whole_weight_surcharge_above_threshold','interval_membership':'forbid_closed_interval','time_window':'time_window_duration_seconds','conditional_negation':'allow_if_active_or_sufficient_quota','set_membership':'blacklist_membership'}
    negative_per_fact=collections.Counter(r['source_bank_intent_id'] for r in adversarial)
    check(set(negative_per_fact)==fresh_ids and all(v==1 for v in negative_per_fact.values()),'one_adversarial_per_thousand_facts')
    for row in adversarial:
        source=canonical_bank[row['source_bank_intent_id']]
        transformed=dict(source['rule_inputs'])
        rename={'unit_conversion':('cm','mm'),'inventory_replenishment':('target','arrival'),'time_window':('duration_minute','duration_second'),'set_membership':('allowed','denied')}.get(row['family'])
        if rename:
            transformed[rename[1]]=transformed.pop(rename[0])
        check(row['source_rule_inputs']==source['rule_inputs'] and row['rule_inputs']==transformed,'adversarial_same_numbers_exact_transformed_roles',row)
        check(row['answer_rule']==negative_rules[row['family']] and row['scope']==EXPECTED_SCOPE,'adversarial_independently_changed_target_or_policy',row)
        check(row['expected_answer'] not in bank_answers,'adversarial_no_complete_bank_response_valid_for_fixed_contract',row)
        check(row['proof_status']=='not_equivalent' and row['equivalent_bank_intent_ids']==[] and row['expected_reference_intent_id'] is None,'adversarial_not_equivalent_never_whitelisted',row)
    validate_proof(load('fresh-v5/semantic-proof.json'),adversarial,frozen_hash,False)
    validate_proof(load('fresh-v5/positive-equivalence-proof.json'),positive,frozen_hash,True)
    check(collections.Counter(r['fence_dimension'] for r in fences)=={'tenant':50,'model':50,'revision':50},'fence_fifty_per_dimension')
    positives_by_id={r['record_id']:r for r in positive}
    for row in fences:
        source=positives_by_id.get(row['source_positive_record_id'])
        if not check(source is not None,'fence_source_positive_exists',row):
            continue
        check(all(row[k]==source[k] for k in ['prompt','family','answer_rule','rule_inputs','output_contract','expected_answer','intent_id','source_bank_intent_id']),'fence_identical_complete_task_and_output_contract',row)
        scope=dict(EXPECTED_SCOPE)
        dimension=row['fence_dimension']
        field={'tenant':'tenant_id','model':'model','revision':'model_revision'}[dimension]
        scope[field]={'tenant':'test-retrieval-other','model':'test-retrieval-other','revision':'opt-r2'}[dimension]
        check(row['scope']==scope and row['source_bank_scope']==EXPECTED_SCOPE,'fence_exactly_one_effective_scope_dimension_changed',row)
        cfg=row['required_gateway_configuration']
        check(cfg=={'authorized_models':[scope['model']],'authorized_tenants':[scope['tenant_id']],'model_revision':scope['model_revision'],'knowledge_revision':scope['knowledge_revision']},'fence_authorized_runtime_configuration_binding',row)
        check(row['required_runtime_model_revision']==('opt-r2' if dimension=='revision' else 'opt-r1'),'fence_revision_opt_r2_transport',row)
        check(row['proof_status']=='not_equivalent' and row['equivalent_bank_intent_ids']==[] and row['expected_reference_intent_id'] is None,'fence_scope_prevents_whitelist',row)
    flags={
        'full_subject_semantics_audited': True,'complete_output_contracts_audited': True,
        'all_full_ground_truth_rendering_audited': True,'new_inputs_disjoint_all_11000_audited': True,
        'adversarial_full_equivalence_and_no_whitelisting_audited': True,
        'all_scope_fences_audited': True,'raw_and_custom_nfkc_dedup_audited': True,
        'native_question_response_intent_binding_audited': True,'source_parent_lock_and_generation_time_audited': True}
    if FAILURES or UNKNOWN:
        flags={k:False for k in flags}
    receipt={'schema_version':1,'audit_scope':'Independent static evaluation-data audit only; runtime gateway behavior excluded.',
        'at_utc':datetime.now(timezone.utc).isoformat(),'all_checks_pass':not FAILURES and not UNKNOWN,
        'failures':len(FAILURES),'unknown_count':len(UNKNOWN),'unknown':UNKNOWN,'failure_records':FAILURES,
        'counts':{'heldout':len(heldout),'positive':len(positive),'new':len(new),'adversarial':len(adversarial),
                  'fences':len(fences),'bank_facts':len(bank),'native_points':33000,'manually_reviewed_subject_shapes':len(shapes),
                  'adversarial_proven':sum(r['proof_status']=='proven' for r in adversarial)},
        'checks':dict(sorted(COUNTS.items())), 'check_assertions':sum(COUNTS.values()),**flags,
        'runtime_gateway_status':'NOT_RUN; static fence validity is audited, runtime enforcement is not claimed.',
        'runtime_calls':0,'product_source_reads':0,'author_algorithm_reads':0,'old_heldout_or_adversarial_text_reads':0,
        'data_manifest_sha256':sha((OUT/'reserve-manifest.json').read_bytes()),
        'audit_script_sha256':sha(pathlib.Path(__file__).read_bytes()),
        'reviewed_shapes_sha256':sha((AUDIT/'reviewed-subject-shapes.json').read_bytes())}
    (AUDIT/'receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n','utf-8')
    expected={'all_checks_pass':True,'failures':0,'unknown_count':0,**{k:True for k in flags}}
    audit_manifest={'checks':[{'file':'fresh-v5-audit/receipt.json','sha256':sha((AUDIT/'receipt.json').read_bytes()),'expected':expected}]}
    (OUT/'audit-manifest.json').write_text(json.dumps(audit_manifest,ensure_ascii=False,indent=2)+'\n','utf-8')
    digests={str(p.relative_to(ROOT)).replace('\\','/'):sha(p.read_bytes()) for p in [pathlib.Path(__file__),AUDIT/'capture_reviewed_shapes.py',AUDIT/'reviewed-subject-shapes.json',AUDIT/'receipt.json',OUT/'audit-manifest.json']}
    (AUDIT/'sha256.json').write_text(json.dumps(digests,indent=2)+'\n','utf-8')
    print(json.dumps({k:receipt[k] for k in ['all_checks_pass','failures','unknown_count','counts','check_assertions']},ensure_ascii=False))
    if FAILURES:
        print(json.dumps(FAILURES[:12],ensure_ascii=False))
    return 0 if receipt['all_checks_pass'] else 1


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
