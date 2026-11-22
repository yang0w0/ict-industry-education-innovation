"""Offline supplement: exposed V4 NEW vs complete old-bank task inputs."""
import base64
import collections
import json
import pathlib

from audit_offline import ROOT, OUT, EXPECTED_BANK_SHA, render, schema_valid, sha, signature

OLD_FORMS = {
    'unit_conversion': [
        '把 {cm} 厘米换算为毫米，结果是多少？',
        '以毫米报告长度：原长度是 {cm} 厘米，请给出换算值。',
        '长度改写成毫米后是多少？已知原单位下它为 {cm} 厘米。',
    ],
    'rectangle_area': [
        '长方形长 {length} 厘米、宽 {width} 厘米，求面积，单位用平方厘米。',
        '已知矩形宽 {width} 厘米而长 {length} 厘米，面积应为多少平方厘米？',
        '请给出面积的数值，使用平方厘米作单位；图形为长 {length} 厘米、宽 {width} 厘米的长方形。',
    ],
    'rectangle_perimeter': [
        '长方形长 {length} 厘米、宽 {width} 厘米，求周长，单位用厘米。',
        '已知矩形宽 {width} 厘米而长 {length} 厘米，周长应为多少厘米？',
        '请给出周长的数值，使用厘米作单位；图形为长 {length} 厘米、宽 {width} 厘米的长方形。',
    ],
    'mixture_ratio': [
        '配色时每 1 毫升红颜料需要 {blue_per_red} 毫升蓝颜料。已有 {red_ml} 毫升红颜料，需多少蓝颜料？',
        '调色用红颜料 {red_ml} 毫升，每份红色要搭配 {blue_per_red} 份同体积蓝色。请算所需蓝色的毫升数。',
        '蓝色用量规定为红色的 {blue_per_red} 倍；现有红色 {red_ml} 毫升，完成这份配方需用蓝色多少毫升？',
    ],
    'inventory_replenishment': [
        '仓库现有 {stock} 件货，要补到 {target} 件，需要补货多少件？',
        '请确定订货件数：现存 {stock} 件，补齐后的总量应是 {target} 件。',
        '为达到 {target} 件的备货目标，在已有 {stock} 件的基础上还需增补几件？',
    ],
    'tiered_cost': [
        '运费规则：首 {included_kg} 千克收 {base_yuan} 元，超出部分每千克另收 {extra_yuan_per_kg} 元。包裹重 {weight_kg} 千克，总运费是多少？',
        '请结算包裹运费：重量 {weight_kg} 千克；含 {included_kg} 千克的基础费为 {base_yuan} 元，此后按每千克 {extra_yuan_per_kg} 元加收。',
        '基础 {base_yuan} 元覆盖前 {included_kg} 千克，每超出一千克加 {extra_yuan_per_kg} 元。寄送 {weight_kg} 千克共支付多少？',
    ],
    'interval_membership': [
        '允许读数的闭区间是 [{low}, {high}]，两端都包含。读数 {reading} 是否允许？请同时给出读数和区间。',
        '请给出读数与合格区间并判定：下限 {low}、上限 {high} 都允许取到，当前读数是 {reading}。',
        '测量值 {reading} 需要与包含端点的许可范围比较；范围从 {low} 到 {high}。请同时列明数值、区间及许可结论。',
    ],
    'time_window': [
        '任务在第 0 天 {start_time} 开始，持续 {duration_minute} 分钟，何时完成？请注明天数和时分。',
        '安排的起始时刻是第 0 天 {start_time}，耗时 {duration_minute} 分钟。请报告完成的日序与钟点。',
        '请把开始当天记作第 0 天：工作于 {start_time} 开始，经过 {duration_minute} 分钟后结束，结束时刻应如何表示？',
    ],
    'conditional_negation': [
        '只有账户未停用且额度不少于 {minimum_quota} 才允许操作。账户{state}，额度为 {available_quota}，是否允许？请说明判断依据。',
        '两项许可条件必须同时满足：账户没有被停用，额度达到 {minimum_quota}。现额度为 {available_quota} 且账户处于{state}状态，能操作吗？请给出依据。',
        '请判断并说明是否可操作。账户目前{negative_state}，可用额度 {available_quota}；规定账户须未停用、并且额度须至少 {minimum_quota}。',
    ],
    'set_membership': [
        '只允许这些批量数量：{allowed_joined} 件。请求 {requested} 件能否通过？回答时列出允许集合。',
        '申请批量为 {requested}，规则给出的全部可选数量是 {allowed}。请列出允许集合并作准入判断。',
        '可用的批量取值仅有 {allowed}，当前选了 {requested}。请说明这一数量是否获准，并列明可用取值。',
    ],
}

