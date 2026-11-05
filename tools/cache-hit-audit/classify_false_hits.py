#!/usr/bin/env python3
"""判定实验报告里的「NEW 误命中」是语义缓存缺陷，还是输入池重叠导致的精确缓存命中。

用法：
    python tools/cache-hit-audit/classify_false_hits.py <实验目录>

参数 <实验目录> 需包含：
    warm.jsonl                       预热轨迹（每行含 i/kind/prompt/expected_l3_hit）
    measured.jsonl                   计量轨迹
    <组名>/measured/requests.csv     逐请求记录（含 kind/cache_status/cache_layer）

输出：
- NEW 且 HIT/MERGED 的条数，按 cache_layer 拆分（L2 精确命中 vs L3 语义命中）
- 这些请求的 prompt 文本是否出现在预热阶段
- 计量阶段 NEW 请求文本的重复情况

判定依据：只有 cache_layer=L3 的 NEW 命中才是语义缓存误命中；
L2 命中来自精确键匹配，若其输入文本在预热阶段出现过，说明是预热与计量
共用输入池造成的重叠，不应记为缓存正确性缺陷。
"""
import csv
import json
import os
import sys
from collections import Counter


def load_jsonl(path):
    rows = []
    with open(path, encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    base = sys.argv[1]

    warm = load_jsonl(os.path.join(base, 'warm.jsonl'))
    measured_rows = load_jsonl(os.path.join(base, 'measured.jsonl'))
    measured = {r['i']: r for r in measured_rows}

    # 找到第一组含 requests.csv 的 arm
    csv_path = None
    for name in sorted(os.listdir(base)):
        cand = os.path.join(base, name, 'measured', 'requests.csv')
        if os.path.isfile(cand):
            csv_path = cand
            break
    if csv_path is None:
        print('找不到 <组名>/measured/requests.csv')
        return 2

    with open(csv_path, newline='', encoding='utf-8') as fh:
        rows = list(csv.DictReader(fh))

    hits = [r for r in rows
            if r.get('kind') == 'new' and r.get('cache_status') in ('HIT', 'MERGED')]

    print('CSV: %s' % csv_path)
    print('计量请求 %d 条；NEW 且 HIT/MERGED %d 条' % (len(rows), len(hits)))
    print('NEW 命中的 cache_layer 分布: %s'
          % dict(Counter(r.get('cache_layer') for r in hits)))
    print('  → L3 才是语义缓存误命中；L2 是精确缓存命中')

    warm_texts = {w.get('prompt') for w in warm if w.get('prompt')}
    warm_kinds = Counter(w.get('kind') for w in warm)
    print('\n预热集 %d 条，kind 分布: %s' % (len(warm), dict(warm_kinds)))

    matched_in_warm = 0
    resolved = 0
    for r in hits:
        try:
            idx = int(r['index'])
        except (KeyError, ValueError):
            continue
        o = measured.get(idx)
        if not o:
            continue
        resolved += 1
        if o.get('prompt') in warm_texts:
            matched_in_warm += 1
    print('可定位到 prompt 的 NEW 命中: %d 条' % resolved)
    print('其中 prompt 文本出现在预热阶段的: %d 条' % matched_in_warm)

    # 计量阶段 NEW 请求文本的重复情况
    new_texts = []
    for r in rows:
        if r.get('kind') != 'new':
            continue
        try:
            o = measured.get(int(r['index']))
        except (KeyError, ValueError):
            continue
        if o and o.get('prompt'):
            new_texts.append(o['prompt'])
    cnt = Counter(new_texts)
    dup = {k: v for k, v in cnt.items() if v > 1}
    print('\n计量阶段 NEW 请求 %d 条，不同文本 %d 个，重复文本 %d 个'
          % (len(new_texts), len(cnt), len(dup)))

    print('\n--- 结论 ---')
    l3_hits = [r for r in hits if r.get('cache_layer') == 'L3']
    if l3_hits:
        print('存在 %d 条 L3 语义误命中，需按缓存正确性缺陷排查。' % len(l3_hits))
    else:
        print('无 L3 语义误命中。')
    if matched_in_warm and matched_in_warm == resolved:
        print('全部 NEW 命中的输入文本都出现在预热阶段 → 输入池重叠，'
              '属精确缓存正常命中，不是缓存缺陷。')
        print('建议：让预热集与计量集的 NEW 文本互斥，或在报告中披露该重叠。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
