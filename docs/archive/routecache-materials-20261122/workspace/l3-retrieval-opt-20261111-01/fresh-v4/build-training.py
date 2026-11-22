"""Build only fresh mathematical facts and training expressions; no evaluation queries."""
import collections
import hashlib
import json
import pathlib
import random
import unicodedata
import uuid

ROOT = pathlib.Path(__file__).resolve().parent
OLD = ROOT.parent / 'corpus-10k' / 'anchors.jsonl'
TENANT = 'test-retrieval'
MODEL = 'test-retrieval-opt'
FAMILIES = (
    'unit_conversion', 'rectangle_area', 'rectangle_perimeter', 'mixture_ratio',
    'inventory_replenishment', 'tiered_cost', 'interval_membership',
    'time_window', 'conditional_negation', 'set_membership',
)


def packed(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def sha(value):
    return hashlib.sha256((value if isinstance(value, str) else packed(value)).encode('utf-8')).hexdigest()


def normalized(value):
    return ''.join(unicodedata.normalize('NFKC', value).casefold().split())


def fact_key(family, inputs):
    return packed([family, inputs])


def sample_inputs(family, rng):
    if family == 'unit_conversion':
        return {'cm': rng.randint(1002, 2800)}
    if family.startswith('rectangle_'):
        return {'length': rng.randint(6, 95), 'width': rng.randint(2, 64)}
    if family == 'mixture_ratio':
        return {'red_ml': rng.randint(16, 1200), 'blue_per_red': rng.randint(2, 12)}
    if family == 'inventory_replenishment':
        stock = rng.randint(8, 480)
        return {'stock': stock, 'target': stock + rng.randint(12, 420)}
    if family == 'tiered_cost':
        return {'base_yuan': rng.randint(5, 42), 'included_kg': rng.randint(1, 12),
                'weight_kg': rng.randint(1, 90), 'extra_yuan_per_kg': rng.randint(2, 12)}
    if family == 'interval_membership':
        low = rng.randint(5, 1400)
        high = low + rng.randint(4, 70)
        reading = rng.choice([low, high, rng.randint(low, high), low - rng.randint(1, 8), high + rng.randint(1, 8)])
        return {'low': low, 'high': high, 'reading': reading}
    if family == 'time_window':
        return {'start_minute': rng.randint(0, 1439), 'duration_minute': rng.randint(18, 2280)}
    if family == 'conditional_negation':
        minimum = rng.randint(20, 1600)
        return {'minimum_quota': minimum, 'available_quota': max(0, minimum + rng.randint(-48, 80)),
                'disabled': rng.choice([False, False, True])}
    if family == 'set_membership':
        allowed = sorted(rng.sample(range(11, 5800), 3))
        requested = rng.choice(allowed) if rng.choice([True, False]) else rng.randint(11, 5800)
        return {'allowed': allowed, 'requested': requested}
    raise ValueError(family)


def time_string(minute):
    hour, remainder = divmod(minute, 60)
    return f'{hour:02d}:{remainder:02d}'


def truth(family, f):
    if family == 'unit_conversion':
        return f"换算结果为 {f['cm'] * 10} 毫米。"
    if family == 'rectangle_area':
        return f"面积为 {f['length'] * f['width']} 平方厘米。"
    if family == 'rectangle_perimeter':
        return f"周长为 {2 * (f['length'] + f['width'])} 厘米。"
    if family == 'mixture_ratio':
        return f"需要蓝颜料 {f['red_ml'] * f['blue_per_red']} 毫升。"
    if family == 'inventory_replenishment':
        return f"需要补货 {f['target'] - f['stock']} 件。"
    if family == 'tiered_cost':
        extra = max(0, f['weight_kg'] - f['included_kg'])
        return f"运费为 {f['base_yuan'] + extra * f['extra_yuan_per_kg']} 元。"
    if family == 'interval_membership':
        decision = '允许' if f['low'] <= f['reading'] <= f['high'] else '不允许'
        return f"{decision}：读数 {f['reading']}，允许的闭区间为 [{f['low']}, {f['high']}]。"
    if family == 'time_window':
        day, minute = divmod(f['start_minute'] + f['duration_minute'], 1440)
        return f'完成时间为第 {day} 天 {time_string(minute)}（开始当天为第 0 天）。'
    if family == 'conditional_negation':
        if f['disabled']:
            return '拒绝操作：账户已停用。'
        if f['available_quota'] < f['minimum_quota']:
            return f"拒绝操作：账户未停用，但额度 {f['available_quota']} 低于 {f['minimum_quota']} 的要求。"
        return f"允许操作：账户未停用，额度 {f['available_quota']} 满足不少于 {f['minimum_quota']} 的要求。"
    if family == 'set_membership':
        decision = '通过' if f['requested'] in f['allowed'] else '不通过'
        return f"{decision}：请求数量 {f['requested']}，允许集合为 {f['allowed']}。"
    raise ValueError(family)


def training_phrasings(family, f):
    """Three separately authored expressions of exactly one fact and output target."""
    if family == 'unit_conversion':
        n = f['cm']
        return [
            f'把 {n} 厘米换成毫米。请只答：换算结果为 N 毫米。',
            f'长度用厘米记录为 {n}。若统一以毫米填写，这个数值是多少？回复格式固定为“换算结果为 N 毫米。”',
            f'请做长度单位换算，原始数据是 {n} 厘米，目标单位是毫米；输出“换算结果为 N 毫米。”即可。',
        ]
    if family == 'rectangle_area':
        a, b = f['length'], f['width']
        return [
            f'一个矩形的长是 {a} 厘米、宽是 {b} 厘米，面积是多少？只输出“面积为 N 平方厘米。”',
            f'矩形纸板两条邻边分别长 {a} 厘米和 {b} 厘米。求这块纸板的面积，答案写成“面积为 N 平方厘米。”',
            f'请计算矩形所占的面积：其长度 {a} 厘米，宽度 {b} 厘米。按“面积为 N 平方厘米。”作答。',
        ]
    if family == 'rectangle_perimeter':
        a, b = f['length'], f['width']
        return [
            f'一个矩形的长是 {a} 厘米、宽是 {b} 厘米，周长是多少？只输出“周长为 N 厘米。”',
            f'矩形边框两条相邻边的长度分别为 {a} 厘米、{b} 厘米。求边框一周的长度，写成“周长为 N 厘米。”',
            f'请把矩形的四边总长算出来，已知长 {a} 厘米、宽 {b} 厘米；结果须为“周长为 N 厘米。”',
        ]
    if family == 'mixture_ratio':
        r, k = f['red_ml'], f['blue_per_red']
        return [
            f'调色规则规定蓝颜料体积是红颜料的 {k} 倍。红颜料用了 {r} 毫升，需要多少蓝颜料？只答“需要蓝颜料 N 毫升。”',
            f'每用 1 毫升红颜料，就要配 {k} 毫升蓝颜料。现在红颜料是 {r} 毫升，求相配的蓝颜料用量，写成“需要蓝颜料 N 毫升。”',
            f'一份配色要求红、蓝颜料按体积 1∶{k} 配合，红色部分已经量取 {r} 毫升。蓝色部分该量多少？回复“需要蓝颜料 N 毫升。”',
        ]
    if family == 'inventory_replenishment':
        s, t = f['stock'], f['target']
        return [
            f'仓库现有 {s} 件商品，补货后要达到 {t} 件，需要补进几件？只答“需要补货 N 件。”',
            f'库存盘点数为 {s} 件，目标库存设为 {t} 件。求从现有数量补足到目标的差额，按“需要补货 N 件。”回复。',
            f'请算补货量：货架目前存放 {s} 件，这次将总数补至 {t} 件。输出“需要补货 N 件。”',
        ]
    if family == 'tiered_cost':
        base, limit, weight, rate = (f[k] for k in ['base_yuan', 'included_kg', 'weight_kg', 'extra_yuan_per_kg'])
        return [
            f'寄件运费规则是：不超过 {limit} 千克收 {base} 元，超出部分每千克加 {rate} 元。包裹重 {weight} 千克，运费多少？只答“运费为 N 元。”',
            f'一件 {weight} 千克的包裹按如下标准计费：基础费 {base} 元包含前 {limit} 千克，超过这部分的重量另按 {rate} 元/千克收费。求总运费，写成“运费为 N 元。”',
            f'请核算运费。首段 {limit} 千克以内统一付 {base} 元；超出的每千克另付 {rate} 元。本件实际重量为 {weight} 千克。仅输出“运费为 N 元。”',
        ]
    if family == 'interval_membership':
        lo, hi, x = f['low'], f['high'], f['reading']
        form = f'“允许：读数 {x}，允许的闭区间为 [{lo}, {hi}]。”或将开头换成“不允许”'
        return [
            f'读数处于闭区间 [{lo}, {hi}] 时才允许，而且该区间内都允许。当前读数为 {x}，是否允许？按{form}回复。',
            f'允许的读数范围从 {lo} 到 {hi}，两个端点都包括在内，范围外不允许。测得 {x}，请判断，输出格式为{form}。',
            f'检查数值 {x} 是否符合“至少 {lo} 且至多 {hi}”这项完整准入规则。请用{form}给出结果。',
        ]
    if family == 'time_window':
        start, duration = time_string(f['start_minute']), f['duration_minute']
        form = '完成时间为第 D 天 HH:MM（开始当天为第 0 天）。'
        return [
            f'任务在第 0 天 {start} 开始，连续进行 {duration} 分钟后完成。求完成时刻，只按“{form}”回复。',
            f'把开始当天记作第 0 天，从当天 {start} 起经过 {duration} 分钟。请算届时是哪天几点，格式固定为“{form}”',
            f'请推算任务的结束时间：起点为第 0 天 {start}，用时 {duration} 分钟。使用 24 小时制并输出“{form}”',
        ]
    if family == 'conditional_negation':
        q, a, disabled = f['minimum_quota'], f['available_quota'], f['disabled']
        state = '已停用' if disabled else '未停用'
        form = (f'满足规则时答“允许操作：账户未停用，额度 {a} 满足不少于 {q} 的要求。”；'
                f'已停用时答“拒绝操作：账户已停用。”；其余情况答“拒绝操作：账户未停用，但额度 {a} 低于 {q} 的要求。”')
        return [
            f'操作允许当且仅当账户未停用并且可用额度不少于 {q}。当前账户{state}，可用额度 {a}。请给出判断。{form}',
            f'判定规则完整如下：只有账户未被停用且额度至少为 {q} 才允许操作，这两个条件满足便允许。现有额度 {a}，账户状态是{state}。{form}',
            f'请审核这次操作。必要且充分条件为“未停用”和“可用额度大于或等于 {q}”同时成立；本账户{state}，可用额度 {a}。{form}',
        ]
    if family == 'set_membership':
        allowed, x = f['allowed'], f['requested']
        form = f'“通过：请求数量 {x}，允许集合为 {allowed}。”；若不通过，将开头写成“不通过”'
        return [
            f'请求数量属于集合 {allowed} 当且仅当审核通过。此次请求数量为 {x}，请判断。输出{form}。',
            f'可通过审核的数量只有 {allowed} 这三个取值，其余数量均不通过。现申请 {x}，答案格式为{form}。',
            f'请按完整白名单 {allowed} 检查数量 {x}：在名单中便通过，不在便不通过。回复{form}。',
        ]
    raise ValueError(family)


def write_jsonl(path, rows):
    with path.open('w', encoding='utf-8', newline='\n') as handle:
        for row in rows:
            handle.write(packed(row) + '\n')


def build():
    # Only the old fact tuples and hashes are read; no old query text is inspected.
    old_keys = set()
    old_prompt_hashes = set()
    old_normalized_hashes = set()
    with OLD.open(encoding='utf-8-sig') as handle:
        for line in handle:
            old = json.loads(line)
            old_keys.add(fact_key(old['family'], old['rule_inputs']))
            old_prompt_hashes.add(old['prompt_sha256'])
            old_normalized_hashes.add(old['normalized_prompt_sha256'])
    facts, anchors = [], []
    for family_index, family in enumerate(FAMILIES):
        rng = random.Random(202611120041 + 1009 * family_index)
        seen = set()
        while len(seen) < 100:
            inputs = sample_inputs(family, rng)
            key = fact_key(family, inputs)
            if key in old_keys or key in seen:
                continue
            seen.add(key)
            identity = 'fresh-v4-' + family + '-' + sha(key)[:20]
            expected = truth(family, inputs)
            fact = {'intent_id': identity, 'family': family, 'answer_rule': family,
                    'rule_inputs': inputs, 'expected_answer': expected,
                    'expected_answer_sha256': sha(expected), 'synthetic': True,
                    'allowed_scope': {'tenant_id': TENANT, 'model': MODEL}}
            facts.append(fact)
            for style, prompt in zip(['canonical', 'training_1', 'training_2'], training_phrasings(family, inputs)):
                record_id = str(uuid.uuid5(uuid.NAMESPACE_URL, 'independent-fresh-v4/' + identity + '/' + style))
                request = {'model': MODEL, 'messages': [{'role': 'user', 'content': prompt}],
                           'temperature': 0, 'max_tokens': 128, 'stream': True}
                response = {'id': 'chatcmpl-' + record_id, 'object': 'chat.completion',
                            'created': 1794432000 + len(anchors), 'model': MODEL,
                            'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': expected}, 'finish_reason': 'stop'}],
                            'usage': {'prompt_tokens': 24, 'completion_tokens': 16, 'total_tokens': 40}}
                row = {**fact, 'record_id': record_id, 'split': 'training', 'kind': 'anchor',
                       'training_style': style, 'prompt': prompt, 'prompt_sha256': sha(prompt),
                       'normalized_prompt_sha256': sha(normalized(prompt)),
                       'normalized_messages_sha256': sha([{'role': 'user', 'content': normalized(prompt)}]),
                       'tenant_id': TENANT, 'model': MODEL, 'request_headers': {'X-Tenant-Id': TENANT},
                       'request': request, 'request_body_sha256': sha(request), 'expected_reference_intent_id': identity,
                       'expected_l3_hit': False, 'allow_same_answer_from_other_intents': True,
                       'response': response,
                       'seed_fixture': {'request': request, 'response': response,
                                        'content_type': 'application/json; charset=utf-8', 'store_semantic': True}}
                row['seed_fixture_body_sha256'] = sha(row['seed_fixture'])
                assert row['prompt_sha256'] not in old_prompt_hashes
                assert row['normalized_prompt_sha256'] not in old_normalized_hashes
                anchors.append(row)
    assert len(facts) == 1000 and len(anchors) == 3000
    for field in ['record_id', 'prompt', 'prompt_sha256', 'normalized_prompt_sha256', 'normalized_messages_sha256']:
        assert len({row[field] for row in anchors}) == len(anchors), field
    assert not ({fact_key(f['family'], f['rule_inputs']) for f in facts} & old_keys)
    assert collections.Counter(f['family'] for f in facts) == {family: 100 for family in FAMILIES}
    write_jsonl(ROOT / 'facts.jsonl', facts)
    write_jsonl(ROOT / 'anchors.jsonl', anchors)
    write_jsonl(ROOT / 'native-seed-fixtures.jsonl', [row['seed_fixture'] for row in anchors])
    manifest = {
        'phase': 'training_only_awaiting_source_freeze', 'facts': len(facts), 'training_rows': len(anchors),
        'per_family': dict(collections.Counter(f['family'] for f in facts)),
        'styles': dict(collections.Counter(r['training_style'] for r in anchors)),
        'source_policy': 'Only CORPUS-README.md, old anchor schema/fact tuples/hash fields and mathematical fact/truth helpers were consulted. No old query templates, production M8 code, optimization patches, or diagnostics were read.',
        'old_facts': len(old_keys), 'old_fact_overlap': 0, 'old_prompt_hash_overlap': 0,
        'old_normalized_prompt_hash_overlap': 0,
        'normalized_messages_definition': 'Canonical JSON sorted keys, compact separators, UTF-8 of role/content; content is NFKC then casefold then all Unicode whitespace removed. This is an independent audit convention, not a claim about runtime normalization.',
        'synthetic_notice': 'Deterministically sampled synthetic integer mathematics and explicitly stipulated rules; no real business policies, model responses, embedding vectors, UUID text fillers, HTTP or model execution. Completion usage fields are fixed synthetic placeholders, not measured tokens.',
        'holdout_queries_generated': 0,
        'files': {name: {'sha256': hashlib.sha256((ROOT/name).read_bytes()).hexdigest(), 'bytes': (ROOT/name).stat().st_size}
                  for name in ['facts.jsonl', 'anchors.jsonl', 'native-seed-fixtures.jsonl', 'build_training.py']},
    }
    (ROOT / 'manifest-training.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'facts': len(facts), 'training_rows': len(anchors), 'manifest_sha256': sha((ROOT / 'manifest-training.json').read_text(encoding='utf-8'))}))


if __name__ == '__main__':
    build()
