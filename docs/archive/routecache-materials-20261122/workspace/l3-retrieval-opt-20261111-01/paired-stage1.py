"""Interleaved comparison of functionally equivalent stage1 implementations."""
from collections import defaultdict
import json
import harness as h
from experiment import run

options=json.loads((h.OUT/'calibration-v4-extended-quality-selection.json').read_text(encoding='utf-8'))['selection']['options']
groups=defaultdict(list)
for row in h.lines(h.OUT/'corpus-1k/train-queries.jsonl'):
    if row.get('expected_l3_hit'):groups[row['family']].append(row)
rows=[]
for index,family in enumerate(sorted(groups)):rows.extend(groups[family][:7 if index<4 else 6])
summary=[]
for index,version in enumerate(('before','after','after','before')):
    exe=h.OUT/'bin'/('pre-index-optimization-gateway.exe' if version=='before' else 'candidate-gateway.exe')
    result=run(f'paired-stage1-{index+1}-{version}','opt_n10000_v3',rows,executable=exe,**options)
    stats=result['cache_after']['semantic_l3']
    summary.append(dict(version=version,binary_sha256=h.sha(exe),result=result['groups']['ALL'],
        stage=stats['stage'],skips=stats['skips'],failures=stats['failures'],timeouts=stats['timeouts']))
h.save(h.OUT/'paired-stage1-summary.json',summary)
