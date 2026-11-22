"""Independent V4 exposed-corpus audit. Offline; no imports from generator or M8."""
import base64
import collections
import hashlib
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = pathlib.Path(__file__).resolve().parent
DATA = ROOT / 'fresh-v4'
EXPECTED_BANK_SHA = '4e39819099b892c60bd8bcb4ad1889afeea566550a9435530635d7d8d3a8847e'

def sha(data):
    return hashlib.sha256(data).hexdigest()

def canonical_sha(value):
    return sha(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode())

def read_jsonl(name):
    return [json.loads(line) for line in (DATA / name).read_text(encoding='utf-8').splitlines()]

def render(family, x):
    # Independently specified mathematics and exact output contracts.
    if family == 'unit_conversion':
        return f"换算结果为 {10 * x['cm']} 毫米。"
    if family == 'rectangle_area':
        return f"面积为 {x['length'] * x['width']} 平方厘米。"
    if family == 'rectangle_perimeter':
        return f"周长为 {2 * (x['length'] + x['width'])} 厘米。"
    if family == 'mixture_ratio':
        return f"需要蓝颜料 {x['red_ml'] * x['blue_per_red']} 毫升。"
    if family == 'inventory_replenishment':
        return f"需要补货 {max(0, x['target'] - x['stock'])} 件。"
    if family == 'tiered_cost':
        value = x['base_yuan'] + max(0, x['weight_kg'] - x['included_kg']) * x['extra_yuan_per_kg']
        return f'运费为 {value} 元。'
    if family == 'interval_membership':
        verdict = '允许' if x['low'] <= x['reading'] <= x['high'] else '不允许'
        return f"{verdict}：读数 {x['reading']}，允许的闭区间为 [{x['low']}, {x['high']}]。"
    if family == 'time_window':
        days, remainder = divmod(x['start_minute'] + x['duration_minute'], 1440)
        hour, minute = divmod(remainder, 60)
        return f'完成时间为第 {days} 天 {hour:02d}:{minute:02d}（开始当天为第 0 天）。'
    if family == 'conditional_negation':
        if x['disabled']:
            return '拒绝操作：账户已停用。'
        if x['available_quota'] < x['minimum_quota']:
            return f"拒绝操作：账户未停用，但额度 {x['available_quota']} 低于 {x['minimum_quota']} 的要求。"
        return f"允许操作：账户未停用，额度 {x['available_quota']} 满足不少于 {x['minimum_quota']} 的要求。"
    if family == 'set_membership':
        verdict = '通过' if x['requested'] in x['allowed'] else '不通过'
        return f"{verdict}：请求数量 {x['requested']}，允许集合为 {x['allowed']}。"
    raise ValueError(family)

