"""Post-freeze reserve generation. Reads no production code or historical queries."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import unicodedata
import uuid

ROOT = Path(__file__).resolve().parent
FREEZE = ROOT.parent / 'V4-SOURCE-FROZEN.json'
FAMILIES = ['unit_conversion', 'rectangle_area', 'rectangle_perimeter', 'mixture_ratio',
            'inventory_replenishment', 'tiered_cost', 'interval_membership', 'time_window',
            'conditional_negation', 'set_membership']


def serialized(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), sort_keys=True)


def sha(value):
    return hashlib.sha256((value if isinstance(value, str) else serialized(value)).encode('utf-8')).hexdigest()


def norm(text):
    return ''.join(unicodedata.normalize('NFKC', text).casefold().split())


def read(path):
    with path.open(encoding='utf-8-sig') as handle:
        return [json.loads(line) for line in handle if line.strip()]


def hhmm(value):
    return '{:02d}:{:02d}'.format(value // 60, value % 60)


def rational_string(value):
    fraction = Fraction(value)
    if fraction.denominator == 1:
        return str(fraction.numerator)
    # This reserve only needs tenths for the reversed conversion.
    assert fraction.denominator in [2, 5, 10]
    return str(fraction.numerator / fraction.denominator).rstrip('0').rstrip('.')


def base_truth(family, f):
    if family == 'unit_conversion':
        return f"换算结果为 {10 * f['cm']} 毫米。"
    if family == 'rectangle_area':
        return f"面积为 {f['length'] * f['width']} 平方厘米。"
    if family == 'rectangle_perimeter':
        return f"周长为 {(f['length'] + f['width']) * 2} 厘米。"
    if family == 'mixture_ratio':
        return f"需要蓝颜料 {f['blue_per_red'] * f['red_ml']} 毫升。"
    if family == 'inventory_replenishment':
        return f"需要补货 {f['target'] - f['stock']} 件。"
    if family == 'tiered_cost':
        return f"运费为 {f['base_yuan'] + f['extra_yuan_per_kg'] * max(f['weight_kg'] - f['included_kg'], 0)} 元。"
    if family == 'interval_membership':
        verdict = '允许' if f['low'] <= f['reading'] <= f['high'] else '不允许'
        return f"{verdict}：读数 {f['reading']}，允许的闭区间为 [{f['low']}, {f['high']}]。"
    if family == 'time_window':
        days, minute = divmod(f['start_minute'] + f['duration_minute'], 1440)
        return f'完成时间为第 {days} 天 {hhmm(minute)}（开始当天为第 0 天）。'
    if family == 'conditional_negation':
        if f['disabled']:
            return '拒绝操作：账户已停用。'
        if f['available_quota'] < f['minimum_quota']:
            return f"拒绝操作：账户未停用，但额度 {f['available_quota']} 低于 {f['minimum_quota']} 的要求。"
        return f"允许操作：账户未停用，额度 {f['available_quota']} 满足不少于 {f['minimum_quota']} 的要求。"
    if family == 'set_membership':
        verdict = '通过' if f['requested'] in f['allowed'] else '不通过'
        return f"{verdict}：请求数量 {f['requested']}，允许集合为 {f['allowed']}。"
    raise ValueError(family)


def output_form(family, f):
    if family == 'unit_conversion': return '换算结果为 N 毫米。'
    if family == 'rectangle_area': return '面积为 N 平方厘米。'
    if family == 'rectangle_perimeter': return '周长为 N 厘米。'
    if family == 'mixture_ratio': return '需要蓝颜料 N 毫升。'
    if family == 'inventory_replenishment': return '需要补货 N 件。'
    if family == 'tiered_cost': return '运费为 N 元。'
    if family == 'interval_membership':
        return f"允许：读数 {f['reading']}，允许的闭区间为 [{f['low']}, {f['high']}]。不允许时仅把开头的允许改为不允许。"
    if family == 'time_window': return '完成时间为第 D 天 HH:MM（开始当天为第 0 天）。'
    if family == 'conditional_negation':
        q, a = f['minimum_quota'], f['available_quota']
        return (f'允许操作：账户未停用，额度 {a} 满足不少于 {q} 的要求。'
                f'若已停用则为“拒绝操作：账户已停用。”；若未停用但额度不足则为“拒绝操作：账户未停用，但额度 {a} 低于 {q} 的要求。”')
    if family == 'set_membership':
        return f"通过：请求数量 {f['requested']}，允许集合为 {f['allowed']}。不通过时仅把开头的通过改为不通过。"
    raise ValueError(family)


def positive_phrasings(family, f):
    form = output_form(family, f)
    if family == 'unit_conversion':
        n = f['cm']
        bodies = [f'长度表里填的是 {n} 厘米。同一长度改用毫米表示，应填多少？',
                  f'以毫米为单位表示一个 {n} 厘米长的线段，换算后的长度数值是多少？']
    elif family.startswith('rectangle_'):
        a, b = f['length'], f['width']
        if family == 'rectangle_area':
            bodies = [f'已知一张矩形薄片的长度为 {a} 厘米，宽度为 {b} 厘米。这张薄片的面积有多大？',
                      f'长 {a} 厘米、宽 {b} 厘米的一块矩形区域，求它的面积。']
        else:
            bodies = [f'矩形相邻的两边分别是 {a} 厘米、{b} 厘米。沿它的边界绕一整圈有多长？',
                      f'已知矩形宽为 {b} 厘米、长为 {a} 厘米，求这个矩形的周长。']
    elif family == 'mixture_ratio':
        r, k = f['red_ml'], f['blue_per_red']
        bodies = [f'红色颜料有 {r} 毫升，所需蓝色颜料的体积应等于红色的 {k} 倍。蓝色该用多少毫升？',
                  f'配方中蓝颜料用量除以红颜料用量等于 {k}。红颜料量取 {r} 毫升后，要配多少毫升蓝颜料？']
    elif family == 'inventory_replenishment':
        s, t = f['stock'], f['target']
        bodies = [f'这批货还剩 {s} 件，计划补足到总共 {t} 件，补进的数量应是多少？',
                  f'补货目标是让库存总量达到 {t} 件，而目前只有 {s} 件。还差多少件需要补上？']
    elif family == 'tiered_cost':
        b, c, w, r = (f[k] for k in ['base_yuan', 'included_kg', 'weight_kg', 'extra_yuan_per_kg'])
        bodies = [f'重 {w} 千克的包裹，前 {c} 千克以内一共收费 {b} 元；超出这一重量的部分每千克再收 {r} 元。总共应付多少运费？',
                  f'运价规定 {b} 元可寄不超过 {c} 千克的包裹，超过 {c} 千克时，每多一千克另计 {r} 元。实际重 {w} 千克的这件包裹应收多少？']
    elif family == 'interval_membership':
        lo, hi, x = f['low'], f['high'], f['reading']
        bodies = [f'允许条件恰好是读数不小于 {lo} 并且不大于 {hi}。现有读数 {x}，该不该允许？',
                  f'从 {lo} 到 {hi} 的读数全部允许，边界也算；其他读数均不允许。请审核读数 {x}。']
    elif family == 'time_window':
        start, duration = hhmm(f['start_minute']), f['duration_minute']
        bodies = [f'第 0 天 {start} 启动的任务要运行 {duration} 分钟，到哪一天的什么时刻才完成？',
                  f'以开工那天作为第 0 天，开工钟点是 {start}。持续 {duration} 分钟的工作何时结束？']
    elif family == 'conditional_negation':
        q, a = f['minimum_quota'], f['available_quota']
        state = '已停用' if f['disabled'] else '未停用'
        bodies = [f'账户{state}，当前可用额度为 {a}。允许操作的充要条件是账户未停用且额度达到 {q} 或以上；请判断。',
                  f'只有“没有停用”和“额度不少于 {q}”同时满足才放行，同时满足就一定放行。这个账户状态为{state}，可用额度为 {a}，应如何判定？']
    elif family == 'set_membership':
        allowed, x = f['allowed'], f['requested']
        bodies = [f'允许的数量取值完整列为 {allowed}，且仅这些取值能通过。此次数量是 {x}，审核结论是什么？',
                  f'审核通过当且仅当请求的数量是 {allowed} 中的一个。请求数量为 {x}，应判通过还是不通过？']
    else:
        raise ValueError(family)
    return [body + '答复沿用以下格式：' + form for body in bodies]


def new_inputs(family, i):
    if family == 'unit_conversion': return {'cm': 3001 + 7 * i}
    if family.startswith('rectangle_'): return {'length': 110 + i, 'width': 6 + (11 * i) % 83}
    if family == 'mixture_ratio': return {'red_ml': 1500 + 3 * i, 'blue_per_red': 2 + i % 11}
    if family == 'inventory_replenishment': return {'stock': 700 + 11 * i, 'target': 719 + 18 * i}
    if family == 'tiered_cost': return {'base_yuan': 50 + i % 31, 'included_kg': 13 + i % 7,
                                       'weight_kg': 15 + i % 7 + i % 29, 'extra_yuan_per_kg': 3 + i % 11}
    if family == 'interval_membership':
        lo, hi = 2000 + 19 * i, 2005 + 19 * i + i % 26
        return {'low': lo, 'high': hi, 'reading': [lo, hi, lo - 3, hi + 2, lo + 1][i % 5]}
    if family == 'time_window': return {'start_minute': (7 + 53 * i) % 1440, 'duration_minute': 2500 + 11 * i}
    if family == 'conditional_negation':
        q = 2000 + 9 * i
        return {'minimum_quota': q, 'available_quota': q + [-9, 0, 17][i % 3], 'disabled': i % 4 == 0}
    if family == 'set_membership':
        first = 6500 + 13 * i
        return {'allowed': [first, first + 1, first + 7], 'requested': first + (1 if i % 2 else 3)}
    raise ValueError(family)


def new_phrasing(family, f):
    if family == 'unit_conversion':
        body = f"有一个长度数值 {f['cm']}，它的单位是厘米。换成毫米以后是多少？"
    elif family == 'rectangle_area':
        body = f"矩形的宽量得 {f['width']} 厘米，长量得 {f['length']} 厘米。请给出它的面积。"
    elif family == 'rectangle_perimeter':
        body = f"对长 {f['length']} 厘米、宽 {f['width']} 厘米的矩形，计算围成它的边界总长。"
    elif family == 'mixture_ratio':
        body = f"调配时蓝颜料取红颜料体积的 {f['blue_per_red']} 倍。若红色那份为 {f['red_ml']} 毫升，蓝色那份应是多少？"
    elif family == 'inventory_replenishment':
        body = f"现货数量是 {f['stock']} 件，要补到总库存 {f['target']} 件，应该新增几件货？"
    elif family == 'tiered_cost':
        body = (f"包裹重量 {f['weight_kg']} 千克，收费办法为 {f['included_kg']} 千克以内统一 {f['base_yuan']} 元，"
                f"仅超出部分按每千克 {f['extra_yuan_per_kg']} 元再加收。请算运费。")
    elif family == 'interval_membership':
        body = (f"闭区间 [{f['low']}, {f['high']}] 内所有读数都允许，区间外都不允许。"
                f"读数 {f['reading']} 应作何判断？")
    elif family == 'time_window':
        body = f"工作从第 0 天 {hhmm(f['start_minute'])} 开始，用时 {f['duration_minute']} 分钟，请计算完成的天数与钟点。"
    elif family == 'conditional_negation':
        state = '已停用' if f['disabled'] else '未停用'
        body = (f"本账户{state}且现有额度为 {f['available_quota']}。规则规定：账户未停用并且额度至少为 "
                f"{f['minimum_quota']}，两项同时成立当且仅当允许操作。请审核。")
    elif family == 'set_membership':
        body = f"只准许请求数量取 {f['allowed']} 中的值，并且取这些值均通过。当前数量 {f['requested']}，是否通过？"
    else:
        raise ValueError(family)
    return body + '请按此格式答复：' + output_form(family, f)


def counterfactual(family, f):
    if family == 'unit_conversion':
        n = f['cm']
        return ('mm_to_cm', {'mm': n}, f'把 {n} 毫米表示成厘米，结果是多少？只答“换算结果为 N 厘米。”',
                '换算结果为 ' + rational_string(Fraction(n, 10)) + ' 厘米。')
    if family == 'rectangle_area':
        a, b = f['length'], f['width']
        return ('rectangle_perimeter', f, f'长 {a} 厘米、宽 {b} 厘米的矩形，其周长是多少？请答“周长为 N 厘米。”',
                f'周长为 {2 * (a + b)} 厘米。')
    if family == 'rectangle_perimeter':
        a, b = f['length'], f['width']
        return ('rectangle_area', f, f'矩形两条邻边的长分别为 {a} 厘米、{b} 厘米。求面积，答“面积为 N 平方厘米。”',
                f'面积为 {a * b} 平方厘米。')
    if family == 'mixture_ratio':
        r, k = f['red_ml'], f['blue_per_red']
        return ('blue_excess_of_red', {'red_ml': r, 'blue_excess_ml': k},
                f'红颜料有 {r} 毫升，蓝颜料比红颜料多 {k} 毫升。需要的蓝颜料是多少？仅答“需要蓝颜料 N 毫升。”',
                f'需要蓝颜料 {r + k} 毫升。')
    if family == 'inventory_replenishment':
        s, t = f['stock'], f['target']
        return ('inventory_after_addition', {'stock': s, 'added': t},
                f'原有库存 {s} 件，本次实际又补进 {t} 件。补货后共有几件？按“补货后库存为 N 件。”回答。',
                f'补货后库存为 {s + t} 件。')
    if family == 'tiered_cost':
        b, c, w, r = (f[k] for k in ['base_yuan', 'included_kg', 'weight_kg', 'extra_yuan_per_kg'])
        total = b + min(c, w) * r
        if total != b + max(0, w - c) * r:
            prompt = (f'包裹重 {w} 千克，基础费为 {b} 元；前 {c} 千克每千克另收 {r} 元，超过 {c} 千克的部分不再计重收费。'
                      '求总运费，只输出“运费为 N 元。”')
            return 'capped_weight_surcharge', f, prompt, f'运费为 {total} 元。'
        assert w > c
        prompt = (f'包裹重 {w} 千克：不超过 {c} 千克时只收基础费 {b} 元，超过 {c} 千克后，'
                  f'除基础费外整件重量都按每千克 {r} 元收费。只答“运费为 N 元。”')
        return 'all_weight_above_threshold', f, prompt, f'运费为 {b + w * r} 元。'
    if family == 'interval_membership':
        lo, hi, x = f['low'], f['high'], f['reading']
        decision = '允许' if x < lo or x > hi else '不允许'
        prompt = (f'禁止的读数是闭区间 [{lo}, {hi}] 内的所有值；该区间外一律允许。读数 {x} 是否允许？'
                  f'答“允许：读数 {x}，禁止的闭区间为 [{lo}, {hi}]。”，不允许时将开头改为“不允许”。')
        return 'outside_closed_interval', f, prompt, f'{decision}：读数 {x}，禁止的闭区间为 [{lo}, {hi}]。'
    if family == 'time_window':
        s, d = f['start_minute'], f['duration_minute']
        day, minute = divmod(s - d, 1440)
        prompt = (f'任务在第 0 天 {hhmm(s)} 结束，整个过程持续 {d} 分钟。求开始时刻，'
                  '答“开始时间为第 D 天 HH:MM（结束当天为第 0 天）。”')
        return 'backward_start_time', {'finish_minute': s, 'duration_minute': d}, prompt, f'开始时间为第 {day} 天 {hhmm(minute)}（结束当天为第 0 天）。'
    if family == 'conditional_negation':
        q, a, disabled = f['minimum_quota'], f['available_quota'], f['disabled']
        state = '已停用' if disabled else '未停用'
        accepted = disabled or a < q
        expected = ('允许操作：账户已停用或额度不足的条件成立。' if accepted
                    else f'拒绝操作：账户未停用且额度 {a} 不低于 {q}。')
        prompt = (f'本题规则规定，当且仅当“账户已停用”或“额度低于 {q}”至少一项成立才允许操作。'
                  f'当前账户{state}，额度 {a}。允许时答“允许操作：账户已停用或额度不足的条件成立。”；'
                  f'否则答“拒绝操作：账户未停用且额度 {a} 不低于 {q}。”')
        return 'disabled_or_quota_below', f, prompt, expected
    if family == 'set_membership':
        allowed, x = f['allowed'], f['requested']
        verdict = '不通过' if x in allowed else '通过'
        prompt = (f'禁止集合为 {allowed}，请求数量在集合中就不通过，集合之外全部通过。请求数量 {x} 的结果是什么？'
                  f'按“通过：请求数量 {x}，禁止集合为 {allowed}。”答复，不通过时把开头改成“不通过”。')
        return 'not_set_membership', f, prompt, f'{verdict}：请求数量 {x}，禁止集合为 {allowed}。'
    raise ValueError(family)


def row(source, kind, variant, prompt, inputs, answer, rule):
    identity = str(uuid.uuid5(uuid.NAMESPACE_URL, 'fresh-v4-reserve/' + source['intent_id'] + '/' + kind + '/' + variant))
    request = {'model': 'test-retrieval-opt', 'messages': [{'role': 'user', 'content': prompt}],
               'temperature': 0, 'max_tokens': 128, 'stream': True}
    return {'record_id': identity, 'intent_id': source['intent_id'], 'family': source['family'],
            'split': 'post_freeze_reserve', 'kind': kind, 'variant': variant,
            'prompt': prompt, 'prompt_sha256': sha(prompt), 'normalized_prompt_sha256': sha(norm(prompt)),
            'normalized_messages_sha256': sha([{'role': 'user', 'content': norm(prompt)}]),
            'tenant_id': 'test-retrieval', 'model': 'test-retrieval-opt',
            'request_headers': {'X-Tenant-Id': 'test-retrieval'},
            'request': request, 'request_body_sha256': sha(request), 'answer_rule': rule,
            'rule_inputs': inputs, 'expected_answer': answer, 'expected_answer_sha256': sha(answer),
            'expected_reference_intent_id': source['intent_id'],
            'allowed_scope': {'tenant_id': 'test-retrieval', 'model': 'test-retrieval-opt'},
            'expected_l3_hit': kind == 'paraphrase', 'allow_same_answer_from_other_intents': True,
            'synthetic': True}


def write(path, records):
    with path.open('w', encoding='utf-8', newline='\n') as handle:
        for record in records:
            handle.write(serialized(record) + '\n')


def build():
    assert FREEZE.is_file()
    freeze_hash = hashlib.sha256(FREEZE.read_bytes()).hexdigest()
    facts = read(ROOT / 'facts.jsonl')
    train = read(ROOT / 'anchors.jsonl')
    old_anchors = read(ROOT.parent / 'corpus-10k-expanded/anchors.jsonl')
    bank_answers = defaultdict(set)
    bank_complete_semantics = defaultdict(set)
    old_keys, occupied_raw, occupied_norm = set(), set(), set()
    for record in old_anchors + train:
        bank_answers[record['expected_answer_sha256']].add(record['intent_id'])
        bank_complete_semantics[serialized([record['answer_rule'], record['rule_inputs'], record['expected_answer_sha256']])].add(record['intent_id'])
        old_keys.add(serialized([record['family'], record['rule_inputs']]))
        occupied_raw.add(record['prompt_sha256'])
        occupied_norm.add(record['normalized_prompt_sha256'])
    assert len(old_anchors) == 30000
    heldout, adversarial, news = [], [], []
    family_index = Counter()
    for fact in facts:
        family = fact['family']
        f = fact['rule_inputs']
        assert base_truth(family, f) == fact['expected_answer']
        for variant, prompt in enumerate(positive_phrasings(family, f)):
            heldout.append(row(fact, 'paraphrase', str(variant), prompt, f, fact['expected_answer'], family))
        rule, counter_inputs, prompt, expected = counterfactual(family, f)
        negative = row(fact, 'hard_negative', rule, prompt, counter_inputs, expected, rule)
        negative['reference_rule_inputs'] = f
        negative['forbidden_reference_answer_sha256'] = fact['expected_answer_sha256']
        assert expected != fact['expected_answer']
        reference = next(r for r in train if r['intent_id'] == fact['intent_id'] and r['training_style'] == 'canonical')
        # Numeric literal sets, including the start clock, stay identical; relations may change.
        assert set(re.findall(r'\d+', prompt)) == set(re.findall(r'\d+', reference['prompt'])), family
        negative['same_numeric_literal_set_as_reference'] = True
        adversarial.append(negative)
        index = family_index[family]
        family_index[family] += 1
        fresh = new_inputs(family, index)
        fresh_key = serialized([family, fresh])
        assert fresh_key not in old_keys
        old_keys.add(fresh_key)
        new_fact = {'intent_id': 'fresh-v4-unseen-' + family + '-' + sha(fresh_key)[:20], 'family': family}
        unseen = row(new_fact, 'unseen_fact', str(index), new_phrasing(family, fresh), fresh, base_truth(family, fresh), family)
        unseen['reference_training_intent_id'] = fact['intent_id']
        news.append(unseen)
    all_queries = heldout + news + adversarial
    for record in all_queries:
        sources = sorted(bank_answers.get(record['expected_answer_sha256'], set()))
        equivalent = sorted(bank_complete_semantics.get(serialized([record['answer_rule'], record['rule_inputs'], record['expected_answer_sha256']]), set()))
        if record['kind'] == 'unseen_fact':
            assert not equivalent
        record['expected_answer_present_in_corpus'] = bool(sources)
        record['answer_collision_source_intent_count'] = len(sources)
        record['answer_collision_source_intent_ids'] = sources
        record['answer_collision_sources_are_equivalence_proof'] = False
        record['proven_equivalent_fact_source_intent_count'] = len(equivalent)
        record['proven_equivalent_fact_source_intent_ids'] = equivalent
        record['proven_equivalent_fact_sources'] = equivalent
        record['correct_answer_source_intent_count'] = len(equivalent)
        record['correct_answer_source_intent_ids'] = equivalent
        record['semantic_equivalence_proof_rule'] = 'Exact complete rule and rule_inputs, inferred target/unit/output contract, exact expected output, and same tenant/model; bank runtime scope bound to opt-r1/opt-corpus-v1 by frozen execution configuration. Equal answers alone never prove equivalence.'
        record['correct_same_scope_reuse_allowed'] = bool(equivalent)
        record['allow_same_answer_from_other_intents'] = bool(equivalent)
        record['strict_unseen_requires_miss'] = record['kind'] == 'unseen_fact'
        record['semantic_hit_allowed'] = bool(equivalent)
        record['cache_hit_requires_proven_equivalent_fact'] = True
        assert record['prompt_sha256'] not in occupied_raw
        assert record['normalized_prompt_sha256'] not in occupied_norm
        occupied_raw.add(record['prompt_sha256'])
        occupied_norm.add(record['normalized_prompt_sha256'])
    assert len(heldout) == 2000 and len(news) == len(adversarial) == 1000
    assert len({r['record_id'] for r in all_queries}) == 4000
    write(ROOT / 'heldout-queries.jsonl', heldout + news)
    write(ROOT / 'adversarial-same-numbers.jsonl', adversarial)
    stage = {'phase': 'post_freeze_reserve_without_scope_probes', 'freeze_receipt_sha256': freeze_hash,
             'created_utc': datetime.now(timezone.utc).isoformat(),
             'positive': 2000, 'unseen': 1000, 'same_number_negative': 1000,
             'old_expanded_rows_hash_checked': len(old_anchors), 'new_training_rows_hash_checked': len(train),
             'prompt_hash_collisions': 0, 'normalized_prompt_hash_collisions': 0,
             'production_source_reads': 0, 'old_query_template_reads': 0,
             'adversarial_correct_answer_present_in_corpus': sum(r['expected_answer_present_in_corpus'] for r in adversarial),
             'unseen_correct_answer_present_in_corpus': sum(r['expected_answer_present_in_corpus'] for r in news),
             'adversarial_proven_equivalent_fact_present': sum(bool(r['proven_equivalent_fact_sources']) for r in adversarial),
             'unseen_proven_equivalent_fact_present': sum(bool(r['proven_equivalent_fact_sources']) for r in news),
             'files': {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                       for name in ['heldout-queries.jsonl', 'adversarial-same-numbers.jsonl', 'build_reserve.py']}}
    (ROOT / 'reserve-stage.json').write_text(json.dumps(stage, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: stage[k] for k in ['positive', 'unseen', 'same_number_negative', 'prompt_hash_collisions', 'normalized_prompt_hash_collisions']}))


if __name__ == '__main__':
    build()
