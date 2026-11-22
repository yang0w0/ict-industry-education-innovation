"""Rebuild the single opaque historical request table; no private holdout or services."""
from collections import Counter, defaultdict
import argparse
import csv
import hashlib
import json
from pathlib import Path
import struct
import sys

from protocol import read, require, sha

ROOT = Path(__file__).resolve().parent
WORK = ROOT.parent.parent
OLD = WORK / 'l3-retrieval-opt-20261111-01'
ROUTE = WORK / 'routecache-origin-routing-goal-20261113-01'
BATCH = ROUTE / 'runs/combination-target-01'
SOURCE = WORK / 'routecache-parallel-20261113/e2e/versions/final-replay-guard-v12-891-04/source'
SCOPES = ('tenant_scope', 'model_scope', 'revision_scope', 'knowledge_scope',
          'constraint_scope', 'extra_scope', 'prompt_scope')


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def lines(path, nonjson=None):
    with Path(path).open(encoding='utf-8-sig') as stream:
        for number, line in enumerate(stream, 1):
            if line.strip():
                try:
                    row=json.loads(line)
                except json.JSONDecodeError:
                    if nonjson is None:raise
                    nonjson.append({'path':str(path),'line':number,
                        'raw_line_sha256':hashlib.sha256(line.encode()).hexdigest()})
                    continue
                yield number,row


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',default='attribution-161-03')
    args=parser.parse_args()
    out=(ROOT/args.out).resolve()
    require(out.is_relative_to(ROOT.resolve()) and out!=ROOT.resolve(),'output must stay in this preparation directory')
    out.mkdir(exist_ok=True)
    require(not (out/'REQUESTS.jsonl').exists() and not (out/'SUMMARY.json').exists(), 'completed master table is immutable')
    nonjson=[]
    sources = {}
    def bind(path):
        path = Path(path)
        sources[str(path)] = sha(path)
        return path
    reviewer=WORK/'routecache-parallel-20261113/answer/891-scope-guard-review-01'
    review_receipt=bind(reviewer/'REVIEW-RECEIPT.json')
    require(sha(review_receipt)=='3c60b30ac8f53a938fe540111be1eb5a431f32a7f78fcde43caf00971f1b08b9','review receipt drift')
    for item in read(review_receipt)['payload_files']:
        require(sha(bind(reviewer/item['path']))==item['sha256'],'scope review payload drift')
    recipes=read(reviewer/'PUBLIC-SYNTHETIC-CONTROLS.json')
    require(len(recipes['controls'])==12,'public control denominator changed')
    historical_protocol=read(bind(BATCH/'PROTOCOL.json'))
    historical_archive=historical_protocol['source']['sha256']
    require(historical_archive=='ce9ddd8a1c0dd6ea33e81d8b6d7ccb04ae1680686a6d1846c4f2ee7188617121','historical source declaration drift')
    csv_path = bind(ROUTE / 'analysis/slow-new-gap/slow-repeat-miss.csv')
    require(sha(csv_path) == 'c7ab40d3cbac70ee9eb0d45c25c3c4d9899a6e6a962f77e3a0d3da88a2b6e770', '161 CSV changed')
    with csv_path.open(encoding='utf-8-sig', newline='') as stream:
        selected = list(csv.DictReader(stream))
    require(len(selected) == 161 and len({(x['arm'], x['gateway_id']) for x in selected}) == 161, '161 request identity mismatch')
    positives = defaultdict(list)
    positive_path = bind(OLD / 'final-v7-positive-queries.jsonl')
    for line, row in lines(positive_path):
        require(hashlib.sha256(row['prompt'].encode()).hexdigest() == row['prompt_sha256'], 'public prompt hash mismatch')
        positives[row['prompt_sha256']].append((line, row))
    registry_path = bind(OLD / 'fresh-v6-audit/bank-registry.jsonl')
    registry = {row['intent_id']: (line, row) for line, row in lines(registry_path)}
    native_path = bind(OLD / 'fresh-v6-audit/native-bindings.jsonl')
    native, by_fact = {}, defaultdict(list)
    for line, row in lines(native_path):
        require(str(row['point_id']) not in native, 'duplicate registered point')
        native[str(row['point_id'])] = (line, row)
        by_fact[row['intent_id']].append((line, row))
    point_path = bind(OLD / 'opt_n11000_v4_hnsw32-points.json')
    points = read(point_path)
    require(len(points) == len(native) == 33000, 'full native point denominator mismatch')
    bank_digest = hashlib.sha256()
    payloads, native_checked = {}, Counter()
    for point in points:
        key = str(point['id'])
        require(key in native, 'unregistered native point')
        vector = struct.pack('<512f', *point['vector'])
        n = native[key][1]
        checks = {'point': digest(point) == n['point_canonical_sha256'],
                  'payload': digest(point['payload']) == n['payload_canonical_sha256'],
                  'fp32': hashlib.sha256(vector).hexdigest() == n['fp32_le_sha256']}
        require(all(checks.values()), 'native binding mismatch (opaque ID): ' + digest(key))
        native_checked.update({k: int(v) for k, v in checks.items()})
        bank_digest.update(canonical({'id': point['id'], 'payload': point['payload']}))
        bank_digest.update(b'\n')
        bank_digest.update(vector)
        bank_digest.update(b'\n')
        payloads[key] = point['payload']
    bank_fp = bank_digest.hexdigest()
    require(bank_fp == 'd79991d69af85351ecce40822d06062a093a62960e0225cb546b7bac3280fa6b', 'full bank fingerprint mismatch')
    del points
    semantic_file = bind(SOURCE / 'internal/cache/semantic.go')
    text = semantic_file.read_text(encoding='utf-8-sig').splitlines()
    def line_of(needle):
        return next(i for i, line in enumerate(text, 1) if needle in line)
    source_paths = {'early_reuse_enforce': line_of('result = s.evaluateReuse(parent, q, true'),
        'stage2_admission': line_of('release, ok := s.admitSemanticLookupWorkflowObserved'),
        'regular_search': line_of('found, err := s.searchObserved'),
        'regular_candidate_trace': line_of('"stage1_has_id": plan.CandidateIDs'),
        'candidate_validation': line_of('candidates, slotTally := hybridCandidates'),
        'rerank': line_of('s.timedRerankPoolObserved'),
        'seven_fence_match': line_of('func sameSemanticFence'),
        'scope_construction': line_of('func semanticEntryFrom')}
    facts_by_arm, requests, missing = defaultdict(set), [], Counter()
    for arm in ('06-R1', '07-R1'):
        folder = BATCH / arm
        bank_before_path=bind(folder/'bank-before.json')
        require(read(bank_before_path)['id_payload_float32_sha256']==bank_fp,'historical initial-bank binding mismatch')
        audited_path = bind(folder / 'gateway/requests-audited.json')
        audited = {r['gateway_request_id']: (i, r) for i, r in enumerate(read(audited_path))}
        labels_path, inputs_path = bind(folder / 'labels.jsonl'), bind(folder / 'inputs.jsonl')
        labels = {r['session_id']: (i, r) for i, r in lines(labels_path)}
        raw_inputs = {r['session_id']: (i, r) for i, r in lines(inputs_path)}
        config_path = bind(folder / 'gateway/instance/config.json')
        started_path = bind(folder / 'gateway/instance/started.json')
        config, started = read(config_path), read(started_path)
        log_path = bind(folder / 'gateway/instance/gateway.log')
        wanted = {r['gateway_id'] for r in selected if r['arm'] == arm}
        events = {}
        for line, event in lines(log_path,nonjson):
            rid = event.get('request_id')
            if rid in wanted:
                require(rid not in events, 'duplicate gateway request terminal log')
                events[rid] = (line, event)
        require(set(events) == wanted, 'missing per-request terminal logs')
        for csv_index, selected_row in enumerate(selected, 2):
            if selected_row['arm'] != arm:
                continue
            rid = selected_row['gateway_id']
            ai, audited_row = audited[rid]
            li, label = labels[audited_row['session_id']]
            ii, raw = raw_inputs[audited_row['session_id']]
            require(label['cohort'] == audited_row['cohort'] == 'REPEAT', 'cohort mismatch')
            matches = positives[label['prompt_sha256']]
            require(len(matches) == 1, 'public-positive join missing or ambiguous')
            pi, positive = matches[0]
            fact = positive['source_fact_intent_id']
            require(fact in registry and fact in by_fact, 'source fact lacks registry/native binding')
            facts_by_arm[arm].add(fact)
            ri, reg = registry[fact]
            registered_anchors = {a['record_id']: a['prompt_sha256'] for a in reg['anchors']}
            natives = by_fact[fact]
            require(len(natives) == 3, 'registered fact has unexpected point count')
            for _, n in natives:
                require(registered_anchors.get(n['anchor_record_id']) == n['prompt_sha256'], 'anchor to native point chain mismatch')
            gi, event = events[rid]
            reason = event.get('semantic_reason')
            require(reason == selected_row['final_reason'], 'terminal reason mismatch')
            trace_present = any(k in event for k in ('semantic_stage1_candidate_count',
                    'semantic_candidate_count', 'semantic_score', 'semantic_margin', 'l3_trace'))
            require(not trace_present, 'new historical candidate trace needs explicit review')
            model_name = raw['payload']['model']
            models = [m for m in config['models'] if m['name'] == model_name]
            require(len(models) == 1, 'ambiguous startup model config')
            model = models[0]
            tenant = config['auth']['key_tenants'].get('sk-opt-test-main')
            startup_material = {'tenant_scope': tenant, 'model_scope': model_name,
                'revision_scope': model.get('cache_revision') or model.get('backend_model') or model.get('name'),
                'knowledge_scope': config['cache']['l3'].get('knowledge_revision')}
            scopes = {}
            for scope in SCOPES:
                values = sorted({payloads[str(n['point_id'])].get(scope) for _, n in natives})
                scopes[scope] = {'actual_query_filter': 'UNKNOWN', 'actual_selected_match': 'UNKNOWN',
                    'query_boot_binding': 'STARTUP_BOUND' if startup_material.get(scope) is not None else 'UNKNOWN',
                    'query_material_sha256': digest(startup_material[scope]) if startup_material.get(scope) is not None else None,
                    'profile_initial_bank': 'STARTUP_BOUND',
                    'profile_opaque_scope_values': values,
                    'scope_values_are_not_per_request_runtime_evidence': True}
            steps = {
                'lookup_start_and_join': {'entered': True, 'observed': True, 'outcome': 'PASS'},
                'branch_and_stage1_candidate_ids_rank': {'entered': None, 'observed': False, 'outcome': 'UNKNOWN'},
                'actual_seven_scope_filter_and_candidate_match': {'entered': None, 'observed': False, 'outcome': 'UNKNOWN'},
                'raw_server_candidate_rank': {'entered': None, 'observed': False, 'outcome': 'UNKNOWN'},
                'stage2_admission': {'entered': True if reason == 'stage2_admission_rejected' else None,
                    'observed': reason == 'stage2_admission_rejected',
                    'outcome': 'REJECT' if reason == 'stage2_admission_rejected' else 'UNKNOWN'},
                'embedding': {'entered': None, 'observed': False, 'outcome': 'UNKNOWN'},
                'regular_vector_search_and_filter': {'entered': None, 'observed': False, 'outcome': 'UNKNOWN'},
                'payload_decode_expiry_fence_filter': {'entered': None, 'observed': False, 'outcome': 'UNKNOWN'},
                'candidate_validation': {'entered': None, 'observed': False, 'outcome': 'UNKNOWN'},
                'rerank_score_margin': {'entered': None, 'observed': False, 'outcome': 'UNKNOWN'},
                'reuse_reviewer_RPC': {'entered': None, 'observed': False, 'outcome': 'UNKNOWN'},
                'answer_guard': {'entered': None, 'observed': False, 'outcome': 'UNKNOWN'},
                'lookup_final': {'entered': True, 'observed': True, 'outcome': 'REJECT'},
                'M11_exact_response_store': {'entered': True, 'observed': True,
                    'outcome': 'PASS' if event.get('cache_stored') is True else 'UNKNOWN'},
                'semantic_async_enqueue_Put_index': {'entered': None, 'observed': False, 'outcome': 'UNKNOWN'}}
            require(event.get('request_execution_lookup_joined') is True
                    and event.get('cache_stored') is True, 'historical endpoint observation mismatch')
            missing.update({k: int(v['outcome'] == 'UNKNOWN') for k, v in steps.items()})
            actual_point_hashes = sorted(n['point_canonical_sha256'] for _, n in natives)
            requests.append({'arm': arm, 'opaque_request_id': rid, 'request_identity_sha256': digest([arm, rid]),
                'fact_identity_sha256': digest(fact), 'final_reason': reason,
                'historical_gateway_sha256': started['executable_sha256'],
                'request_payload_sha256': digest(raw['payload']),
                'GT_answer_sha256': hashlib.sha256(positive['expected_answer'].encode()).hexdigest(),
                'GT_source': 'Public final-v7 positive mathematical specification; not upstream generated-answer correctness',
                'registered_fact_sha256': digest(reg), 'registered_fact_pointset_sha256': digest(actual_point_hashes),
                'eligible_runtime_pointset_sha256': None,
                'pointset_role':'Unfiltered registered fact-source set, not per-request eligible or returned candidates',
                'point_count': len(natives), 'full_bank_fingerprint_sha256': bank_fp,
                'provenance_lines': {'csv': csv_index, 'audited_array_index': ai, 'labels': li, 'inputs': ii,
                    'public_positive': pi, 'registry': ri, 'native_binding': [i for i, _ in natives], 'gateway_log': gi},
                'input_files': {'audited': str(audited_path), 'labels': str(labels_path), 'inputs': str(inputs_path),
                    'startup_config': str(config_path), 'startup_process': str(started_path), 'gateway_log': str(log_path)},
                'historical_initial_bank_binding':{'path':str(bank_before_path),'sha256':sha(bank_before_path),
                    'json_pointer':'/id_payload_float32_sha256'},
                'historical_declared_source_zip_sha256':historical_archive,
                'request_model_input_observed_in_config':True,
                'request_parameter_document_sha256':digest({k:v for k,v in raw['payload'].items() if k not in ('model','messages','stream')}),
                'request_parameter_hash_contract':'Public input document only; not production GenerationParams, BuildKey, scope or wire hash',
                'session_evidence_no_context':{'actual_session':'UNKNOWN','actual_evidence':'UNKNOWN',
                    'actual_NoContext_proof':'UNKNOWN','extra_max_ctx_startup_sha256':digest(model.get('max_context')),
                    'extra_max_ctx_is_not_complete_session':True,'prompt_scope_only_system_developer':True},
                'actual_lookup_timing_ns': {k: event.get(k) for k in ('semantic_overlap_lookup_start_elapsed_ns',
                    'semantic_overlap_lookup_done_elapsed_ns', 'request_execution_lookup_finished_elapsed_ns')},
                'known_first_endpoint': 'Actual semantic lookup timestamps/join observation',
                'known_last_endpoint': reason, 'earliest_unknown': 'branch selection/stage1 candidate IDs, ranks, eligibility and seven actual filter values',
                'seven_scope_evidence': scopes, 'steps': steps,
                'candidate_rank': None, 'candidate_filter_rejection': 'UNKNOWN', 'candidate_score_margin': 'UNKNOWN',
                'guard_subcause': 'UNKNOWN', 'admission_subcause': 'UNKNOWN',
                'startup_answer_guard': 'ABSENT_IN_CONFIG' if config['cache']['l3'].get('answer_guard') is None else 'PRESENT_NOT_RUNTIME_PROOF',
                'startup_reuse_shadow': {'enabled': config['cache']['l3']['reuse_shadow']['enabled'],
                                         'mode': config['cache']['l3']['reuse_shadow']['mode']},
                'canonical891_source_mapping_only': source_paths,
                'canonical891_early_reuse_enforce_warning': 'Separate enforced reuse path can bypass regular1624/1641 search trace. Missing regular trace does not mean no recall or no execution.',
                'safe_recoverable_hit': 'UNKNOWN', 'candidate_trace_observed': False})
    require(Counter(x['arm'] for x in requests) == {'06-R1': 81, '07-R1': 80}, 'arm request denominator mismatch')
    require(Counter(x['final_reason'] for x in requests) == {'reuse_unproved': 158, 'stage2_admission_rejected': 3}, 'reason denominator mismatch')
    require([len(facts_by_arm[a]) for a in ('06-R1', '07-R1')] == [71, 70]
            and len(set.union(*facts_by_arm.values())) == 103
            and len(set.intersection(*facts_by_arm.values())) == 38, 'fact denominator mismatch')
    step_summary = {}
    for step in requests[0]['steps']:
        counts = Counter(r['steps'][step]['outcome'] for r in requests)
        step_summary[step] = {'request_denominator': 161,
            'requests_entered_observed': sum(r['steps'][step]['entered'] is True for r in requests),
            'requests_with_observation': sum(r['steps'][step]['observed'] for r in requests),
            'requests_pass': counts['PASS'], 'requests_reject': counts['REJECT'], 'requests_unknown': counts['UNKNOWN'],
            'distinct_fact_denominator': 103,
            'facts_with_enter_observation': len({r['fact_identity_sha256'] for r in requests if r['steps'][step]['entered'] is True}),
            **{'facts_with_' + status.lower() + '_request': len({r['fact_identity_sha256'] for r in requests
                if r['steps'][step]['outcome'] == status}) for status in ('PASS', 'REJECT', 'UNKNOWN')},
            'fact_counts_can_overlap': True}
    table_path = out / 'REQUESTS.jsonl'
    table_path.write_text(''.join(canonical(row).decode() + '\n' for row in requests), encoding='utf-8')
    save(out / 'INPUTS-SHA256.json', sources)
    summary = {'status': 'HISTORICAL161_OPAQUE_CHAIN_RECOMPUTED_NO_NEW_NATIVE',
        'requests': 161, 'requests_by_arm': dict(Counter(r['arm'] for r in requests)),
        'facts_by_arm': {k: len(v) for k, v in facts_by_arm.items()}, 'distinct_facts': 103, 'overlap_facts': 38,
        'reasons': dict(Counter(r['final_reason'] for r in requests)), 'step_counts': step_summary,
        'full_bank': {'points': 33000, 'point_payload_fp32_checks_pass': dict(native_checked), 'fingerprint_sha256': bank_fp,
                      'method': 'In original point-export order, canonical{id,payload}+LF+512 little-endian float32+LF. All33000 canonical point/payload/fp32 hashes independently checked against native-bindings.'},
        'table': {'path': str(table_path), 'sha256': sha(table_path), 'rows': len(requests)},
        'input_manifest_sha256': sha(out / 'INPUTS-SHA256.json'), 'script_sha256': sha(Path(__file__)),
        'errors': 0, 'missing_required_chain_links': 0,
        'non_json_log_lines':nonjson,
        'unobservable_step_request_counts': dict(missing),
        'seven_scope_runtime_observed_requests': {scope: 0 for scope in SCOPES},
        'scope_status_semantics': 'Public request inputs/startup config and initial bank are bindings, not per-query M8 filters or selected-candidate matches. No tenant/model/revision/context/constraints/answers/request plaintext emitted.',
        'source_vs_runtime': 'All request endpoints belong to historical a78aa build-v5; canonical891 source locations are counterfactual source correspondence only.03/888 and separate oldv7 functional probes do not become891 measurements.',
        'historical_declared_source_zip_sha256':historical_archive,
        'independent_scope_review':{'path':str(review_receipt),'sha256':sha(review_receipt),
            'public_controls':12,'all_product_oracles':'NOT_RUN','input_hash_contract':'Review input document, not production BuildKey/scope/wire hash'},
        'source_caveats':['Regular1641 candidates are after payload/expiry/fence filtering, not raw server rank.',
            'FenceRejected also includes payload decoding failure; it is not per-ID fence proof.',
            'revision_scope is effective CacheRevision/BackendModel/Name, not backend_identity_generation.',
            'Complete GenerationParams, Extra.max_ctx, system/developer prompt and Session/Evidence/NoContext remain distinct.',
            'stage2_admission_rejected and reuse_admission_rejected are separate reason names.'],
        'limits': ['candidate rank/filter/guard/admission subcause and safe recoverable hits UNKNOWN',
                   'initial point presence does not prove active runtime index freshness or successful async Put',
                   'same fact repeated requests are not independent fact samples',
                   '158reuse_unproved may use independent enforced reuse path; never reclassify as failed normal recall',
                   'no Go/services/network/native or private792/GT read'],
        'observation_followup': 'Existing evidence lacks branch and actual candidate/filter observations. If needed, one separately signed same891 observation-off/on reverse-order diagnostic with identical original inputs is justified only after exact observation facility/overhead/scope masking review; it cannot be smuggled into current four-arm ticket.'}
    save(out / 'SUMMARY.json', summary)
    print(json.dumps({k: summary[k] for k in ('status', 'requests', 'facts_by_arm', 'distinct_facts', 'overlap_facts', 'reasons', 'errors', 'missing_required_chain_links')}))


if __name__ == '__main__':
    main()
