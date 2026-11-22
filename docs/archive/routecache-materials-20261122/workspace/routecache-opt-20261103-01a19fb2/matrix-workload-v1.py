"""Frozen finite random-without-replacement matrix input; importing starts nothing."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import platform
import random

import workload as original
from helpers import ROOT, sha, utc

SEED = 2026110304
MAX_PAIRS = 3000
NEW_INDEX_BASE = 1000000
TIERS = (1, 4, 8, 16, 32, 64)
CAPS = {c: min(600 * c, 6000) for c in TIERS}
ORIGINAL_GENERATOR_SHA256 = '1be7d77222256ed7e3f36da2207410c844ec9244c7e6e25fd1983eecd9cfd870'


def line(value):
    return (json.dumps(value, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8')


def rows():
    if sha(Path(original.__file__)) != ORIGINAL_GENERATOR_SHA256 or sha(original.SOURCE) != original.SOURCE_SHA256:
        raise RuntimeError('Frozen natural grammar or four-prime source changed')
    per_family = MAX_PAIRS // 4
    novel_orders = [random.Random(SEED + 10 + group).sample(range(per_family), per_family) for group in range(4)]
    repeat_orders = [random.Random(SEED + 100 + group).sample(range(8192), per_family) for group in range(4)]
    prime_texts = {original.normalize(json.loads(raw)['prompt']) for raw in original.SOURCE.read_text(encoding='utf-8').splitlines()}
    seen, answers = set(), set()
    for pair in range(MAX_PAIRS):
        group, position = pair % 4, pair // 4
        novel_index = NEW_INDEX_BASE + 4 * novel_orders[group][position] + group
        repeat_index = 4 * repeat_orders[group][position] + group
        novel, facts = original.novel_prompt(novel_index)
        intent, repeat = original.repeat_prompt(repeat_index)
        if facts['expected_integer_answer'] in answers:
            raise RuntimeError('NEW arithmetic answer collision')
        answers.add(facts['expected_integer_answer'])
        for cohort, text, semantic_intent, extra in (
            ('NEW', novel, f'NEW-{facts["operation"]}-{novel_index}', facts),
            ('REPEAT', repeat, intent, {'prime_intent_id': intent}),
        ):
            normalized = original.normalize(text)
            if normalized in seen or normalized in prime_texts:
                raise RuntimeError('Duplicate literal request or prime overlap')
            seen.add(normalized)
            session_id = f'MX1-{cohort}-{pair:06d}'
            payload = {'model': original.MODEL, 'messages': [{'role': 'user', 'content': text}],
                       'temperature': 0, 'max_tokens': 512, 'stream': True}
            request = {'session_id': session_id, 'payload': payload}
            label = {'sequence_index': 2 * pair + (cohort == 'REPEAT'), 'pair_index': pair,
                'session_id': session_id, 'cohort': cohort, 'intent_id': semantic_intent,
                'prompt': text, 'prompt_sha256': hashlib.sha256(text.encode('utf-8')).hexdigest(),
                'generator_seed': SEED, 'NEW_source_index': novel_index if cohort == 'NEW' else None,
                'REPEAT_source_index': repeat_index if cohort == 'REPEAT' else None,
                'semantic_expectation': ('unseen numeric facts requiring a distinct answer' if cohort == 'NEW'
                                         else 'same fixed configuration fact as labelled prime, natural rephrasing'), **extra}
            yield request, label


def lengths(values):
    values = sorted(values)
    def rank(q):
        import math
        return values[max(0, math.ceil(q * len(values)) - 1)]
    return {'n': len(values), 'min': values[0], 'mean': sum(values) / len(values),
            'p50': rank(.5), 'p95': rank(.95), 'p99': rank(.99), 'max': values[-1],
            'quantiles': 'nearest_rank'}


def materialize(directory, count):
    if count not in set(CAPS.values()):
        raise ValueError('Only predeclared finite matrix safety caps are allowed')
    directory = Path(directory).resolve()
    if not directory.is_relative_to(ROOT.resolve(strict=True)) or directory.exists():
        raise ValueError('Only a new task-owned dataset directory may be materialized')
    directory.mkdir(parents=True)
    cohort, intents, operations = Counter(), Counter(), Counter()
    codepoints, encoded_lengths = [], []
    with (directory / 'requests.jsonl').open('xb') as requests, (directory / 'labels.jsonl').open('xb') as labels:
        for ordinal, (request, label) in enumerate(rows()):
            if ordinal >= count:
                break
            requests.write(line(request)); labels.write(line(label))
            cohort[label['cohort']] += 1
            if label['cohort'] == 'REPEAT': intents[label['intent_id']] += 1
            else: operations[label['operation']] += 1
            codepoints.append(len(label['prompt'])); encoded_lengths.append(len(label['prompt'].encode('utf-8')))
    result = {'schema': 'matrix_finite_input_v1', 'at_utc': utc(), 'passed': True,
        'requests': count, 'planned_cohorts': dict(cohort), 'repeat_intents': dict(intents),
        'novel_operations': dict(operations), 'seed': SEED, 'max_master_requests': 6000,
        'cap_by_concurrency': CAPS, 'input_sha256': sha(directory / 'requests.jsonl'),
        'labels_sha256': sha(directory / 'labels.jsonl'), 'generator_sha256': sha(Path(__file__)),
        'original_natural_grammar_sha256': ORIGINAL_GENERATOR_SHA256,
        'four_prime_source_sha256': original.SOURCE_SHA256, 'python_version': platform.python_version(),
        'order': 'NEW then REPEAT; independently seeded per-family random permutations without replacement; native sequential only',
        'NEW_source_index_range': [NEW_INDEX_BASE, NEW_INDEX_BASE + MAX_PAIRS - 1],
        'text_unicode_codepoints': lengths(codepoints), 'text_utf8_bytes': lengths(encoded_lengths),
        'payload': {'model_alias': original.MODEL, 'temperature': 0, 'max_tokens': 512, 'stream': True,
                    'messages': 'one user message; original text unpadded; no UUID/nonce in prompt'},
        'runtime_tokenizer': 'native builtin with use-server-token-count; not a verified Qwen tokenizer',
        'real_Qwen_input_token_length': None, 'context_limit_not_input_length': True,
        'actual_Mock_output_units': {'minimum': 20, 'maximum': 80, 'SSE_body_unit_group': 8,
                                     'units_are_real_model_tokens': False},
        'timed_window': '60s native issuance + separately reported drain; request count is a safety cap, never an early-pass condition',
        'actual_cohort_ratio': 'report every issued/completed category; do not trim, refill or equalize timed tails',
        'limitations': ['This is a finite Mock matrix pool, not the independent formal holdout.',
            '50/50 planned input is not50% observed HIT; NEW mistaken reuse independently fails correctness.',
            'Arithmetic labels identify distinct facts; Mock responses are not asserted arithmetically correct.',
            'Native first-reached request cap before60s makes the window invalid; never cycle the pool.',
            'Counts and actual output lengths can differ between timed D/O arms.']}
    (directory / 'workload-audit.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--concurrency', type=int, choices=TIERS, required=True)
    args = parser.parse_args()
    result = materialize(ROOT / f'matrix-001/data/c{args.concurrency:03d}', CAPS[args.concurrency])
    print(json.dumps({k: result[k] for k in ('passed', 'requests', 'planned_cohorts', 'input_sha256', 'labels_sha256')}))
