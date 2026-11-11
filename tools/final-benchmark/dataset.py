"""Deterministic synthetic facts with calculable answer oracles; no private prompts."""
from __future__ import annotations

import gzip
import hashlib
import json
import random
from pathlib import Path

import core

SYSTEM = ('你是资源规划助手。只根据题目给出的数值计算，不引入外部事实。'
          '输出一个JSON对象，result字段为计算结果整数，reason字段简要解释计算过程。'
          '不输出Markdown围栏，不添加其它字段。')
TASKS = [
    ('存储预算', '每天产生{a}GB日志，保留{b}天，保存{c}份副本，总共需要多少GB存储？', lambda a,b,c: a*b*c),
    ('请求总量', '有{a}个实例，每个实例每秒完成{b}条请求，连续运行{c}秒，总共完成多少条请求？', lambda a,b,c: a*b*c),
    ('剩余容量', '系统总容量为{a}个槽位，已占用{b}个，又释放{c}个，当前还有多少个空闲槽位？', lambda a,b,c: a-b+c),
    ('费用预算', '每台服务器每小时费用为{a}元，租用{b}台，连续运行{c}小时，总费用为多少元？', lambda a,b,c: a*b*c),
]
LEADS = ['请计算：', '帮我核算以下资源需求：', '针对下面的场景给出计算结果：', '我需要核对这项预算：',
         '请根据这些条件回答：', '这是一道容量规划题：', '请完成以下计算任务：', '按题目条件算一下：']
ENDS = ['请列明计算依据。', '请简述运算过程。', '请说明数值如何得到。', '请简要解释你的结果。',
        '请在reason中解释算式。', '请用简洁的理由说明。', '请写出计算逻辑。', '请核对结果后回答。']


def fact(index):
    task = index % len(TASKS)
    # Each task's operand tuple is unique. Not a repeated prompt plus a fake ID.
    a, b, c = 80 + index * 3, 2 + index % 29, 1 + index % 7
    name, text, compute = TASKS[task]
    return name, text.format(a=a, b=b, c=c), compute(a,b,c)


