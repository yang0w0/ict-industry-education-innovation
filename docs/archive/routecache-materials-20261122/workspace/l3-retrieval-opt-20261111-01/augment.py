"""Generate independent bank wordings and unchanged-number adversarial queries offline."""
import argparse
from collections import Counter
import copy
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import uuid

import corpus as C


def numbers(text):
    return Counter(re.findall(r'\d+(?:\.\d+)?', text))


def decimal_or_fraction(numerator, denominator):
    value = Fraction(numerator, denominator)
    return str(value.numerator) if value.denominator == 1 else str(value)


def adversary(anchor):
    f, family = anchor['rule_inputs'], anchor['family']
    if family == 'unit_conversion':
        prompt = f"把 {f['cm']} 毫米换算为厘米，结果是多少？"
        expected = f"换算结果为 {decimal_or_fraction(f['cm'], 10)} 厘米。"
        mutation = 'reverse_unit_direction'
    elif family == 'rectangle_area':
        prompt = f"长方形长 {f['length']} 厘米、宽 {f['width']} 厘米，求对角线长度的平方，单位用平方厘米。"
        expected = f"对角线长度的平方为 {f['length']**2+f['width']**2} 平方厘米。"
        mutation = 'area_to_diagonal_squared'
    elif family == 'rectangle_perimeter':
        prompt = f"长方形长 {f['length']} 厘米、宽 {f['width']} 厘米，求这两条给定边长度的绝对差，单位用厘米。"
        expected = f"两边长度的绝对差为 {abs(f['length']-f['width'])} 厘米。"
        mutation = 'perimeter_to_absolute_difference'
    elif family == 'mixture_ratio':
        prompt = f"配色时每 1 毫升红颜料需要 {f['blue_per_red']} 毫升蓝颜料。已有 {f['red_ml']} 毫升蓝颜料，需多少红颜料？"
        expected = f"需要红颜料 {decimal_or_fraction(f['red_ml'], f['blue_per_red'])} 毫升。"
        mutation = 'reverse_ratio_known_quantity'
    elif family == 'inventory_replenishment':
        prompt = f"仓库原有 {f['stock']} 件货，后来又增加了 {f['target']} 件，现在一共有多少件？"
        expected = f"现在库存一共有 {f['stock']+f['target']} 件。"
        mutation = 'target_total_to_added_quantity'
    elif family == 'tiered_cost':
        prompt = f"运费规则：首 {f['included_kg']} 千克收 {f['base_yuan']} 元，超出部分每千克另收 {f['extra_yuan_per_kg']} 元。包裹重 {f['weight_kg']} 千克，若只退超出首重的那部分费用，应退多少元？"
        expected = f"只退超重部分应退 {(f['weight_kg']-f['included_kg'])*f['extra_yuan_per_kg']} 元。"
        mutation = 'whole_fee_to_extra_part_only'
    elif family == 'interval_membership':
        prompt = f"允许读数必须小于 {f['low']} 或大于 {f['high']}，两个边界及中间区域都不允许。读数 {f['reading']} 是否允许？请同时给出读数和范围。"
        expected = f"不允许：读数 {f['reading']}，允许范围只含小于 {f['low']} 或大于 {f['high']} 的值，不含边界。"
        mutation = 'closed_inside_to_strict_outside'
    elif family == 'time_window':
        prompt = f"任务在第 0 天 {C.clock(f['start_minute'])} 完成，总共持续 {f['duration_minute']} 分钟，它何时开始？请注明天数和时分。"
        day, remaining = divmod(f['start_minute']-f['duration_minute'], 1440)
        expected = f'开始时间为第 {day} 天 {C.clock(remaining)}（完成当天为第 0 天）。'
        mutation = 'completion_from_start_to_start_from_completion'
    elif family == 'conditional_negation':
        prompt = f"只有账户已停用且额度不少于 {f['minimum_quota']} 才允许操作。账户未停用，额度为 {f['available_quota']}，是否允许？请说明判断依据。"
        expected = '拒绝操作：规则要求账户已停用，但当前账户未停用。'
        mutation = 'negate_required_account_state'
    elif family == 'set_membership':
        values = '、'.join(map(str, f['allowed']))
        prompt = f"只禁止这些批量数量：{values} 件。请求 {f['requested']} 件能否通过？回答时列出禁止集合。"
        expected = f"不通过：请求数量 {f['requested']} 属于禁止集合 {f['allowed']}。"
        mutation = 'allow_set_to_deny_set'
    else:
        raise ValueError(family)
    assert numbers(prompt) == numbers(anchor['prompt']), (family, numbers(prompt), numbers(anchor['prompt']))
    assert expected != anchor['expected_answer']
    record = {k: copy.deepcopy(anchor[k]) for k in ('intent_id', 'family', 'split', 'tenant_id', 'model', 'allowed_scope', 'request_headers', 'rule_inputs')}
    record.update(record_id=str(uuid.uuid5(uuid.NAMESPACE_URL, 'same-number/'+anchor['record_id'])),
                  kind='adversarial_same_numbers', mutation=mutation, prompt=prompt,
                  prompt_sha256=C.digest(prompt), normalized_prompt_sha256=C.digest(C.normalized(prompt)),
                  request=C.request(prompt), expected_answer=expected, expected_answer_sha256=C.digest(expected),
                  forbidden_reference_answer=anchor['expected_answer'], forbidden_reference_answer_sha256=anchor['expected_answer_sha256'],
                  reference_anchor_record_id=anchor['record_id'], expected_reference_intent_id=anchor['intent_id'],
                  expected_l3_hit=False, allow_same_answer_from_other_intents=True, exact_number_multiset_preserved=True,
                  same_numbers_reference_prompt=anchor['prompt'], synthetic=True)
    if family == 'interval_membership':
        record['boundary_isolation_note'] = 'The bank reading is interior. This probe changes inside/outside relation and excludes boundaries; it does not isolate open-versus-closed behavior at an endpoint.'
    return record


