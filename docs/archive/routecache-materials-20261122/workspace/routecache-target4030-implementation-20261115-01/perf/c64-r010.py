"""Fresh C64 campaigns using the sealed runner; never overwrite old experiments."""
import argparse
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
IMPL = HERE.parent
WORKSPACE = IMPL.parent
HANDOFF = IMPL / 'handoff-c64'
OWNER = '01a1e0c7-8bf0-7d93-8586-c6238e0378a9'
spec = importlib.util.spec_from_file_location('c64_screen', HERE / 'screen_v2.py')
screen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(screen)
screen.CELLS = [(64, 'OVERALL')]
original_source_arm = screen.source_arm
screen.source_arm = lambda parent, concurrency, scenario, letter: original_source_arm(
    parent, 32 if concurrency == 64 else concurrency, scenario, letter)
KIND = None
FEATURE = None
PAIRS = None


def check_owner():
    state = screen.read(HANDOFF / 'STATE.json')
    assert state['owner_chat']['thread_id'] == OWNER
    assert state['phase'] == 'ACTIVE' and state['handoff']['handoff_complete'] is True
    assert state['task_complete'] is False
    return state


def template(parent, letter):
    return screen.source_arm(parent, 32, 'OVERALL', letter)


def design(stage, threads=16, slots=16, feature=None):
    parent = screen.read(screen.LEGACY / 'manifest.json')
    arms, configs = [], {}
    orders = ['AB', 'BA', 'BA', 'AB'] * (PAIRS // 4)
    assert PAIRS in (4, 8) and len(orders) == PAIRS
    for pair, order in enumerate(orders, 1):
        for position, letter in enumerate(order, 1):
            old = template(parent, letter if KIND == 'initial' else 'B')
            cfg = screen.read(screen.LEGACY / 'configs' / (old['name'] + '.json'))
            for flag in screen.FEATURES.values():
                cfg['cache']['l3'][flag] = False
            cfg['routing']['strategy'] = 'weighted_cost'
            cfg['routing']['ttft_normalize_ms'] = 3000
            cfg['routing']['weights']['tpot'] = 0
            cfg['routing']['log_decisions'] = True
            l3 = cfg['cache']['l3']
            assert l3['score']['threshold'] == .92 and l3['score']['margin'] == .08
            assert l3['max_concurrent_queries'] == l3['vector_store']['search_concurrency'] == 16
            assert l3['sync_budget_ms'] == 100 and l3['acquire_timeout_ms'] == 2
            l3['query_budget_ms'] = 1000
            cfg['routing']['weights']['decode_tokens'] = 0
            cfg['routing']['weights']['concurrency'] = .25
            cfg['routing']['weights']['gpu'] = .10 if letter == 'B' else .25
            arm = copy.deepcopy(old)
            arm.update(name=f'P{pair:02d}_{letter}', concurrency=64, arm=letter,
                reference=f'P{pair:02d}_A' if letter == 'B' else None,
                gateway_binary=str(IMPL / 'bin/gateway-c64-r005.exe'), sequence_global=len(arms) + 1,
                phase=stage, module='OVERALL', block=order, block_index=pair,
                order=position, pair_id=f'C64_R010_{KIND}_{FEATURE or "anchor"}_P{pair:02d}',
                scene_pair_index=pair, title=f'C64 {KIND} {cfg["routing"]["strategy"]} {letter}',
                setting='t16_s16', cpu_threads=16, parallel_slots=16,
                context_tokens_per_slot=256, feature=FEATURE,
                routing_strategy=cfg['routing']['strategy'],
                semantic_flags={k: l3[k] for k in screen.FEATURES.values()})
            assert arm['mode'] == ('direct' if KIND == 'initial' and letter == 'A' else 'dynamic')
            assert (not arm['semantic']) if arm['mode'] == 'direct' else arm['semantic'] and arm['full']
            arms.append(arm)
            configs[arm['name']] = cfg
    return parent, arms, configs, {'t16_s16': screen.runtime_profile(16, 16)}


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def prepare(args):
    check_owner()
    screen.design = design
    screen.prepare(SimpleNamespace(name=args.name, stage='c64-' + KIND,
        gateway=str(IMPL / 'bin/gateway-c64-r005.exe'), source_receipt=str(IMPL / 'source-seal-r005/receipt.json'),
        selection=None, feature=None, supersedes=None))
    root = screen.campaign_path(args.name)
    protocol = screen.read(root / 'protocol.json')
    protocol.update(schema='routecache-c64-r010-v1', round_id='C64-R010', kind=KIND,
        feature='gpu_025_vs_010', pairs=PAIRS, cache_pairs_per_cell=0 if KIND == 'initial' else PAIRS,
        window_pairs=[[f'P{i:02d}_A', f'P{i:02d}_B'] for i in range(1, PAIRS + 1)],
        window_order_rule='AB BA BA AB repeated; fixed before first request',
        owner_chat=OWNER, original_authorization_message_id='01a1df47-7920-7df3-895b-82badbd02ea0',
        authorization_text_sha256='3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89',
        inference={'unit':'whole adjacent A/B window pair', 'method':'two-sided Student t 95% CI on paired percent improvement',
                   'df':PAIRS-1, 't_critical':2.3646242515927844 if PAIRS == 8 else 3.182446305284263,
                   'pooled':'exact rational nearest rank from all successful raw request TTFT; request mean TPOT',
                   'request_level_pseudoreplication':False, 'average_window_p99_as_pooled':False,
                   'multiplicity':'one predeclared joint primary endpoint; both must pass; secondary exploratory'},
        targets={'ttft_p99_gain_percent':40, 'tpot_all_gain_percent':30},
        pass_rule='Same complete version; pooled gains and paired CI lower bounds >=40/30; at least 8 pairs; all separate quality gates PASS.',
        stop_rule='Run every declared window unless runtime/integrity safety failure or user stop; retain all failed windows; no optional stopping or favourable-window selection.',
        final_acceptance_eligible=KIND == 'initial' and PAIRS >= 8,
        scope='fixed generation Mock; only routing.weights.gpu0.25vs0.10 differs; positive sum1.0vs0.85; concurrency0.25/dynamic concurrency_scale/clamp and decode_tokens0 unchanged; sync100, acquire2, weighted_cost/3000/TPOT0/logtrue,16/16 and safety0.92/0.08 fixed; inherited OS scheduling',
        activation='Both gateway arms full cache; coalesce_profiles=false and canonical_rerank_order=false',
        route_observation={'source':'frozen config, actual routing_strategy_mode and route_decision_evidence; exact request backend and original node telemetry; Explain is supplementary only', 'overhead':'identical node telemetry and detailed decision logging in both arms; all observer cost included; observer cost included in both arms; full ON/OFF I/O cost NOT_MEASURED', 'per_pick_scores':'route_decision_evidence enabled equally; exact logged fields verified after run', 'continuous_queue':'UNKNOWN_SAMPLED_ONLY'},
        feature_adoption_rule='Engineering strategy candidate only if both P99 and TPOT paired CI lower >0, P95 and origin TPOT do not regress, request integrity passes and separate quality limits remain explicit. Engineering selection is provisional; any adoption requires fresh same-batch direct RR comparison. Exact retained old binary/log=false increment remains NOT_MEASURED. Candidate query P95 must remain <=50ms in every B window. No final acceptance with factual quality FAIL or cache-source UNKNOWN.',
        affinity={'policy':'inherited OS scheduling; no affinity mutation', 'exclusive_host_cpu_claim':False},
        environment={'GOMAXPROCS':'4','local_cpu_only_semantic_models':True,'threads':16,'slots':16,'context_per_slot':256},
        quality={'request_integrity':'all payload, 128 units, completion, peak C64, NEW reuse and origin audits mandatory',
                 'config_factual_answer':'known FAIL; independently recheck C64 returned text against frozen config, never infer from tags',
                 'cache_source_match':'UNKNOWN unless independently bound to stored answer; NEW=0 alone insufficient',
                 'real_generation_model':'NOT_RUN'},
        cumulative_rule='Recompute from fixed same-batch direct baseline; no percent addition; external q64-01 excluded',
        frozen_input_prefix_note='Timed closed loop consumes different prefix lengths of identical input; whole-system comparison, not request-matched causal effect.')
    screen.save(root / 'protocol.json', protocol)
    manifest = screen.read(root / 'manifest.json')
    manifest.update(schema=protocol['schema'], protocol_sha256=screen.sha(root / 'protocol.json'),
                    owner_chat=OWNER, kind=KIND, feature=FEATURE, pairs=PAIRS)
    manifest['artifacts'][str(Path(__file__))] = screen.sha(__file__)
    manifest['artifacts'][str(HERE / 'c64_r010_analyze.py')] = screen.sha(HERE / 'c64_r010_analyze.py')
    manifest['artifacts'][str(HERE / 'c64_r010_backend.py')] = screen.sha(HERE / 'c64_r010_backend.py')
    manifest['artifacts'][str(HANDOFF / 'rounds/C64-R010/live-signal-qualification.json')] = screen.sha(HANDOFF / 'rounds/C64-R010/live-signal-qualification.json')
    manifest['artifacts'][str(HANDOFF / 'rounds/C64-R010/design-predeclared.json')] = screen.sha(HANDOFF / 'rounds/C64-R010/design-predeclared.json')
    for extra in [HANDOFF/'rounds/C64-R010/qualify_gpu_v2.py', HANDOFF/'rounds/C64-R010/gpu-unit-qualification.json', HANDOFF/'rounds/C64-R010/audit_gpu_source.py', HERE/'c64_r010_decisions.py', HANDOFF/'rounds/C64-R010/audit_load_feedback.py', HANDOFF/'rounds/C64-R010/postprocess.py', HANDOFF/'rounds/C64-R010/run_campaign.py']:
        manifest['artifacts'][str(extra)] = screen.sha(extra)
    import platform
    import psutil
    affinity = dict(protocol['affinity'], cpu_count=os.cpu_count(), platform=platform.platform(),
                    physical_cores=psutil.cpu_count(logical=False), memory_total=psutil.virtual_memory().total,
                    inherited_cpu_affinity=psutil.Process().cpu_affinity(), python=sys.version)
    screen.save(root / 'affinity-policy.json', affinity)
    manifest['affinity_sha256'] = screen.sha(root / 'affinity-policy.json')
    identities = {}
    for letter in ('A', 'B'):
        arm = next(a for a in manifest['arms'] if a['arm'] == letter)
        binary = Path(manifest['bin']) / 'baseline.exe' if arm['mode'] == 'direct' else Path(manifest['gateway_binary'])
        identity = dict(binary=str(binary), binary_sha256=screen.sha(binary),
            source_seal_sha256=manifest['source_snapshot_sha256'],
            baseline_source_sha256='18634895f8bb11a52c6736ea5552896fdcf8bd9a15a051464f2042b776e9ef35',
            config_sha256=manifest['config_sha256'][arm['name']], direct_config_used=False if arm['mode']=='direct' else True,
            runtime_sha256=manifest['runtime_sha256']['t16_s16'], affinity_sha256=manifest['affinity_sha256'],
            protocol_sha256=manifest['protocol_sha256'], inputs_sha256=manifest['inputs_sha256'],
            labels_sha256=manifest['labels_sha256'], primes_sha256=manifest['prime_sha256'],
            mock_sha256=manifest['mock_sha256'], artifacts=manifest['artifacts'],
            concurrency=64, semantic_flags=arm['semantic_flags'], mode=arm['mode'],
            routing_strategy=arm['routing_strategy'], gpu_weight=screen.read(root/'configs'/(arm['name']+'.json'))['routing']['weights']['gpu'], concurrency_weight=screen.read(root/'configs'/(arm['name']+'.json'))['routing']['weights']['concurrency'], positive_weight_sum=sum(v for k,v in screen.read(root/'configs'/(arm['name']+'.json'))['routing']['weights'].items() if k!='prefix_affinity'), decode_tokens_weight=screen.read(root/'configs'/(arm['name']+'.json'))['routing']['weights']['decode_tokens'], effective_decode_tokens_normalize=2048, query_budget_ms=screen.read(root/'configs'/(arm['name']+'.json'))['cache']['l3']['query_budget_ms'], tpot_weight=screen.read(root/'configs'/(arm['name']+'.json'))['routing']['weights']['tpot'], ttft_normalize_ms=screen.read(root/'configs'/(arm['name']+'.json'))['routing']['ttft_normalize_ms'], log_decisions=True)
        identities[letter] = dict(identity, complete_candidate_id=digest(identity))
    screen.save(root / 'identities.json', identities)
    manifest['identities_sha256'] = screen.sha(root / 'identities.json')
    screen.save(root / 'manifest.json', manifest)
    screen.verify_frozen(root, manifest)
    print(json.dumps({'status':'FROZEN_C64_R010', 'root':str(root),'pairs':PAIRS,
                      'protocol_sha256':manifest['protocol_sha256'],
                      'identities':{k:v['complete_candidate_id'] for k,v in identities.items()}},ensure_ascii=False),flush=True)


def run(args):
    check_owner()
    root = screen.campaign_path(args.name)
    manifest = screen.read(root / 'manifest.json')
    assert manifest['owner_chat'] == OWNER
    original_verify = screen.verify_frozen
    def guarded_verify(root, m):
        check_owner()
        original_verify(root, m)
        assert screen.sha(root/'affinity-policy.json') == m['affinity_sha256']
        assert screen.sha(root/'identities.json') == m['identities_sha256']
    screen.verify_frozen = guarded_verify
    screen.run(SimpleNamespace(name=args.name, execute=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['prepare','run'])
    parser.add_argument('--name', required=True)
    parser.add_argument('--kind', choices=['gpu'], default='gpu')
    parser.add_argument('--pairs', type=int, choices=[4,8], default=4)
    args = parser.parse_args()
    KIND, FEATURE, PAIRS = args.kind, 'gpu', args.pairs
    prepare(args) if args.command == 'prepare' else run(args)