# Each full template was transcribed from representative corpus rows before
# inspecting any generator/proof implementation. Matching is full-string;
# every repeated input, target, unit, condition, and renderer remains present.
TEMPLATES = {
    'unit_conversion': [
        '把 {cm} 厘米换成毫米。请只答：换算结果为 N 毫米。',
        '长度用厘米记录为 {cm}。若统一以毫米填写，这个数值是多少？回复格式固定为“换算结果为 N 毫米。”',
        '请做长度单位换算，原始数据是 {cm} 厘米，目标单位是毫米；输出“换算结果为 N 毫米。”即可。',
        '长度表里填的是 {cm} 厘米。同一长度改用毫米表示，应填多少？答复沿用以下格式：换算结果为 N 毫米。',
        '以毫米为单位表示一个 {cm} 厘米长的线段，换算后的长度数值是多少？答复沿用以下格式：换算结果为 N 毫米。',
        '有一个长度数值 {cm}，它的单位是厘米。换成毫米以后是多少？请按此格式答复：换算结果为 N 毫米。',
    ],
    'rectangle_area': [
        '一个矩形的长是 {length} 厘米、宽是 {width} 厘米，面积是多少？只输出“面积为 N 平方厘米。”',
        '矩形纸板两条邻边分别长 {length} 厘米和 {width} 厘米。求这块纸板的面积，答案写成“面积为 N 平方厘米。”',
        '请计算矩形所占的面积：其长度 {length} 厘米，宽度 {width} 厘米。按“面积为 N 平方厘米。”作答。',
        '已知一张矩形薄片的长度为 {length} 厘米，宽度为 {width} 厘米。这张薄片的面积有多大？答复沿用以下格式：面积为 N 平方厘米。',
        '长 {length} 厘米、宽 {width} 厘米的一块矩形区域，求它的面积。答复沿用以下格式：面积为 N 平方厘米。',
        '矩形的宽量得 {width} 厘米，长量得 {length} 厘米。请给出它的面积。请按此格式答复：面积为 N 平方厘米。',
    ],
    'rectangle_perimeter': [
        '一个矩形的长是 {length} 厘米、宽是 {width} 厘米，周长是多少？只输出“周长为 N 厘米。”',
        '矩形边框两条相邻边的长度分别为 {length} 厘米、{width} 厘米。求边框一周的长度，写成“周长为 N 厘米。”',
        '请把矩形的四边总长算出来，已知长 {length} 厘米、宽 {width} 厘米；结果须为“周长为 N 厘米。”',
        '矩形相邻的两边分别是 {length} 厘米、{width} 厘米。沿它的边界绕一整圈有多长？答复沿用以下格式：周长为 N 厘米。',
        '已知矩形宽为 {width} 厘米、长为 {length} 厘米，求这个矩形的周长。答复沿用以下格式：周长为 N 厘米。',
        '对长 {length} 厘米、宽 {width} 厘米的矩形，计算围成它的边界总长。请按此格式答复：周长为 N 厘米。',
    ],
    'mixture_ratio': [
        '调色规则规定蓝颜料体积是红颜料的 {blue_per_red} 倍。红颜料用了 {red_ml} 毫升，需要多少蓝颜料？只答“需要蓝颜料 N 毫升。”',
        '每用 1 毫升红颜料，就要配 {blue_per_red} 毫升蓝颜料。现在红颜料是 {red_ml} 毫升，求相配的蓝颜料用量，写成“需要蓝颜料 N 毫升。”',
        '一份配色要求红、蓝颜料按体积 1∶{blue_per_red} 配合，红色部分已经量取 {red_ml} 毫升。蓝色部分该量多少？回复“需要蓝颜料 N 毫升。”',
        '红色颜料有 {red_ml} 毫升，所需蓝色颜料的体积应等于红色的 {blue_per_red} 倍。蓝色该用多少毫升？答复沿用以下格式：需要蓝颜料 N 毫升。',
        '配方中蓝颜料用量除以红颜料用量等于 {blue_per_red}。红颜料量取 {red_ml} 毫升后，要配多少毫升蓝颜料？答复沿用以下格式：需要蓝颜料 N 毫升。',
        '调配时蓝颜料取红颜料体积的 {blue_per_red} 倍。若红色那份为 {red_ml} 毫升，蓝色那份应是多少？请按此格式答复：需要蓝颜料 N 毫升。',
    ],
    'inventory_replenishment': [
        '仓库现有 {stock} 件商品，补货后要达到 {target} 件，需要补进几件？只答“需要补货 N 件。”',
        '库存盘点数为 {stock} 件，目标库存设为 {target} 件。求从现有数量补足到目标的差额，按“需要补货 N 件。”回复。',
        '请算补货量：货架目前存放 {stock} 件，这次将总数补至 {target} 件。输出“需要补货 N 件。”',
        '这批货还剩 {stock} 件，计划补足到总共 {target} 件，补进的数量应是多少？答复沿用以下格式：需要补货 N 件。',
        '补货目标是让库存总量达到 {target} 件，而目前只有 {stock} 件。还差多少件需要补上？答复沿用以下格式：需要补货 N 件。',
        '现货数量是 {stock} 件，要补到总库存 {target} 件，应该新增几件货？请按此格式答复：需要补货 N 件。',
    ],
    'tiered_cost': [
        '寄件运费规则是：不超过 {included_kg} 千克收 {base_yuan} 元，超出部分每千克加 {extra_yuan_per_kg} 元。包裹重 {weight_kg} 千克，运费多少？只答“运费为 N 元。”',
        '一件 {weight_kg} 千克的包裹按如下标准计费：基础费 {base_yuan} 元包含前 {included_kg} 千克，超过这部分的重量另按 {extra_yuan_per_kg} 元/千克收费。求总运费，写成“运费为 N 元。”',
        '请核算运费。首段 {included_kg} 千克以内统一付 {base_yuan} 元；超出的每千克另付 {extra_yuan_per_kg} 元。本件实际重量为 {weight_kg} 千克。仅输出“运费为 N 元。”',
        '重 {weight_kg} 千克的包裹，前 {included_kg} 千克以内一共收费 {base_yuan} 元；超出这一重量的部分每千克再收 {extra_yuan_per_kg} 元。总共应付多少运费？答复沿用以下格式：运费为 N 元。',
        '运价规定 {base_yuan} 元可寄不超过 {included_kg} 千克的包裹，超过 {included_kg} 千克时，每多一千克另计 {extra_yuan_per_kg} 元。实际重 {weight_kg} 千克的这件包裹应收多少？答复沿用以下格式：运费为 N 元。',
        '包裹重量 {weight_kg} 千克，收费办法为 {included_kg} 千克以内统一 {base_yuan} 元，仅超出部分按每千克 {extra_yuan_per_kg} 元再加收。请算运费。请按此格式答复：运费为 N 元。',
    ],
    'interval_membership': [
        '读数处于闭区间 [{low}, {high}] 时才允许，而且该区间内都允许。当前读数为 {reading}，是否允许？按“允许：读数 {reading}，允许的闭区间为 [{low}, {high}]。”或将开头换成“不允许”回复。',
        '允许的读数范围从 {low} 到 {high}，两个端点都包括在内，范围外不允许。测得 {reading}，请判断，输出格式为“允许：读数 {reading}，允许的闭区间为 [{low}, {high}]。”或将开头换成“不允许”。',
        '检查数值 {reading} 是否符合“至少 {low} 且至多 {high}”这项完整准入规则。请用“允许：读数 {reading}，允许的闭区间为 [{low}, {high}]。”或将开头换成“不允许”给出结果。',
        '允许条件恰好是读数不小于 {low} 并且不大于 {high}。现有读数 {reading}，该不该允许？答复沿用以下格式：允许：读数 {reading}，允许的闭区间为 [{low}, {high}]。不允许时仅把开头的允许改为不允许。',
        '从 {low} 到 {high} 的读数全部允许，边界也算；其他读数均不允许。请审核读数 {reading}。答复沿用以下格式：允许：读数 {reading}，允许的闭区间为 [{low}, {high}]。不允许时仅把开头的允许改为不允许。',
        '闭区间 [{low}, {high}] 内所有读数都允许，区间外都不允许。读数 {reading} 应作何判断？请按此格式答复：允许：读数 {reading}，允许的闭区间为 [{low}, {high}]。不允许时仅把开头的允许改为不允许。',
    ],
    'time_window': [
        '任务在第 0 天 {start_time} 开始，连续进行 {duration_minute} 分钟后完成。求完成时刻，只按“完成时间为第 D 天 HH:MM（开始当天为第 0 天）。”回复。',
        '把开始当天记作第 0 天，从当天 {start_time} 起经过 {duration_minute} 分钟。请算届时是哪天几点，格式固定为“完成时间为第 D 天 HH:MM（开始当天为第 0 天）。”',
        '请推算任务的结束时间：起点为第 0 天 {start_time}，用时 {duration_minute} 分钟。使用 24 小时制并输出“完成时间为第 D 天 HH:MM（开始当天为第 0 天）。”',
        '第 0 天 {start_time} 启动的任务要运行 {duration_minute} 分钟，到哪一天的什么时刻才完成？答复沿用以下格式：完成时间为第 D 天 HH:MM（开始当天为第 0 天）。',
        '以开工那天作为第 0 天，开工钟点是 {start_time}。持续 {duration_minute} 分钟的工作何时结束？答复沿用以下格式：完成时间为第 D 天 HH:MM（开始当天为第 0 天）。',
        '工作从第 0 天 {start_time} 开始，用时 {duration_minute} 分钟，请计算完成的天数与钟点。请按此格式答复：完成时间为第 D 天 HH:MM（开始当天为第 0 天）。',
    ],
    'conditional_negation': [
        '操作允许当且仅当账户未停用并且可用额度不少于 {minimum_quota}。当前账户{state}，可用额度 {available_quota}。请给出判断。{training_renderer}',
        '判定规则完整如下：只有账户未被停用且额度至少为 {minimum_quota} 才允许操作，这两个条件满足便允许。现有额度 {available_quota}，账户状态是{state}。{training_renderer}',
        '请审核这次操作。必要且充分条件为“未停用”和“可用额度大于或等于 {minimum_quota}”同时成立；本账户{state}，可用额度 {available_quota}。{training_renderer}',
        '账户{state}，当前可用额度为 {available_quota}。允许操作的充要条件是账户未停用且额度达到 {minimum_quota} 或以上；请判断。答复沿用以下格式：{query_renderer}',
        '只有“没有停用”和“额度不少于 {minimum_quota}”同时满足才放行，同时满足就一定放行。这个账户状态为{state}，可用额度为 {available_quota}，应如何判定？答复沿用以下格式：{query_renderer}',
        '本账户{state}且现有额度为 {available_quota}。规则规定：账户未停用并且额度至少为 {minimum_quota}，两项同时成立当且仅当允许操作。请审核。请按此格式答复：{query_renderer}',
    ],
    'set_membership': [
        '请求数量属于集合 {allowed} 当且仅当审核通过。此次请求数量为 {requested}，请判断。输出“通过：请求数量 {requested}，允许集合为 {allowed}。”；若不通过，将开头写成“不通过”。',
        '可通过审核的数量只有 {allowed} 这三个取值，其余数量均不通过。现申请 {requested}，答案格式为“通过：请求数量 {requested}，允许集合为 {allowed}。”；若不通过，将开头写成“不通过”。',
        '请按完整白名单 {allowed} 检查数量 {requested}：在名单中便通过，不在便不通过。回复“通过：请求数量 {requested}，允许集合为 {allowed}。”；若不通过，将开头写成“不通过”。',
        '允许的数量取值完整列为 {allowed}，且仅这些取值能通过。此次数量是 {requested}，审核结论是什么？答复沿用以下格式：通过：请求数量 {requested}，允许集合为 {allowed}。不通过时仅把开头的通过改为不通过。',
        '审核通过当且仅当请求的数量是 {allowed} 中的一个。请求数量为 {requested}，应判通过还是不通过？答复沿用以下格式：通过：请求数量 {requested}，允许集合为 {allowed}。不通过时仅把开头的通过改为不通过。',
        '只准许请求数量取 {allowed} 中的值，并且取这些值均通过。当前数量 {requested}，是否通过？请按此格式答复：通过：请求数量 {requested}，允许集合为 {allowed}。不通过时仅把开头的通过改为不通过。',
    ],
}

