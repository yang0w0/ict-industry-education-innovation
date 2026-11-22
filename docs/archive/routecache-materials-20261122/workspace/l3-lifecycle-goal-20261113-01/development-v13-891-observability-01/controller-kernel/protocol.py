"""Pure binding/authorization/measurement checks. Import starts no processes or I/O."""
import hashlib
import json
import math
from pathlib import Path

OWNER = '01a1d1f8-f6c1-7b43-888b-d54d3aba4a66'
SIGNER = '01a1d26f-bfb4-7330-a17d-5cbcddcda329'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def checked(record):
    path = Path(record['path'])
    require(sha(path) == record['sha256'], 'artifact drift: ' + str(path))
    return path


def verify_gates(binding):
    public = read(checked(binding['public_result']))
    returned = read(checked(binding['public_return']))
    race = read(checked(binding['race_result']))
    race_return = read(checked(binding['race_return']))
    source = binding['source_zip_sha256']
    require(public['source']['source_zip_sha256'] == source, 'public source mismatch')
    require(public['status'] == 'PASS' and public['functional_gate_passed'] is True,
            'actual public functional gate failed')
    require(public['source_unchanged'] is True and public['SDK_unchanged'] is True,
            'public post identity changed')
    require(public['binaries'] == binding['binaries'], 'public top-level binary mismatch')
    require(public['suites']['passed'] is True and len(public['suites']['rows']) == 10
            and all(row[0] == 'PASS' for row in public['suites']['rows']), 'public suites failed')
    require(public['SDK']['pass'] == 13 and public['SDK']['fail'] == 0, 'SDK gate failed')
    require(public['runtime']['all_job_processes_terminal'] is True, 'public job not terminal')
    require(returned['state'] == 'RELEASED' and returned['original_actor_exited'] is True
            and returned['job_active_processes'] == 0, 'public actual return incomplete')
    require(returned['result_sha256'] == binding['public_result']['sha256'], 'public return result mismatch')
    require(race['status'] == 'PASS' and race['qualified'] is True
            and race['source_unchanged'] is True and race['environment']['CGO_ENABLED'] == '1',
            'actual directed race failed')
    expected_race=binding.get('expected_race_leaves',112)
    require(sum(row['leaf'] for row in race['summaries']) == expected_race
            and sum(row['pass'] for row in race['summaries']) == expected_race
            and all(row['fail'] == row['skip'] == 0 for row in race['summaries']),
            'directed race denominator mismatch')
    require(race_return['state'] == 'RELEASED'
            and race_return['job_active_processes'] == 0
            and race_return.get('original_actor_exited', race_return.get('original_controller_exited')) is True,
            'race actual return incomplete')
    require(race_return['result_sha256'] == binding['race_result']['sha256'], 'race return result mismatch')
    return {'public': 'PASS_AT_EXACT_BOUND_SOURCE', 'directed_race_leaves': expected_race,
            'full_program_race': 'NOT_CLAIMED', 'Redis': 'NOT_VALIDATED'}


def verify_package(root, hash_bank=False):
    root = Path(root)
    manifest = read(root / 'FILES-SHA256.json')
    for name, expected in manifest.items():
        target = (root / name).resolve()
        require(target.is_relative_to(root.resolve()), 'package path escape')
        require(sha(target) == expected, 'package drift: ' + name)
    binding, plan = read(root / 'BINDINGS.json'), read(root / 'PLAN.json')
    for record in binding['external_files'].values():
        checked(record)
    gates = verify_gates(binding)
    require(read(checked(binding['source_map'])) == read(checked(binding['tested_source_map'])),
            'parsed source map mismatch')
    require(len(read(Path(binding['source_map']['path']))) == binding.get('expected_source_files',891), 'source count mismatch')
    for name, record in plan['configs'].items():
        cfg = read(checked(record))
        require(cfg['cache']['l3']['query_memo']['enabled'] is False, 'memo changed during search')
        require(cfg['cache']['l3']['score']['threshold'] == .7
                and cfg['cache']['l3']['score']['margin'] == .06, 'semantic score changed')
    if hash_bank:
        template = Path(binding['bank_template'])
        for name, expected in read(checked(binding['bank_manifest'])).items():
            target = (template / name).resolve()
            require(target.is_relative_to(template.resolve()), 'bank path escape')
            require(sha(target) == expected, 'initial bank drift: ' + name)
    return binding, plan, gates