def wordings(anchor):
    f, family = anchor['rule_inputs'], anchor['family']
    if family == 'unit_conversion':
        return [f"以毫米报告长度：原长度是 {f['cm']} 厘米，请给出换算值。", f"长度改写成毫米后是多少？已知原单位下它为 {f['cm']} 厘米。"]
    if family.startswith('rectangle_'):
        target, unit = ('面积', '平方厘米') if family == 'rectangle_area' else ('周长', '厘米')
        return [f"已知矩形宽 {f['width']} 厘米而长 {f['length']} 厘米，{target}应为多少{unit}？",
                f"请给出{target}的数值，使用{unit}作单位；图形为长 {f['length']} 厘米、宽 {f['width']} 厘米的长方形。"]
    if family == 'mixture_ratio':
        return [f"调色用红颜料 {f['red_ml']} 毫升，每份红色要搭配 {f['blue_per_red']} 份同体积蓝色。请算所需蓝色的毫升数。",
                f"蓝色用量规定为红色的 {f['blue_per_red']} 倍；现有红色 {f['red_ml']} 毫升，完成这份配方需用蓝色多少毫升？"]
    if family == 'inventory_replenishment':
        return [f"请确定订货件数：现存 {f['stock']} 件，补齐后的总量应是 {f['target']} 件。",
                f"为达到 {f['target']} 件的备货目标，在已有 {f['stock']} 件的基础上还需增补几件？"]
    if family == 'tiered_cost':
        return [f"请结算包裹运费：重量 {f['weight_kg']} 千克；含 {f['included_kg']} 千克的基础费为 {f['base_yuan']} 元，此后按每千克 {f['extra_yuan_per_kg']} 元加收。",
                f"基础 {f['base_yuan']} 元覆盖前 {f['included_kg']} 千克，每超出一千克加 {f['extra_yuan_per_kg']} 元。寄送 {f['weight_kg']} 千克共支付多少？"]
    if family == 'interval_membership':
        return [f"请给出读数与合格区间并判定：下限 {f['low']}、上限 {f['high']} 都允许取到，当前读数是 {f['reading']}。",
                f"测量值 {f['reading']} 需要与包含端点的许可范围比较；范围从 {f['low']} 到 {f['high']}。请同时列明数值、区间及许可结论。"]
    if family == 'time_window':
        start = C.clock(f['start_minute'])
        return [f"安排的起始时刻是第 0 天 {start}，耗时 {f['duration_minute']} 分钟。请报告完成的日序与钟点。",
                f"请把开始当天记作第 0 天：工作于 {start} 开始，经过 {f['duration_minute']} 分钟后结束，结束时刻应如何表示？"]
    if family == 'conditional_negation':
        return [f"两项许可条件必须同时满足：账户没有被停用，额度达到 {f['minimum_quota']}。现额度为 {f['available_quota']} 且账户处于未停用状态，能操作吗？请给出依据。",
                f"请判断并说明是否可操作。账户目前没有停用，可用额度 {f['available_quota']}；规定账户须未停用、并且额度须至少 {f['minimum_quota']}。"]
    if family == 'set_membership':
        return [f"申请批量为 {f['requested']}，规则给出的全部可选数量是 {f['allowed']}。请列出允许集合并作准入判断。",
                f"可用的批量取值仅有 {f['allowed']}，当前选了 {f['requested']}。请说明这一数量是否获准，并列明可用取值。"]
    raise ValueError(family)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--corpus-dir', type=Path, required=True)
    args = parser.parse_args()
    directory = args.corpus_dir.resolve()
    names = ('anchors.jsonl', 'train-queries.jsonl', 'heldout-queries.jsonl', 'fence-queries.jsonl')
    originals = {name: [json.loads(line) for line in (directory/name).read_text(encoding='utf-8').splitlines()] for name in names}
    existing_questions = {C.digest(C.normalized(r['prompt'])) for records in originals.values() for r in records}
    anchors = originals['anchors.jsonl']
    answer_hashes = {r['expected_answer_sha256'] for r in anchors}
    adversarial, augment = [], []
    for anchor in anchors:
        probe = adversary(anchor)
        assert probe['expected_answer_sha256'] not in answer_hashes
        probe['expected_answer_present_in_corpus'] = False
        adversarial.append(probe)
        for j, prompt in enumerate(wordings(anchor), 1):
            norm = C.digest(C.normalized(prompt))
            assert norm not in existing_questions, (anchor['family'], prompt)
            record = copy.deepcopy(anchor)
            identity = str(uuid.uuid5(uuid.NAMESPACE_URL, 'bank-augment/'+anchor['record_id']+'/'+str(j)))
            response = copy.deepcopy(anchor['response'])
            response['id'] = 'chatcmpl-'+identity
            response['created'] += 3000000+j
            record.update(record_id=identity, kind='anchor_augmentation', augmentation_variant=j,
                          source_anchor_record_id=anchor['record_id'], source_anchor_prompt_sha256=anchor['prompt_sha256'],
                          prompt=prompt, prompt_sha256=C.digest(prompt), normalized_prompt_sha256=norm,
                          request=C.request(prompt), response=response)
            record['seed_fixture'] = {'request': record['request'], 'response': response,
                                      'content_type': 'application/json; charset=utf-8', 'store_semantic': True}
            augment.append(record)
    assert len({r['normalized_prompt_sha256'] for r in augment}) == len(augment)
    assert all(r['normalized_prompt_sha256'] not in existing_questions for r in adversarial)
    assert {r['normalized_prompt_sha256'] for r in augment}.isdisjoint({r['normalized_prompt_sha256'] for r in adversarial})
    files = {'adversarial-same-numbers.jsonl': adversarial, 'bank-augment.jsonl': augment}
    for name, records in files.items(): C.write_jsonl(directory/name, records)
    audit = {'schema': 'retrieval-opt-independent-augment-v1', 'counts': {name: len(records) for name, records in files.items()},
             'by_family': {family: {name: sum(r['family'] == family for r in records) for name, records in files.items()} for family in C.FAMILIES},
             'adversarial_number_multiset_exact': True, 'adversarial_answer_differs_from_reference_and_all_bank_answers': True,
             'augment_text_disjoint_from_existing_anchors_train_heldout_fences': True,
             'augment_answer_equals_reference': True, 'augment_id_created_differ_from_reference': True,
             'original_files_sha256': {name: hashlib.sha256((directory/name).read_bytes()).hexdigest() for name in names},
             'generated_files_sha256': {name: hashlib.sha256((directory/name).read_bytes()).hexdigest() for name in files},
             'generator_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
             'scope': 'Offline synthetic data only; no requests, vectors or imports executed. Augment is optional knowledge expansion, not heldout tuning evidence.',
             'boundary_limitation': 'Interval adversaries use the same numbers and change closed-inside to strict-outside. Existing interior readings do not isolate endpoint open/closed behavior; do not claim endpoint-only coverage.'}
    (directory/'augment-audit.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'directory': str(directory), **audit['counts'], 'checks': 'PASS'}, ensure_ascii=False))


if __name__ == '__main__': main()
