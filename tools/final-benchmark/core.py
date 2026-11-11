"""M14 benchmark-only contracts, fairness, paths and bounded scheduling."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write_json(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with Path(path).open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')


def path(value):
    """Repository-relative values resolve from source root, never cwd."""
    p = Path(value)
    if p.is_absolute():
        return p.resolve()
    resolved=(ROOT/p).resolve()
    if not resolved.is_relative_to(ROOT):
        raise ValueError('Repository-relative path escapes project root; use an explicit absolute external path')
    return resolved


def positive(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ValueError(name + ' must be finite and positive')


def validate(cfg, bound=True):
    if cfg['schema'] != 'routecache-final-benchmark-v1' or cfg['native']['version'] != '0.13.0':
        raise ValueError('Unsupported configuration or AIPerf version')
    b, g = cfg['topology']['B'], cfg['topology']['G']
    for field in ('engine', 'frontend_replicas', 'frontend_cpu_limit', 'frontend_memory_gib'):
        if b[field] != g[field]:
            raise ValueError('Unfair topology: ' + field)
    if not b['engine']['prefix_caching'] or b['response_cache'] or not g['response_cache']:
        raise ValueError('Require prefix caching on both; response cache B=off/G=on')
    if b['strategy'] not in ('round_robin', 'random') or g['strategy'] != 'dynamic':
        raise ValueError('Invalid B/G strategy')
    if cfg['model'] != cfg['dataset']['model']:
        raise ValueError('Dataset model must match served model alias')
    if cfg['campaign']['rounds'] != 2 or cfg['campaign']['arm_seconds'] != 600:
        raise ValueError('Formal protocol requires two paired rounds of 600 seconds')
    if cfg['campaign']['exact_special']:
        raise ValueError('Exact-only suite is undecided; use explicit exact subcommand, not a silent campaign flag')
    for section, names in {'native': ('workers', 'processors', 'timeout_seconds', 'grace_seconds', 'startup_allowance_seconds'),
                           'campaign': ('budget_seconds', 'warmup_seconds', 'hook_timeout_seconds'),
                           'exploration': ('seconds', 'budget_seconds', 'max_concurrency', 'growth_factor'),
                           'observation': ('interval_seconds', 'http_timeout_seconds', 'minimum_free_gib', 'maximum_output_gib')}.items():
        for name in names:
            positive(cfg[section][name], section + '.' + name)
    if cfg['native']['grace_seconds'] < cfg['native']['timeout_seconds']:
        raise ValueError('Grace must cover request timeout')
    if cfg['exploration']['growth_factor'] <= 1:
        raise ValueError('Growth factor must exceed one')
    if not 0 < cfg['observation']['minimum_coverage'] <= 1 or not 0 < cfg['campaign']['min_success_rate'] <= 1:
        raise ValueError('Invalid coverage/success gate')
    for arm in (b, g):
        if len(arm['urls']) != arm['frontend_replicas']:
            raise ValueError('One URL per frontend replica is required')
        if len(arm['urls'])!=len(set(arm['urls'])):
            raise ValueError('Replica URLs must be distinct')
        for url in arm['urls']:
            u = urlsplit(url)
            if u.scheme not in ('http', 'https') or not u.hostname or u.username or u.password or u.query or u.fragment or u.path not in ('', '/'):
                raise ValueError('Require credential-free base URLs')
    if cfg['campaign']['levels']:
        formal_schedule(cfg['campaign']['levels'], 2)
    if bound:
        if 'BIND_' in json.dumps(cfg):
            raise ValueError('Server identity has not been bound')
        for name in ('prepare_argv', 'verify_argv'):
            if not cfg['lifecycle'][name]:
                raise ValueError('Owned lifecycle adapter required: ' + name)
        if not cfg['observation']['metrics']:
            raise ValueError('Gateway and every backend metrics endpoints must be configured')
        if not cfg['observation']['identity_files'] and not cfg['observation'].get('identity_envs'):
            raise ValueError('Need actual engine/gateway launch configuration identity files')
        required=cfg['observation']['metrics']
        if any(not s.get('required_any') for s in required):
            raise ValueError('Every metric endpoint must declare required metric families')


def formal_schedule(levels, rounds=2):
    if len(levels) != 3 or len(set(levels)) != 3 or any(type(x) is not int or x <= 0 for x in levels) or sorted(levels) != levels:
        raise ValueError('Require three distinct increasing positive integer concurrency levels')
    return [dict(concurrency=c, round=r + 1, role=role, seconds=600)
            for c in levels for r in range(rounds) for role in (('B', 'G') if r % 2 == 0 else ('G', 'B'))]


def can_start(remaining, seconds, grace, overhead, arms=1):
    return remaining >= arms * (seconds + grace + overhead)


def needs_extra(pairs, spread):
    if len(pairs) < 2 or any(p.get('invalid') for p in pairs):
        return True
    for key in ('ttft_gain', 'tpot_gain', 'throughput_gain'):
        values = [p.get(key) for p in pairs]
        if any(v is None for v in values):
            return True
        if min(values) < 0 < max(values) or max(values) - min(values) > spread:
            return True
    return False


def complete_matrix(pairs, levels):
    return all(any(p['concurrency']==c and p['round']==r and not p['invalid'] for p in pairs)
               for c in levels for r in (1,2))