CONTRACTS = {
    'unit_conversion': dict(target='length', input_units='cm', output_units='mm', condition='mm=10*cm', renderer='换算结果为 N 毫米。'),
    'rectangle_area': dict(target='rectangle area', input_units='cm,cm', output_units='平方厘米', condition='N=length*width', renderer='面积为 N 平方厘米。'),
    'rectangle_perimeter': dict(target='rectangle perimeter', input_units='cm,cm', output_units='厘米', condition='N=2*(length+width)', renderer='周长为 N 厘米。'),
    'mixture_ratio': dict(target='blue paint volume', input_units='red mL; blue/red ratio', output_units='毫升', condition='N=red_ml*blue_per_red', renderer='需要蓝颜料 N 毫升。'),
    'inventory_replenishment': dict(target='additional stock to target', input_units='件', output_units='件', condition='N=target-stock (all observed targets greater than stock)', renderer='需要补货 N 件。'),
    'tiered_cost': dict(target='total shipping tariff', input_units='kg; CNY; CNY/kg', output_units='元', condition='base+max(0,weight-included)*rate; no rounding needed for observed integers', renderer='运费为 N 元。'),
    'interval_membership': dict(target='allow decision', input_units='dimensionless reading', output_units='none', condition='allow iff low<=reading<=high; closed inclusive endpoints', renderer='允许|不允许：读数 reading，允许的闭区间为 [low, high]。'),
    'time_window': dict(target='completion day+clock', input_units='HH:MM on day0; elapsed minutes', output_units='day0-relative days and 24h zero-padded HH:MM', condition='divmod(start+duration,1440), then divmod(remainder,60)', renderer='完成时间为第 D 天 HH:MM（开始当天为第 0 天）。'),
    'conditional_negation': dict(target='operation decision+reason', input_units='disabled boolean; quota; threshold', output_units='quota values copied exactly', condition='allow iff !disabled and quota>=minimum; disabled reason has priority; otherwise insufficient quota', renderer='three explicit branches, including current quota and minimum in allow/insufficient replies'),
    'set_membership': dict(target='approval decision', input_units='integer requested and exact displayed allow-list', output_units='none', condition='pass iff requested in complete whitelist; other values fail', renderer='通过|不通过：请求数量 requested，允许集合为 [a, b, c]。'),
}