def build(cfg, index, intent, variant=0, kind='new'):
    name, text, answer = fact(index)
    if variant:
        # Meaning-preserving presentation changes; finite pool checked before generation.
        n = variant - 1
        lead, end = LEADS[n % len(LEADS)], ENDS[(n // len(LEADS)) % len(ENDS)]
        styles = ['请以整数给出result。', 'result必须为整数。', '请把答案整数放进result字段。',
                  '将计算所得整数作为result的值。', '使用JSON中的result记录整数结果。',
                  '最终数值写入result，类型为整数。', '答案用result整数表示。', '在result中返回计算后的整数。',
                  'result字段填写最终整数答案。', '请返回整数类型的result。', '请确保result是计算后的整数。',
                  '计算结果使用整数result返回。', '把最终整数结果填入result。', '用result保存最终整数。',
                  '最后请在result给出整数答案。', 'result只填写计算得到的整数。']
        suffix = styles[(n // (len(LEADS)*len(ENDS))) % len(styles)]
        emphasis = ['', '请严格使用题目给出的条件。', '所有运算均以题面事实为准。', '请不要加入未给出的假设。'][n // 1024]
        text = lead + text + end + suffix + emphasis
    tier = index % len(cfg['output_tokens'])
    copies = cfg['context_copies'][tier]
    context = '\n'.join(f'规则{i+1}：此处只做{name}的给定条件算术，单位按题目，禁止猜测额外负载。' for i in range(copies))
    payload = {'model': cfg['model'], 'messages': [{'role':'system', 'content': SYSTEM},
               {'role':'user', 'content': context + '\n' + text}], 'temperature':0, 'top_p':1,
               'max_tokens':cfg['output_tokens'][tier], 'stream':True, 'stream_options':{'include_usage':True}}
    label = {'kind':kind, 'intent_id':intent, 'answer':answer, 'length_tier':tier,
             'max_tokens':payload['max_tokens'], 'input_chars':sum(len(m['content']) for m in payload['messages'])}
    return payload, label


def anchors(cfg):
    for i in range(cfg['anchor_count']):
        yield f'anchor-{i}', build(cfg, i, f'anchor-{i}', kind='seed')


def records(cfg, workload='main', blocks=None):
    blocks = cfg['blocks'] if blocks is None else blocks
    count = cfg['anchor_count']
    if count <= 0 or blocks <= 0 or (blocks * 9 + count - 1) // count > 4096:
        raise ValueError('Semantic variant pool exhausted; increase anchors, never cycle prompts')
    base = dict(anchors(cfg))
    novel=list(range(count,count+blocks*10))
    random.Random(cfg['seed']).shuffle(novel)
    for block in range(blocks):
        # Every complete 20-request block has exactly 45/5/50 (or optional 50/50).
        for slot in range(20):
            if slot % 2 == 1:
                idx = novel[block * 10 + slot // 2]
                yield build(cfg, idx, f'new-{idx}', kind='new')
            elif workload == 'exact' or slot == 18:
                idx = (block * 10 + slot // 2) % count
                p, label = base[f'anchor-{idx}']
                yield p, dict(label, kind='exact')
            else:
                ordinal = block * 9 + slot // 2
                idx, version = ordinal % count, ordinal // count + 1
                yield build(cfg, idx, f'anchor-{idx}', variant=version, kind='semantic')


def payload_hash(payload):
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def prepare(cfg, target, blocks=None):
    target = Path(target)
    target.mkdir(parents=True, exist_ok=False)
    manifest = {'schema':'routecache-dataset-v1', 'config':cfg, 'classification':'synthetic-public',
                'semantic_claim':'same supplied arithmetic facts and result, not an L3 acceptance guarantee'}
    for name in ('seed', 'main', 'exact'):
        rows = (item for _, item in anchors(cfg)) if name == 'seed' else records(cfg, name, blocks)
        paths = [target / (name + '.jsonl.gz'), target / (name + '.labels.jsonl.gz')]
        hashes = [hashlib.sha256(), hashlib.sha256()]
        n = 0
        # Deterministic gzip: no embedded filename or wall-clock timestamp.
        with paths[0].open('xb') as f, paths[1].open('xb') as l:
            with gzip.GzipFile(fileobj=f, mode='wb', mtime=0) as out, gzip.GzipFile(fileobj=l, mode='wb', mtime=0) as labels:
                for p, label in rows:
                    label = dict(label, payload_sha256=payload_hash(p), index=n)
                    for stream, obj, h in ((out,p,hashes[0]), (labels,label,hashes[1])):
                        line = (json.dumps(obj, ensure_ascii=False, separators=(',',':')) + '\n').encode()
                        stream.write(line)
                        h.update(line)
                    n += 1
        manifest[name] = {'rows':n, 'sha256':hashes[0].hexdigest(), 'labels_sha256':hashes[1].hexdigest(),
                          'gzip_sha256':core.sha(paths[0]), 'labels_gzip_sha256':core.sha(paths[1])}
    core.write_json(target / 'manifest.json', manifest)
    return manifest


def verify(target):
    target = Path(target)
    m = json.loads((target / 'manifest.json').read_text(encoding='utf-8'))
    for name in ('seed','main','exact'):
        for label in (False, True):
            p = target / (name + ('.labels' if label else '') + '.jsonl.gz')
            if core.sha(p) != m[name]['labels_gzip_sha256' if label else 'gzip_sha256']:
                raise ValueError('Frozen input compressed hash mismatch: ' + p.name)
            h = hashlib.sha256()
            n = 0
            with gzip.open(p,'rb') as stream:
                for line in stream:
                    h.update(line)
                    n += 1
            if n != m[name]['rows'] or h.hexdigest() != m[name]['labels_sha256' if label else 'sha256']:
                raise ValueError('Frozen input decoded identity mismatch')
    return True


def unpack(source, target):
    verify(source)
    target = Path(target)
    target.mkdir(parents=True, exist_ok=False)
    for name in ('seed','main','exact'):
        for suffix in ('.jsonl', '.labels.jsonl'):
            with gzip.open(Path(source) / (name + suffix + '.gz'),'rb') as src, (target / (name + suffix)).open('xb') as dst:
                while chunk := src.read(1024*1024):
                    dst.write(chunk)
