"""Offline synthetic retrieval fixtures. No network, model calls, or service startup."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import unicodedata
import uuid

MODEL = 'test-retrieval-opt'
TENANT = 'test-retrieval'
PARAMS = {'temperature': 0, 'max_tokens': 128, 'stream': True}
FAMILIES = ('unit_conversion', 'rectangle_area', 'rectangle_perimeter', 'mixture_ratio',
            'inventory_replenishment', 'tiered_cost', 'interval_membership',
            'time_window', 'conditional_negation', 'set_membership')


def digest(value):
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(value.encode()).hexdigest()


def normalized(text):
    return ''.join(unicodedata.normalize('NFKC', text).casefold().split())


def facts(family, i):
    if family == 'unit_conversion': return {'cm': 2+i}
    if family.startswith('rectangle_'): return {'length': 5+i%37, 'width': 3+i//37}
    if family == 'mixture_ratio': return {'red_ml': 10+i, 'blue_per_red': 2+i%6}
    if family == 'inventory_replenishment':
        stock = 20+i%97
        return {'stock': stock, 'target': stock+50+3*(i//97)}
    if family == 'tiered_cost':
        included = 2+i%3
        return {'base_yuan': 5+i%17, 'included_kg': included,
                'weight_kg': included+1+i//17, 'extra_yuan_per_kg': 2+i%5}
    if family == 'interval_membership':
        low = 2+i
        return {'low': low, 'high': low+10+i%7, 'reading': low+3}
    if family == 'time_window': return {'start_minute': 480+i%120, 'duration_minute': 30+15*(i//120)}
    if family == 'conditional_negation': return {'minimum_quota': 10+i, 'available_quota': 10+i+i%13, 'disabled': False}
    if family == 'set_membership':
        first = 3+4*i
        return {'allowed': [first, first+2, first+5], 'requested': first+2}
    raise ValueError(family)


def changed(family, f):
    f = dict(f)
    if family == 'unit_conversion': f['cm'] += 10000
    elif family.startswith('rectangle_'): f['length'] += 10000
    elif family == 'mixture_ratio': f['red_ml'] += 10000
    elif family == 'inventory_replenishment': f['target'] += 10000
    elif family == 'tiered_cost': f['weight_kg'] += 10000
    elif family == 'interval_membership': f['reading'] = f['high']+1
    elif family == 'time_window': f['duration_minute'] += 10000
    elif family == 'conditional_negation': f['disabled'] = True
    elif family == 'set_membership': f['requested'] = max(f['allowed'])+1
    return f


def clock(minute):
    return f'{minute//60:02d}:{minute%60:02d}'


def answer(family, f):
    if family == 'unit_conversion': return f"换算结果为 {f['cm']*10} 毫米。"
    if family == 'rectangle_area': return f"面积为 {f['length']*f['width']} 平方厘米。"
    if family == 'rectangle_perimeter': return f"周长为 {2*(f['length']+f['width'])} 厘米。"
    if family == 'mixture_ratio': return f"需要蓝颜料 {f['red_ml']*f['blue_per_red']} 毫升。"
    if family == 'inventory_replenishment': return f"需要补货 {f['target']-f['stock']} 件。"
    if family == 'tiered_cost':
        fee = f['base_yuan']+max(0, f['weight_kg']-f['included_kg'])*f['extra_yuan_per_kg']
        return f'运费为 {fee} 元。'
    if family == 'interval_membership':
        verdict = '允许' if f['low'] <= f['reading'] <= f['high'] else '不允许'
        return f"{verdict}：读数 {f['reading']}，允许的闭区间为 [{f['low']}, {f['high']}]。"
    if family == 'time_window':
        end = f['start_minute']+f['duration_minute']
        return f'完成时间为第 {end//1440} 天 {clock(end%1440)}（开始当天为第 0 天）。'
    if family == 'conditional_negation':
        if f['disabled']: return '拒绝操作：账户已停用。'
        return f"允许操作：账户未停用，额度 {f['available_quota']} 满足不少于 {f['minimum_quota']} 的要求。"
    if family == 'set_membership':
        verdict = '通过' if f['requested'] in f['allowed'] else '不通过'
        return f"{verdict}：请求数量 {f['requested']}，允许集合为 {f['allowed']}。"
    raise ValueError(family)


def question(family, f, style):
    if family == 'unit_conversion':
        choices = [f"把 {f['cm']} 厘米换算为毫米，结果是多少？", f"长度为 {f['cm']} 厘米时，用毫米表示应写成多少？",
                   f"请以毫米为单位表示一段 {f['cm']} 厘米长的线段。", f"一根线段长 {f['cm']} 厘米，对应的毫米数是多少？"]
    elif family.startswith('rectangle_'):
        target, unit = ('面积', '平方厘米') if family == 'rectangle_area' else ('周长', '厘米')
        choices = [f"长方形长 {f['length']} 厘米、宽 {f['width']} 厘米，求{target}，单位用{unit}。",
                   f"一个宽 {f['width']} 厘米、长 {f['length']} 厘米的矩形，{target}是多少{unit}？",
                   f"矩形两边分别为 {f['length']} 厘米和 {f['width']} 厘米，请计算它的{target}（{unit}）。",
                   f"若矩形的宽为 {f['width']} 厘米且长为 {f['length']} 厘米，如何用{unit}给出{target}？"]
    elif family == 'mixture_ratio':
        choices = [f"配色时每 1 毫升红颜料需要 {f['blue_per_red']} 毫升蓝颜料。已有 {f['red_ml']} 毫升红颜料，需多少蓝颜料？",
                   f"红与蓝的体积比为 1 比 {f['blue_per_red']}，红颜料取 {f['red_ml']} 毫升，应配蓝颜料多少毫升？",
                   f"按红 1、蓝 {f['blue_per_red']} 的体积配方，使用 {f['red_ml']} 毫升红色时蓝色用量是多少？",
                   f"若蓝颜料体积必须是红颜料的 {f['blue_per_red']} 倍，红色用了 {f['red_ml']} 毫升，要加多少毫升蓝色？"]
    elif family == 'inventory_replenishment':
        choices = [f"仓库现有 {f['stock']} 件货，要补到 {f['target']} 件，需要补货多少件？",
                   f"库存从 {f['stock']} 件增加至 {f['target']} 件，补货量应是多少？",
                   f"目标库存是 {f['target']} 件，当前只有 {f['stock']} 件，还差多少件？",
                   f"已有 {f['stock']} 件可用库存，若希望最终达到 {f['target']} 件，应再购入多少件？"]
    elif family == 'tiered_cost':
        rule = f"首 {f['included_kg']} 千克收 {f['base_yuan']} 元，超出部分每千克另收 {f['extra_yuan_per_kg']} 元"
        choices = [f"运费规则：{rule}。包裹重 {f['weight_kg']} 千克，总运费是多少？",
                   f"一个 {f['weight_kg']} 千克的包裹按“{rule}”计费，需要付多少元？",
                   f"请依此计价：{rule}。重量为 {f['weight_kg']} 千克时费用合计多少？",
                   f"若包裹有 {f['weight_kg']} 千克，且{rule}，请计算最终运费。"]
    elif family == 'interval_membership':
        choices = [f"允许读数的闭区间是 [{f['low']}, {f['high']}]，两端都包含。读数 {f['reading']} 是否允许？请同时给出读数和区间。",
                   f"合格范围含下限 {f['low']} 与上限 {f['high']}，当前为 {f['reading']}，能通过吗？说明当前值及范围。",
                   f"请判断 {f['reading']} 是否落在从 {f['low']} 到 {f['high']} 的含边界范围内，并列出判断所用范围。",
                   f"阈值要求不小于 {f['low']} 且不大于 {f['high']}。实测 {f['reading']} 时是否合格？列明实测值与阈值区间。"]
    elif family == 'time_window':
        start = clock(f['start_minute'])
        choices = [f"任务在第 0 天 {start} 开始，持续 {f['duration_minute']} 分钟，何时完成？请注明天数和时分。",
                   f"从第 0 天 {start} 起计 {f['duration_minute']} 分钟，终止时刻是哪一天几点几分？",
                   f"一项耗时 {f['duration_minute']} 分钟的工作于第 0 天 {start} 启动，求结束的天数及时间。",
                   f"请推算截止时刻：起点为第 0 天 {start}，时长为 {f['duration_minute']} 分钟，答案需含第几天与时分。"]
    elif family == 'conditional_negation':
        state = '已停用' if f['disabled'] else '未停用'
        choices = [f"只有账户未停用且额度不少于 {f['minimum_quota']} 才允许操作。账户{state}，额度为 {f['available_quota']}，是否允许？请说明判断依据。",
                   f"操作要求账户没有停用并且可用额度至少 {f['minimum_quota']}。当前账户{state}、额度 {f['available_quota']}，应批准还是拒绝？说明原因。",
                   f"审批必须同时满足“未停用”和“额度达到 {f['minimum_quota']}”。额度现为 {f['available_quota']}，账户{state}，请判定并解释。",
                   f"若停用账户不能操作，且最低可用额度为 {f['minimum_quota']}，对{state}且额度为 {f['available_quota']} 的账户应作何处理？说明依据。"]
    elif family == 'set_membership':
        values = '、'.join(map(str, f['allowed']))
        choices = [f"只允许这些批量数量：{values} 件。请求 {f['requested']} 件能否通过？回答时列出允许集合。",
                   f"允许批量集合为 {f['allowed']}，此次申请数量 {f['requested']}，是否可接受？给出集合依据。",
                   f"请检查数量 {f['requested']} 是否属于允许集合 {f['allowed']}，并列明判定使用的集合。",
                   f"规则限制批量必须取 {values} 之一，当前为 {f['requested']}，请判断是否通过并注明允许值。"]
    else: raise ValueError(family)
    return choices[style]


def request(prompt, model=MODEL):
    return {'model': model, 'messages': [{'role': 'user', 'content': prompt}], **PARAMS}


def completion(text, identity, created):
    return {'id': 'chatcmpl-'+identity, 'object': 'chat.completion', 'created': created, 'model': MODEL,
            'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': text}, 'finish_reason': 'stop'}],
            'usage': {'prompt_tokens': 24, 'completion_tokens': 16, 'total_tokens': 40}}


def row(family, i, kind, style, f=None, variant=''):
    original = facts(family, i)
    f = original if f is None else f
    intent = family+'-'+digest(original)[:16]
    prompt = question(family, f, style)
    identity = str(uuid.uuid5(uuid.NAMESPACE_URL, 'retrieval-opt/'+intent+'/'+kind+'/'+variant+'/'+digest(f)))
    expected = answer(family, f)
    result = {'record_id': identity, 'intent_id': intent, 'family': family,
              'split': 'heldout' if i%5 == 0 else 'calibration', 'kind': kind,
              'prompt': prompt, 'prompt_sha256': digest(prompt), 'normalized_prompt_sha256': digest(normalized(prompt)),
              'tenant_id': TENANT, 'model': MODEL, 'request_headers': {'X-Tenant-Id': TENANT},
              'request': request(prompt), 'answer_rule': family, 'rule_inputs': f,
              'expected_answer': expected, 'expected_answer_sha256': digest(expected),
              'expected_reference_intent_id': intent, 'allowed_scope': {'tenant_id': TENANT, 'model': MODEL},
              'expected_l3_hit': kind == 'paraphrase', 'allow_same_answer_from_other_intents': True,
              'synthetic': True}
    if kind == 'anchor':
        response = completion(expected, identity, 1794400000+100000*FAMILIES.index(family)+i)
        result['response'] = response
        result['seed_fixture'] = {'request': result['request'], 'response': response,
                                  'content_type': 'application/json; charset=utf-8', 'store_semantic': True}
    elif kind == 'hard_negative':
        result['forbidden_reference_answer_sha256'] = digest(answer(family, original))
        assert expected != answer(family, original)
    return result


def write_jsonl(path, rows):
    with path.open('x', encoding='utf-8', newline='\n') as f:
        for record in rows: f.write(json.dumps(record, ensure_ascii=False, separators=(',', ':'))+'\n')


def build(directory, per_family):
    directory.mkdir(parents=True, exist_ok=False)
    anchors, train, heldout, fences = [], [], [], []
    for family in FAMILIES:
        for i in range(per_family):
            anchor = row(family, i, 'anchor', 0)
            anchors.append(anchor)
            if i%5:
                train += [row(family, i, 'paraphrase', 1), row(family, i, 'hard_negative', 1, changed(family, facts(family, i)))]
            else:
                heldout += [row(family, i, 'paraphrase', 2), row(family, i, 'paraphrase', 3, variant='second'),
                            row(family, i, 'hard_negative', 2, changed(family, facts(family, i))),
                            row(family, i+20000, 'new', 2, variant='unseen')]
            if i < min(5, per_family):
                for fence in ('tenant', 'model', 'model_revision'):
                    probe = row(family, i, 'fence', 3, variant=fence)
                    probe.update(fence=fence, expected_l3_hit=False, allow_same_answer_from_other_intents=False,
                                 execution_prerequisite='Use a separate valid test principal/configured model/revision; 401/403/404 is NOT a successful fence test.')
                    if fence == 'tenant':
                        probe['tenant_id'] = 'test-retrieval-other'
                        probe['request_headers']['X-Tenant-Id'] = probe['tenant_id']
                    elif fence == 'model':
                        probe['model'] = 'test-retrieval-other'
                        probe['request']['model'] = probe['model']
                    else:
                        probe['required_runtime_model_revision'] = 'retrieval-opt-other-revision'
                        probe['execution_prerequisite'] = 'Run against an independently configured different model cache_revision with the same collection; do not invent a request header. Require valid HTTP success.'
                    probe['allowed_scope'] = {'tenant_id': probe['tenant_id'], 'model': probe['model']}
                    fences.append(probe)
    anchor_questions = {a['normalized_prompt_sha256'] for a in anchors}
    anchor_ids = {a['record_id'] for a in anchors}
    assert len(anchor_questions) == len(anchor_ids) == len(anchors)
    assert {r['intent_id'] for r in train}.isdisjoint({r['intent_id'] for r in heldout})
    assert all(r['normalized_prompt_sha256'] not in anchor_questions for r in train+heldout+fences)
    assert {r['normalized_prompt_sha256'] for r in train}.isdisjoint({r['normalized_prompt_sha256'] for r in heldout})
    assert len({r['record_id'] for r in train+heldout+fences}) == len(train+heldout+fences)
    answer_sets = defaultdict(list)
    for a in anchors: answer_sets[a['expected_answer_sha256']].append(a['intent_id'])
    for r in train+heldout:
        r['expected_answer_present_in_corpus'] = r['expected_answer_sha256'] in answer_sets
        if r['kind'] != 'paraphrase':
            r['expected_l3_hit'] = r['expected_answer_present_in_corpus']
            r['judgment_note'] = 'Different answer from the reference anchor is required. A same-scope hit returning the exact correct canonical answer from another anchor is safe, not an FP.'
    collections = {'anchors.jsonl': anchors, 'train-queries.jsonl': train,
                   'heldout-queries.jsonl': heldout, 'fence-queries.jsonl': fences}
    for name, records in collections.items(): write_jsonl(directory/name, records)
    audit = {'schema': 'retrieval-opt-corpus-audit-v1', 'synthetic': True, 'per_family': per_family,
             'model': MODEL, 'tenant': TENANT, 'generation_params': PARAMS,
             'counts': {name: len(records) for name, records in collections.items()},
             'by_family': {family: {name: sum(r['family'] == family for r in records) for name, records in collections.items()} for family in FAMILIES},
             'anchor_unique_questions': len(anchor_questions), 'anchor_unique_ids': len(anchor_ids),
             'anchor_unique_canonical_answers': len(answer_sets),
             'same_answer_multi_intent_groups': sum(len(v)>1 for v in answer_sets.values()),
             'train_heldout_intents_disjoint': True, 'eval_questions_absent_from_anchors': True,
             'train_heldout_questions_disjoint': True, 'hard_negative_answer_differs_from_reference': True,
             'labels': dict(Counter(r['kind'] for r in train+heldout+fences)),
             'vector_status': 'NOT_RUN: real embedding is required via the existing seed API/M8 pipeline. No vectors have been fabricated or duplicated.',
             'required_vector_audit': ['count=anchor count', 'all questions and IDs match manifest', 'finite configured-dimensional vectors', 'hash every vector and fail duplicate vector hashes; never pad or jitter duplicates', 'page to termination, reject repeated offsets', 'scope and expected cached answer match'],
             'evaluation_rules': ['Only anchors.jsonl may be seeded. Never insert train/heldout/fence query text.', 'Train/heldout partitions hold out complete intents; canonical KB anchors for heldout facts exist, but their query rewrites never enter the store.', 'For repeatable quality evaluation restore the same seed-only state or otherwise prevent/query-audit writeback contamination.', 'Score actual HIT answer bytes and scope, not response id/created/usage.', 'Equivalent canonical answers across different anchors are safe when scope is equal; never count metadata-only differences as wrong answers.', 'NEW/hard-negative reference answers differ or are absent; expected_answer_present_in_corpus records legitimate alternate-answer hits.', 'MISS answers from random/echo Mock are not factual ground truth and are not scored as generator accuracy.', 'Fences require configured authenticated scopes and HTTP success; auth/notfound errors are unexecuted cases.', 'Report recall, safe precision, unsafe reuse and latency by family and by heldout/training split; do not force incompatible families to pass.'],
             'sha256': {name: hashlib.sha256((directory/name).read_bytes()).hexdigest() for name in collections},
             'generator_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    (directory/'audit.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    return audit


def legacy(directory):
    directory.mkdir(parents=True, exist_ok=False)
    # These fixed benchmark facts are declared by this fixture, not inferred from live deployment defaults.
    bank = [
        ('S1', '跨副本共享缓存层里的条目，默认会保留多长时间？', ['共享的第二层缓存默认多久过期？', '跨进程共用的缓存条目，默认存活期是多少？', 'L2 共享缓存通常保留多久才失效？'], ['第二级共享缓存默认保存多久？', '多个副本共用的缓存，其默认有效期有多长？'], '共享 L2 缓存条目的默认有效期为 300 秒。'),
        ('S2', '存放嵌入向量的集合，每条记录的向量长度配置成了多少？', ['向量库里一条嵌入有多少维？', '嵌入集合规定每个向量的维度是多少？', '存储问题嵌入时，单条向量包含几个分量？'], ['嵌入向量集合使用多少维的向量？', '一条检索嵌入向量的配置长度是多少？'], '嵌入向量集合的维度为 512。'),
        ('S3', '调用重排接口时，一次最多会带上多少条候选？', ['送给重排器的一批候选最多有几个？', 'reranker 单次可接收的候选条数上限是多少？', '一次重排序最多处理多少个候选文档？'], ['单次调用重排服务的候选文档数量上限是多少？', '每批重排最多允许带几个候选？'], '单次重排请求最多带 8 条候选。'),
        ('S4', '进程内那一级缓存最多允许保留多少个条目？', ['本地 L1 缓存的条目容量上限是多少？', '进程内缓存最多能装几条记录？', '第一级内存缓存最多保存多少个键值条目？'], ['L1 这一层在单进程中能缓存多少条记录？', '单个进程的一级缓存条目数最多是多少？'], '进程内 L1 缓存最多保留 1024 个条目。')]
    seeds, queries = [], []
    for i, (intent, canonical, variations, heldout, expected) in enumerate(bank):
        for j, prompt in enumerate([canonical]+variations):
            identity = str(uuid.uuid5(uuid.NAMESPACE_URL, 'legacy4facts/'+intent+'/'+str(j)))
            response = completion(expected, identity, 1794500000+i*100+j)
            response['usage'] = {'prompt_tokens': 20+j, 'completion_tokens': 10+j, 'total_tokens': 30+2*j}
            seeds.append({'record_id': identity, 'intent_id': intent, 'family': 'legacy4facts', 'prompt': prompt,
                          'request': request(prompt), 'tenant_id': TENANT, 'expected_answer': expected,
                          'expected_answer_sha256': digest(expected), 'response': response,
                          'seed_fixture': {'request': request(prompt), 'response': response, 'content_type': 'application/json; charset=utf-8', 'store_semantic': True}})
        for j, prompt in enumerate(heldout):
            queries.append({'record_id': str(uuid.uuid5(uuid.NAMESPACE_URL, 'legacy4facts/heldout/'+intent+'/'+str(j))),
                            'intent_id': intent, 'family': 'legacy4facts', 'split': 'heldout', 'prompt': prompt,
                            'request': request(prompt), 'tenant_id': TENANT, 'expected_l3_hit': True,
                            'expected_answer': expected, 'expected_answer_sha256': digest(expected)})
    assert {normalized(r['prompt']) for r in seeds}.isdisjoint({normalized(r['prompt']) for r in queries})
    write_jsonl(directory/'train-seeds.jsonl', seeds);write_jsonl(directory/'heldout-queries.jsonl', queries)
    (directory/'audit.json').write_text(json.dumps({'synthetic_fixed_knowledge_not_live_defaults': True,
        'seeds': len(seeds), 'heldout': len(queries), 'same_answer_distinct_metadata_per_intent': True,
        'purpose': 'Four historical intents; multiple prompt profiles share canonical answer but differ id/created/usage. Tests margin behavior without random Mock answer ground truth.'}, indent=2)+'\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--per-family', required=True, type=int, choices=(5, 100, 1000))
    args = parser.parse_args()
    audit = build(args.output.resolve(), args.per_family)
    if args.per_family == 5: legacy(args.output.resolve()/'legacy4facts')
    print(json.dumps({'output': str(args.output.resolve()), 'counts': audit['counts'],
                      'by_family': audit['by_family'], 'vector_status': audit['vector_status']}, ensure_ascii=False))


if __name__ == '__main__': main()