SCHEMA = {
    'unit_conversion': {'cm'},
    'rectangle_area': {'length', 'width'},
    'rectangle_perimeter': {'length', 'width'},
    'mixture_ratio': {'blue_per_red', 'red_ml'},
    'inventory_replenishment': {'stock', 'target'},
    'tiered_cost': {'base_yuan', 'extra_yuan_per_kg', 'included_kg', 'weight_kg'},
    'interval_membership': {'high', 'low', 'reading'},
    'time_window': {'duration_minute', 'start_minute'},
    'conditional_negation': {'available_quota', 'disabled', 'minimum_quota'},
    'set_membership': {'allowed', 'requested'},
}

def schema_valid(family, x):
    if set(x) != SCHEMA[family]:
        return False
    for key, value in x.items():
        if key == 'disabled':
            if type(value) is not bool:
                return False
        elif key == 'allowed':
            if not isinstance(value, list) or len(value) != 3 or len(set(value)) != 3 or any(type(v) is not int for v in value):
                return False
        elif type(value) is not int:
            return False
    if family == 'time_window' and not (0 <= x['start_minute'] < 1440 and x['duration_minute'] >= 0):
        return False
    if family == 'inventory_replenishment' and x['target'] <= x['stock']:
        return False
    if family == 'interval_membership' and x['low'] > x['high']:
        return False
    return True

