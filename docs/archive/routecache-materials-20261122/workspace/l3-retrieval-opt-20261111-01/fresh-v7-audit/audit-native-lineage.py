"""Static export audit. Never contacts services or reads old heldout files."""
import base64
import collections
import hashlib
import json
import math
from pathlib import Path
import struct
from independent_oracle import render, semantic_key

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent


def sha_file(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for part in iter(lambda: f.read(1024 * 1024), b''):
            h.update(part)
    return h.hexdigest()


def js(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def array_items(path):
    decoder = json.JSONDecoder()
    with path.open(encoding='utf8') as f:
        buf, pos, done = '', 0, False
        while True:
            while pos < len(buf) and buf[pos] in ' \r\n\t[,':
                pos += 1
            if pos < len(buf) and buf[pos] == ']':
                assert not buf[pos+1:].strip() and not f.read().strip()
                return
            try:
                item, end = decoder.raw_decode(buf, pos)
            except json.JSONDecodeError:
                chunk = f.read(1024 * 1024)
                if not chunk:
                    raise ValueError('incomplete native JSON')
                buf, pos = buf[pos:] + chunk, 0
                continue
            yield item
            pos = end


def run():
    failures = []
    records, facts = {}, {}
    training_files = ['corpus-10k-expanded/anchors.jsonl', 'fresh-v4/anchors.jsonl']
    for name in training_files:
        with (ROOT / name).open(encoding='utf8') as f:
            for line in f:
                row = json.loads(line)
                # Deliberately select only training metadata/response, never old question text.
                selected = {k: row[k] for k in ('record_id', 'intent_id', 'family', 'rule_inputs',
                            'expected_answer', 'expected_answer_sha256', 'allowed_scope', 'response')}
                selected['source'] = name
                key = row['record_id']
                if key in records:
                    failures.append(['duplicate_training_record', key])
                records[key] = selected
                fact_id = row['intent_id']
                meta = {k: selected[k] for k in ('intent_id', 'family', 'rule_inputs', 'expected_answer',
                                                'expected_answer_sha256', 'allowed_scope')}
                if fact_id in facts and facts[fact_id] != meta:
                    failures.append(['inconsistent_fact_metadata', fact_id])
                facts[fact_id] = meta
                gold = render(row['family'], row['rule_inputs'])
                if gold != row['expected_answer']:
                    failures.append(['training_math_gt', key])
                if hashlib.sha256(gold.encode()).hexdigest() != row['expected_answer_sha256']:
                    failures.append(['training_answer_sha', key])

    source = json.loads((ROOT / 'epoch-v7/SOURCE-FROZEN.json').read_text(encoding='utf8'))
    lock = json.loads((ROOT / 'epoch-v7/PARAMETERS-LOCK.json').read_text(encoding='utf8'))
    clone_audit = json.loads((ROOT / 'opt_n11000_v4_hnsw32-import-audit.json').read_text(encoding='utf8'))
    origin_audit = json.loads((ROOT / 'opt_n11000_v4-import-audit.json').read_text(encoding='utf8'))
    clone_receipt_path = Path(clone_audit['exact_clone_receipt'])
    clone_receipt = json.loads(clone_receipt_path.read_text(encoding='utf8'))
    export = ROOT / 'opt_n11000_v4_hnsw32-points.json'
    export_sha = sha_file(export)
    asserted_shas = [source['native_export_sha256'], clone_audit['points_export_sha256'],
                     clone_audit['source_points_export_sha256'], clone_receipt['source_export_sha256'],
                     clone_receipt['source_export_sha256_after'],
                     lock['input_sha256'][str(export)]]
    if not all(x == export_sha for x in asserted_shas):
        failures.append(['export_sha_lineage', asserted_shas, export_sha])
    if sha_file(clone_receipt_path) != clone_audit['exact_clone_receipt_sha256']:
        failures.append(['clone_receipt_sha'])
    if sha_file(ROOT / 'opt_n11000_v4_hnsw32-import-audit.json') != source['native_import_audit_sha256']:
        failures.append(['clone_import_audit_sha'])
    if sha_file(ROOT / 'opt_n11000_v4-import-audit.json') != clone_audit['source_import_audit_sha256']:
        failures.append(['origin_import_audit_sha'])
    if not (clone_receipt['confirmed_copied_points'] == clone_receipt['fully_verified_readback_points'] == 33000
            and clone_receipt['missing_points'] == 0 and clone_receipt['source_file_unchanged']
            and clone_receipt['source_canonical_sha256'] == clone_receipt['target_canonical_sha256']
            == clone_audit['canonical_points_sha256'] and clone_audit['complete_id_payload_float32_exact']):
        failures.append(['incomplete_exact_clone_lineage'])

    ids, vector_hashes, seen_records = set(), set(), set()
    point_digest = hashlib.sha256()
    native_by_fact = collections.defaultdict(list)
    point_count = 0
    question_hash_matches = collections.Counter()
    for point in array_items(export):
        point_count += 1
        point_id, payload, vector = point['id'], point['payload'], point['vector']
        if point_id in ids:
            failures.append(['duplicate_native_id', point_id])
        ids.add(point_id)
        if len(vector) != 512 or not all(math.isfinite(float(v)) for v in vector):
            failures.append(['bad_vector', point_id])
            continue
        f32 = struct.pack('<512f', *vector)
        vector_hashes.add(hashlib.sha256(f32).hexdigest())
        # Every ID, entire payload (including original question/profile), and all f32 bytes are bound.
        for blob in (point_id.encode(), js(payload).encode(), f32):
            point_digest.update(struct.pack('<Q', len(blob)))
            point_digest.update(blob)
        response = json.loads(base64.b64decode(payload['value'], validate=True))
        record_id = response['id'].removeprefix('chatcmpl-')
        if record_id not in records:
            failures.append(['native_orphan', point_id, record_id])
            continue
        record = records[record_id]
        if record_id in seen_records:
            failures.append(['training_record_bound_twice', record_id])
        seen_records.add(record_id)
        if response != record['response']:
            failures.append(['native_full_response_mismatch', point_id])
        if response['choices'][0]['message']['content'] != render(record['family'], record['rule_inputs']):
            failures.append(['native_math_gt_mismatch', point_id])
        for field, value in [('tenant_scope', record['allowed_scope']['tenant_id']),
                             ('model_scope', record['allowed_scope']['model']),
                             ('revision_scope', 'opt-r1'), ('knowledge_scope', 'opt-corpus-v1')]:
            if payload.get(field) != hashlib.sha256(value.encode()).hexdigest()[:32]:
                failures.append(['native_scope_mismatch', point_id, field])
        if payload.get('closed_context_free') is not True:
            failures.append(['native_closed_context_free_false', point_id])
        native_by_fact[record['intent_id']].append(point_id)
    if len(records) != 33000 or len(facts) != 11000 or point_count != 33000 or len(vector_hashes) != 33000:
        failures.append(['wrong_counts', len(records), len(facts), point_count, len(vector_hashes)])
    if seen_records != set(records):
        failures.append(['unbound_training_records', len(set(records)-seen_records)])
    if any(len(v) != 3 for v in native_by_fact.values()):
        failures.append(['fact_not_three_native_expressions'])
    metadata = []
    signatures = collections.defaultdict(list)
    for fact_id, fact in facts.items():
        key = semantic_key(fact['family'], fact['rule_inputs'])
        signatures[str(key)].append(fact_id)
        metadata.append(dict(fact, semantic_signature=str(key), native_ids=sorted(native_by_fact[fact_id])))
    (OUT / 'all-11000-fact-metadata.jsonl').write_text(''.join(js(x)+'\n' for x in metadata), encoding='utf8')
    old = [x for x in metadata if not x['intent_id'].startswith('fresh-v4-')]
    fresh = [x for x in metadata if x['intent_id'].startswith('fresh-v4-')]
    oldkeys = {x['semantic_signature'] for x in old}
    freshkeys = {x['semantic_signature'] for x in fresh}
    result = {
        'static_only': True, 'live_service_called': False, 'old_heldout_files_read': False,
        'counts': {'training_rows': len(records), 'facts': len(facts), 'native_points': point_count,
                   'unique_ids': len(ids), 'unique_f32_vectors': len(vector_hashes),
                   'bound_training_rows': len(seen_records), 'distinct_complete_semantic_tasks': len(signatures),
                   'bitwise_duplicate_f32_vectors': point_count-len(vector_hashes)},
        'vector_uniqueness_method': 'Each 512-float vector packed as struct.pack(<512f); SHA256 over the resulting 2048 bytes, independent of native point ID.',
        'extension_task_counts': {
            'original_fact_records': len(old), 'original_distinct_mathematical_tasks': len(oldkeys),
            'fresh_v4_fact_records': len(fresh), 'fresh_v4_distinct_mathematical_tasks': len(freshkeys),
            'fresh_v4_records_aliasing_original_tasks': sum(x['semantic_signature'] in oldkeys for x in fresh),
            'fresh_v4_distinct_truly_new_mathematical_tasks': len(freshkeys-oldkeys),
            'fresh_v4_internal_alias_excess_records': len(fresh)-len(freshkeys)},
        'export_sha256': export_sha,
        'independent_complete_id_payload_512f32_digest': point_digest.hexdigest(),
        'existing_same_sha_exact_clone_lineage': {
            'receipt': str(clone_receipt_path), 'receipt_sha256': sha_file(clone_receipt_path),
            'source_canonical_sha256': clone_receipt['source_canonical_sha256'],
            'target_canonical_sha256': clone_receipt['target_canonical_sha256'],
            'fully_verified_readback_points': clone_receipt['fully_verified_readback_points']},
        'allfacts_metadata_sha256': sha_file(OUT / 'all-11000-fact-metadata.jsonl'),
        'source_training_sha256': {x:sha_file(ROOT/x) for x in training_files},
        'all_checks_pass': not failures, 'failures': failures,
    }
    (OUT / 'native-lineage-receipt.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    run()