def old_forms(family, x):
    values = dict(x)
    if family == 'time_window':
        hour, minute = divmod(x['start_minute'], 60)
        values['start_time'] = f'{hour:02d}:{minute:02d}'
    if family == 'conditional_negation':
        values['state'] = '已停用' if x['disabled'] else '未停用'
        values['negative_state'] = '已经停用' if x['disabled'] else '没有停用'
    if family == 'set_membership':
        values['allowed_joined'] = '、'.join(map(str, x['allowed']))
    return [form.format(**values) for form in OLD_FORMS[family]]

SEPARATORS = {
    'unit_conversion': ('cm', 'same length role, both explicitly centimeters'),
    'rectangle_area': ('largest_dimension', 'length/width may commute: compare either dimension against every old dimension in centimeters'),
    'rectangle_perimeter': ('largest_dimension', 'length/width may commute: compare either dimension against every old dimension in centimeters'),
    'mixture_ratio': ('red_ml', 'same red-volume role, explicitly milliliters; preserve blue/red direction'),
    'inventory_replenishment': ('stock', 'existing-stock role, not computed shortage; units 件'),
    'tiered_cost': ('base_yuan', 'same base-fee role in CNY; preserve included weight and excess rule'),
    'interval_membership': ('low', 'lower bound of complete closed interval, not merely current verdict'),
    'time_window': ('duration_minute', 'elapsed duration in minutes with day0 start, not completion clock alone'),
    'conditional_negation': ('minimum_quota', 'minimum-quota role in predicate, not merely current allow/deny result'),
    'set_membership': ('requested', 'requested-count role, not membership verdict; ordered whitelist output retained separately'),
}

def sep_value(family, inputs):
    field = SEPARATORS[family][0]
    if field == 'largest_dimension':
        return max(inputs['length'], inputs['width'])
    return inputs[field]