def materialize(family, x, index):
    values = dict(x)
    if family == 'time_window':
        hour, minute = divmod(x['start_minute'], 60)
        values['start_time'] = f'{hour:02d}:{minute:02d}'
    if family == 'conditional_negation':
        values['state'] = '已停用' if x['disabled'] else '未停用'
        allow = f"允许操作：账户未停用，额度 {x['available_quota']} 满足不少于 {x['minimum_quota']} 的要求。"
        deny = '拒绝操作：账户已停用。'
        insufficient = f"拒绝操作：账户未停用，但额度 {x['available_quota']} 低于 {x['minimum_quota']} 的要求。"
        values['training_renderer'] = f'满足规则时答“{allow}”；已停用时答“{deny}”；其余情况答“{insufficient}”'
        values['query_renderer'] = f'{allow}若已停用则为“{deny}”；若未停用但额度不足则为“{insufficient}”'
    return TEMPLATES[family][index].format(**values)

def signature(family, x):
    return family + ':' + json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':'))

def main():
    input_hashes_before = {name: sha((DATA / name).read_bytes()) for name in ['facts.jsonl', 'anchors.jsonl', 'heldout-queries.jsonl']}
    facts = read_jsonl('facts.jsonl')
    anchors = read_jsonl('anchors.jsonl')
    queries = read_jsonl('heldout-queries.jsonl')
    positives = [q for q in queries if q['kind'] == 'paraphrase']
    exposed_new = [q for q in queries if q['kind'] == 'unseen_fact']
    failures = []
    checks = collections.Counter()
    details = []
    def check(value, code, record):
        checks[code] += 1
        if not value:
            failures.append(dict(check=code, record=record))
    check(len(facts) == 1000, '1000_facts', 'file')
    check(len(anchors) == 3000, '3000_anchors', 'file')
    check(len(positives) == 2000, '2000_positive_queries', 'file')
    check(len(exposed_new) == 1000, '1000_exposed_new', 'file')
    by_fact = {f['intent_id']: f for f in facts}
    check(len(by_fact) == 1000, 'unique_fact_ids', 'file')
    fact_sigs = {signature(f['family'], f['rule_inputs']) for f in facts}
    check(len(fact_sigs) == 1000, 'unique_complete_fact_signatures', 'file')
    for f in facts:
        rid = f['intent_id']
        check(schema_valid(f['family'], f['rule_inputs']), 'fact_typed_input_schema_and_domain', rid)
        expected = render(f['family'], f['rule_inputs'])
        check(f['answer_rule'] == f['family'], 'fact_rule_family', rid)
        check(f['expected_answer'] == expected, 'fact_arithmetic_renderer', rid)
        check(f['expected_answer_sha256'] == sha(expected.encode()), 'fact_answer_hash', rid)
        check(f['allowed_scope'] == dict(model='test-retrieval-opt', tenant_id='test-retrieval'), 'fact_scope', rid)
    style_index = dict(canonical=0, training_1=1, training_2=2)
    catalog_counts = collections.Counter()
    for r in anchors + queries:
        family, x, rid = r['family'], r['rule_inputs'], r['record_id']
        is_anchor = r['kind'] == 'anchor'
        is_positive = r['kind'] == 'paraphrase'
        check(schema_valid(family, x), 'row_typed_input_schema_and_domain', rid)
        index = style_index[r['training_style']] if is_anchor else 3 + int(r['variant']) if is_positive else 5
        check(r['prompt'] == materialize(family, x, index), 'complete_prompt_template_contract', rid)
        catalog_counts[(family, index)] += 1
        expected = render(family, x)
        check(r['answer_rule'] == family, 'row_rule_family', rid)
        check(r['expected_answer'] == expected, 'row_arithmetic_renderer', rid)
        check(r['expected_answer_sha256'] == sha(expected.encode()), 'row_answer_hash', rid)
        check(r['prompt_sha256'] == sha(r['prompt'].encode()), 'row_prompt_hash', rid)
        expected_request = dict(max_tokens=128, messages=[dict(content=r['prompt'], role='user')], model='test-retrieval-opt', stream=True, temperature=0)
        check(r['request'] == expected_request, 'row_full_request', rid)
        check(r['request_body_sha256'] == canonical_sha(r['request']), 'row_request_body_hash', rid)
        check(r['request_headers'] == {'X-Tenant-Id': 'test-retrieval'}, 'row_scope_header', rid)
        check(r['model'] == 'test-retrieval-opt' and r['tenant_id'] == 'test-retrieval' and r['allowed_scope'] == dict(model='test-retrieval-opt', tenant_id='test-retrieval'), 'row_scope', rid)
        if is_anchor or is_positive:
            f = by_fact.get(r['intent_id'])
            check(f is not None and signature(family, x) == signature(f['family'], f['rule_inputs']), 'row_complete_fact_equivalence', rid)
            check(f is not None and expected == f['expected_answer'], 'row_fact_answer', rid)
        if is_positive:
            check(r['expected_reference_intent_id'] == r['intent_id'] and r['proven_equivalent_fact_source_intent_ids'] == [r['intent_id']], 'positive_stated_gt_fact_reference', rid)
            check(r['expected_l3_hit'] is True and r['semantic_hit_allowed'] is True and r['strict_unseen_requires_miss'] is False, 'positive_stated_hit_gt', rid)
        elif not is_anchor:
            check(signature(family, x) not in fact_sigs, 'exposed_new_not_one_of_1000_fresh_facts', rid)
            check(r['expected_l3_hit'] is False and r['semantic_hit_allowed'] is False and r['strict_unseen_requires_miss'] is True and r['proven_equivalent_fact_source_intent_ids'] == [], 'exposed_new_stated_gt', rid)
        if is_anchor:
            check(r['response']['choices'][0]['message'] == dict(content=expected, role='assistant'), 'anchor_response_exact_content', rid)
            check(r['seed_fixture']['request'] == expected_request and r['seed_fixture']['response'] == r['response'] and r['seed_fixture']['store_semantic'] is True, 'anchor_seed_fixture', rid)
            check(r['seed_fixture_body_sha256'] == canonical_sha(r['seed_fixture']), 'anchor_seed_body_hash', rid)

    bank_path = ROOT / 'opt_n11000_v4_hnsw32-points.json'
    bank_raw = bank_path.read_bytes()
    bank_sha = sha(bank_raw)
    check(bank_sha == EXPECTED_BANK_SHA, 'native_bank_file_sha', 'file')
    bank = json.loads(bank_raw)
    del bank_raw
    check(len(bank) == 33000, 'native_bank_33000_points', 'file')
    bank_by_question = collections.defaultdict(list)
    for point in bank:
        bank_by_question[point['payload']['question']].append(point)
    native_ids = set()
    native_scope_counts = collections.Counter()
    native_answer_counts = collections.Counter()
    for point in bank:
        response = json.loads(base64.b64decode(point['payload']['value'], validate=True))
        native_answer_counts[response['choices'][0]['message']['content']] += 1
    for a in anchors:
        rid = a['record_id']
        points = bank_by_question.get(a['prompt'], [])
        check(len(points) == 1, 'anchor_exactly_one_native_question', rid)
        if len(points) != 1:
            continue
        point = points[0]
        native_ids.add(point['id'])
        payload = point['payload']
        response = json.loads(base64.b64decode(payload['value'], validate=True))
        check(response == a['response'], 'native_full_response_matches_anchor_and_seed', rid)
        check(response['choices'][0]['message']['content'] == render(a['family'], a['rule_inputs']), 'native_independent_exact_reply', rid)
        for key, plaintext in [('tenant_scope', 'test-retrieval'), ('model_scope', 'test-retrieval-opt'), ('revision_scope', 'opt-r1'), ('knowledge_scope', 'opt-corpus-v1')]:
            check(payload.get(key) == sha(plaintext.encode())[:32], 'native_' + key, rid)
        check(payload.get('entry_kind') == 'routecache_semantic' and payload.get('closed_context_free') is True and payload.get('content_type') == 'application/json; charset=utf-8', 'native_kind_context_content_type', rid)
        native_scope_counts[json.dumps({k: v for k, v in payload.items() if k.endswith('_scope')}, sort_keys=True)] += 1
        details.append(dict(record_id=rid, intent_id=a['intent_id'], family=a['family'], style=a['training_style'], native_id=point['id'], native_response_sha256=sha(base64.b64decode(payload['value'])), expected_answer_sha256=a['expected_answer_sha256']))
    check(len(native_ids) == 3000, '3000_distinct_fresh_native_points', 'file')
    for f in facts:
        rid = f['intent_id']
        check(collections.Counter(a['training_style'] for a in anchors if a['intent_id'] == rid) == {style: 1 for style in style_index}, 'exact_three_styles_per_fact', rid)
        check(collections.Counter(q['variant'] for q in positives if q['intent_id'] == rid) == {'0': 1, '1': 1}, 'exact_two_positive_variants_per_fact', rid)

    fingerprint = json.loads((ROOT / 'post-aiperf-v4-bank-fingerprint.json').read_text(encoding='utf-8'))
    check(fingerprint.get('unchanged') is True and fingerprint.get('before') == fingerprint.get('after') and fingerprint['after']['points'] == 33000, 'post_aiperf_fingerprint_receipt_internal_consistency', 'file')
    coverage = {}
    for family in TEMPLATES:
        ff = [f for f in facts if f['family'] == family]
        cov = dict(facts=len(ff), anchors=sum(a['family'] == family for a in anchors), positives=sum(q['family'] == family for q in positives), exposed_new=sum(q['family'] == family for q in exposed_new))
        if family == 'interval_membership':
            cov['branches'] = dict(collections.Counter('below' if f['rule_inputs']['reading'] < f['rule_inputs']['low'] else 'above' if f['rule_inputs']['reading'] > f['rule_inputs']['high'] else 'at_lower' if f['rule_inputs']['reading'] == f['rule_inputs']['low'] else 'at_upper' if f['rule_inputs']['reading'] == f['rule_inputs']['high'] else 'inside' for f in ff))
        elif family == 'conditional_negation':
            cov['branches'] = dict(collections.Counter('disabled' if f['rule_inputs']['disabled'] else 'quota_insufficient' if f['rule_inputs']['available_quota'] < f['rule_inputs']['minimum_quota'] else 'allowed' for f in ff))
        elif family == 'set_membership':
            cov['branches'] = dict(collections.Counter('pass' if f['rule_inputs']['requested'] in f['rule_inputs']['allowed'] else 'fail' for f in ff))
        elif family == 'time_window':
            cov['completion_days'] = dict(collections.Counter((f['rule_inputs']['start_minute'] + f['rule_inputs']['duration_minute']) // 1440 for f in ff))
        elif family == 'tiered_cost':
            cov['branches'] = dict(collections.Counter('above_included' if f['rule_inputs']['weight_kg'] > f['rule_inputs']['included_kg'] else 'within_included' for f in ff))
        elif family == 'inventory_replenishment':
            cov['minimum_positive_gap'] = min(f['rule_inputs']['target'] - f['rule_inputs']['stock'] for f in ff)
        coverage[family] = cov
    collision_histogram = dict(collections.Counter(q.get('answer_collision_source_intent_count') for q in positives))
    answer_to_facts = collections.defaultdict(list)
    for f in facts:
        answer_to_facts[f['expected_answer']].append(f)
    collisions = [dict(answer=answer, fact_count=len(ff), different_complete_facts=[dict(intent_id=f['intent_id'], family=f['family'], rule_inputs=f['rule_inputs']) for f in ff]) for answer, ff in answer_to_facts.items() if len(ff) > 1]
    input_hashes_after = {name: sha((DATA / name).read_bytes()) for name in input_hashes_before}
    check(input_hashes_before == input_hashes_after, 'input_files_unchanged_during_audit', 'file')
    summary = dict(status='PASS_BOUNDED_EXPOSED_V4_CORPUS' if not failures else 'FAIL', corpus_status='V4 already exposed diagnostic; never future-independent', facts=len(facts), anchors=len(anchors), positive_queries=len(positives), exposed_new_queries=len(exposed_new), native_points=len(bank), verified_distinct_fresh_native_points=len(native_ids), verified_templates=len(catalog_counts), native_bank_sha256=bank_sha, failure_count=len(failures), checks=dict(checks), failures=failures, coverage=coverage, positive_answer_collision_histogram=collision_histogram, positives_with_multiple_answer_collision_intents=sum(q.get('answer_collision_source_intent_count', 0) > 1 for q in positives), fresh_independently_verified_distinct_answer_collisions=len(collisions), fresh_facts_participating_in_answer_collisions=sum(c['fact_count'] for c in collisions), native_answer_multiplicity_for_positive_histogram=dict(collections.Counter(native_answer_counts[q['expected_answer']] for q in positives)), native_fresh_scope_variants=len(native_scope_counts), input_sha256=input_hashes_before, input_unchanged=input_hashes_before == input_hashes_after, fingerprint_receipt=fingerprint, no_generator_or_M8_implementation_imported_or_read=True, no_http_go_model_calls=True)
    (OUT / 'counts.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (OUT / 'native-correspondence.jsonl').write_text(''.join(json.dumps(row, ensure_ascii=False, sort_keys=True) + '\n' for row in details), encoding='utf-8')
    (OUT / 'same-answer-different-facts.json').write_text(json.dumps(collisions, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    catalog = []
    names = ['anchor_canonical', 'anchor_training_1', 'anchor_training_2', 'positive_0', 'positive_1', 'exposed_new']
    for family, templates in TEMPLATES.items():
        for index, template in enumerate(templates):
            catalog.append(dict(family=family, form=names[index], row_count=catalog_counts[(family, index)], full_template=template, contract=CONTRACTS[family], footer_is_part_of_complete_contract=True))
    (OUT / 'format-catalog.json').write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k:summary[k] for k in ['status','facts','anchors','positive_queries','exposed_new_queries','native_points','verified_distinct_fresh_native_points','verified_templates','failure_count','positives_with_multiple_answer_collision_intents']}, ensure_ascii=False))
    if failures:
        print(json.dumps(failures[:15], ensure_ascii=False))

if __name__ == '__main__':
    main()