def validate_ticket(ticket, request, package_root, now):
    root = Path(package_root)
    require(ticket.get('state') == 'GRANTED', 'not a granted ticket')
    require(ticket.get('granted_by_thread') == SIGNER and ticket.get('owner_thread') == OWNER,
            'wrong ticket signer/owner')
    for key in ('single_use', 'no_concurrent_heavy_jobs'):
        require(ticket.get(key) is True, 'missing ' + key)
    for key in ('run_id', 'scope', 'source_zip_sha256', 'source_map_sha256', 'binaries',
                'arm_order', 'concurrency', 'dispatch_seconds_per_arm', 'request_drain_seconds',
                'gateway_stop_seconds', 'limits', 'ports', 'full_cfg_sha256'):
        require(ticket.get(key) == request[key], 'ticket scope mismatch: ' + key)
    for key in ('run_kind','step_order','diagnostic_modes','owner'):
        if key in request:require(ticket.get(key)==request[key],'ticket step-kind mismatch: '+key)
    for key, filename in [('plan_sha256', 'PLAN.json'), ('bindings_sha256', 'BINDINGS.json'),
                          ('package_manifest_sha256', 'FILES-SHA256.json'),
                          ('request_sha256', 'NATIVE-TICKET-REQUEST.json')]:
        require(ticket.get(key) == sha(root / filename), 'ticket artifact mismatch: ' + key)
    start, end = ticket.get('not_before_unix'), ticket.get('expires_unix')
    require(type(start) in (int, float) and type(end) in (int, float)
            and math.isfinite(start) and math.isfinite(end) and start <= now < end,
            'ticket outside finite valid time')
    require(end - now >= request['limits']['wall_seconds'], 'ticket lacks complete run/return budget')
    require(ticket.get('nonce') and isinstance(ticket['nonce'], str), 'one-use nonce missing')
    return True


def bind_diagnostic_mode(argv,gateway,env,mode):
    require(mode in ('off','on'),'unknown diagnostic mode')
    if Path(argv[0]).resolve()==Path(gateway).resolve():
        env['MAAS_GATEWAY_ENABLE_L3_DIAGNOSTICS']='1' if mode=='on' else '0'
    return env


def check_bank_payloads(points, owner, now, valid_through, expected=33000):
    """No Qdrant calls here; called on a real runtime scroll before gateway start."""
    groups, heat, expires, created = {}, set(), [], []
    invalid = []
    count = 0
    for point in points:
        count += 1
        p = point.get('payload', {})
        group, expiry, stored = p.get('lifecycle_group'), p.get('expires_at'), p.get('stored_at')
        ok = (p.get('lifecycle_owner') == owner and isinstance(group, str) and bool(group)
              and type(expiry) in (int, float) and math.isfinite(expiry)
              and expiry > valid_through and type(stored) in (int, float)
              and math.isfinite(stored) and stored <= now)
        if not ok:
            invalid.append(point.get('id'))
            continue
        groups[group] = groups.get(group, 0) + 1
        expires.append(expiry)
        created.append(p['stored_at'])
        heat.add((p.get('lifecycle_last_hit_ms'), p.get('lifecycle_frequency'),
                  p.get('lifecycle_frequency_at_ms')))
    result = {'physical_points_scrolled': count, 'valid_groups': len(groups),
              'invalid_count': len(invalid), 'invalid_first16': invalid[:16],
              'min_expiry_unix': min(expires) if expires else None,
              'max_expiry_unix': max(expires) if expires else None,
              'min_stored_unix': min(created) if created else None,
              'max_stored_unix': max(created) if created else None,
              'heat_distinct': len(heat), 'all_one_shard': all(n == 1 for n in groups.values()),
              'weights_identifiable_from_this_scan': len(heat) > 1,
              'valid_through_unix': valid_through}
    require(count == expected and len(groups) == expected and not invalid
            and result['all_one_shard'], 'logical initial bank TTL/owner/group readiness failed: ' + str(result))
    return result


def readiness(stats, expected, eviction):
    """A terminal warmup timeout never grants logical readiness."""
    l3 = stats.get('semantic_l3', {})
    index = l3.get('stage1_index', {})
    life = l3.get('lifecycle', {})
    warm = l3.get('vectorwarm_result')
    logical = index.get('ready') is True and index.get('entries', 0) >= expected
    if eviction:
        logical = logical and life.get('ready') is True
    warm_ready = warm == 'ready' and l3.get('vectorwarm_errors', 0) == 0
    return {'logical_ready': logical, 'warm_ready': warm_ready,
            'admit_load': logical and warm_ready, 'warm_result': warm,
            'warm_errors': l3.get('vectorwarm_errors'), 'index': index, 'lifecycle': life}


def full_request_tpot(rows, field):
    successful = [r for r in rows if r['success']]
    replay = [r for r in successful if r['cache_status'] in ('HIT', 'MERGED')]
    origin = [r for r in successful if r['cache_status'] not in ('HIT', 'MERGED')]
    values = [r.get(field) for r in origin]
    missing = sum(type(x) not in (int, float) or not math.isfinite(x) for x in values)
    return {'successful_business_requests': len(successful), 'replay_zero_requests': len(replay),
            'origin_requests': len(origin), 'missing_origin': missing,
            'mean_ms': sum(values) / len(successful) if successful and not missing else None,
            'unit': 'ms per Mock output work unit; arithmetic mean over complete successful requests',
            'real_model_tokens': 'NOT_CLAIMED'}