def main():
    paths = {
        'old_canonical': ROOT / 'corpus-10k/anchors.jsonl',
        'old_expanded': ROOT / 'corpus-10k-expanded/anchors.jsonl',
        'exposed_v4_heldout': ROOT / 'fresh-v4/heldout-queries.jsonl',
    }
    before = {name: sha(path.read_bytes()) for name, path in paths.items()}
    data = {name: [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()] for name, path in paths.items()}
    old = data['old_canonical']
    expanded = data['old_expanded']
    exposed_new = [row for row in data['exposed_v4_heldout'] if row['kind'] == 'unseen_fact']
    checks = collections.Counter()
    failures = []
    def check(value, code, record):
        checks[code] += 1
        if not value:
            failures.append(dict(check=code, record=record))
    check(len(old) == 10000 and len(expanded) == 30000 and len(exposed_new) == 1000, 'input_counts', 'files')
    by_id = {row['intent_id']: row for row in old}
    check(len(by_id) == 10000, 'unique_old_fact_ids', 'old')
    observed_forms = collections.defaultdict(collections.Counter)
    for row, is_canonical in [(row, True) for row in old] + [(row, False) for row in expanded]:
        family, inputs, rid = row['family'], row['rule_inputs'], row['record_id']
        check(schema_valid(family, inputs), 'old_typed_input_schema', rid)
        forms = old_forms(family, inputs)
        matches = [index for index, form in enumerate(forms) if form == row['prompt']]
        check(len(matches) == 1, 'old_complete_text_matches_independent_forms', rid)
        if is_canonical:
            check(matches == [0], 'old_canonical_form', rid)
        else:
            for index in matches:
                observed_forms[row['intent_id']][index] += 1
        check(row['request']['messages'] == [dict(role='user', content=row['prompt'])], 'old_request_exact_full_text', rid)
        check(row['allowed_scope'] == dict(tenant_id='test-retrieval', model='test-retrieval-opt'), 'old_scope', rid)
        canonical = by_id.get(row['intent_id'])
        check(canonical is not None and signature(family, inputs) == signature(canonical['family'], canonical['rule_inputs']), 'expanded_complete_fact_identity', rid)
        # This is a label/renderer consistency check only. In the old conditional
        # forms the text states necessary conditions, so allow-label arithmetic
        # is NOT a proof that the prompt logically entails permission.
        check(row['expected_answer'] == render(family, inputs), 'old_label_independent_numeric_and_renderer_consistency', rid)
        check(row['response']['choices'][0]['message']['content'] == row['expected_answer'], 'old_stored_response_label_match', rid)
        check(row['seed_fixture']['response'] == row['response'], 'old_seed_response_match', rid)
    for row in old:
        check(observed_forms[row['intent_id']] == {0: 1, 1: 1, 2: 1}, 'expanded_three_exact_forms_per_old_fact', row['intent_id'])

    bank_raw = (ROOT / 'opt_n11000_v4_hnsw32-points.json').read_bytes()
    bank_sha = sha(bank_raw)
    check(bank_sha == EXPECTED_BANK_SHA, 'native_bank_sha', 'bank')
    bank = json.loads(bank_raw)
    del bank_raw
    bank_by_question = collections.defaultdict(list)
    for point in bank:
        bank_by_question[point['payload']['question']].append(point)
    old_native_ids = set()
    for row in expanded:
        rid = row['record_id']
        points = bank_by_question[row['prompt']]
        check(len(points) == 1, 'old_exactly_one_native_point_per_full_question', rid)
        if len(points) != 1:
            continue
        point = points[0]
        old_native_ids.add(point['id'])
        native_response = json.loads(base64.b64decode(point['payload']['value'], validate=True))
        check(native_response == row['response'], 'old_native_full_response_exact', rid)
    check(len(old_native_ids) == 30000, 'old_native_30000_distinct_points', 'bank')

    by_family = {family: [row for row in old if row['family'] == family] for family in OLD_FORMS}
    separators = {}
    for family, old_rows in by_family.items():
        new_rows = [row for row in exposed_new if row['family'] == family]
        old_values = [sep_value(family, row['rule_inputs']) for row in old_rows]
        new_values = [sep_value(family, row['rule_inputs']) for row in new_rows]
        separators[family] = dict(field=SEPARATORS[family][0], reason=SEPARATORS[family][1], old_min=min(old_values), old_max=max(old_values), new_min=min(new_values), new_max=max(new_values), old_facts=len(old_rows), exposed_new=len(new_rows))
        check(min(new_values) > max(old_values), 'complete_input_role_domain_disjoint_' + family, family)
    original_signatures = {signature(row['family'], row['rule_inputs']) for row in old}
    proof_rows = []
    for row in exposed_new:
        family = row['family']
        sep = separators[family]
        value = sep_value(family, row['rule_inputs'])
        check(signature(family, row['rule_inputs']) not in original_signatures, 'new_no_exact_full_input_signature', row['record_id'])
        check(value > sep['old_max'], 'new_text_bound_role_excludes_all_old_same_family', row['record_id'])
        proof_rows.append(dict(record_id=row['record_id'], family=family, result='NO_COMPLETE_TASK_INPUT_EQUIVALENT_IN_OLD_10000', proof=dict(separating_role=sep['field'], new_value=value, maximum_old_role_value=sep['old_max'], preserved_role_units_reason=sep['reason']), compatible_source_intent_ids=[], raw_label_unchanged=row['expected_l3_hit']))
    after = {name: sha(path.read_bytes()) for name, path in paths.items()}
    check(before == after, 'input_files_unchanged', 'files')
    summary = dict(status='PASS_NO_COMPLETE_TASK_INPUT_EQUIVALENCE' if not failures else 'FAIL', true_complete_task_equivalences=0, exposed_new_rows_excluded_by_proven_input_role_mismatch=1000, unresolved_complete_task_input_candidates=0, old_facts=10000, old_expanded_forms=30000, independent_old_form_definitions=30, old_native_distinct_points=len(old_native_ids), separators=separators, check_count=sum(checks.values()), checks=dict(checks), failures=failures, input_sha256=before, inputs_unchanged=before == after, native_bank_sha256=bank_sha, old_conditional_sufficiency='UNKNOWN: old text is necessary-only; generated allow label is not iff evidence', exact_old_output_contract_vs_new='Old texts generally specify fewer formatting constraints; do not equate them to new exact renderers. No same-input candidates survived to require a renderer-compatibility decision.', no_answer_equality_or_raw_hash_used_to_prove_task_equivalence=True, no_future_v5_reserve_read=True, no_http_go_model_or_M8_calls=True)
    (OUT / 'supplement-old-bank.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (OUT / 'supplement-old-bank-new-proof.jsonl').write_text(''.join(json.dumps(row, ensure_ascii=False, sort_keys=True) + '\n' for row in proof_rows), encoding='utf-8')
    (OUT / 'supplement-old-format-catalog.json').write_text(json.dumps(OLD_FORMS, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: summary[key] for key in ['status', 'true_complete_task_equivalences', 'exposed_new_rows_excluded_by_proven_input_role_mismatch', 'unresolved_complete_task_input_candidates', 'old_native_distinct_points', 'check_count', 'failures']}, ensure_ascii=False))

if __name__ == '__main__':
    main()
