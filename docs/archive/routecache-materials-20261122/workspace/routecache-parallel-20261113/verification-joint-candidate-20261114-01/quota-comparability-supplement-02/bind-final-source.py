"""Pin final source metadata/functional CFGs; do not qualify or execute product."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent
PRODUCT = BASE.parent / 'answer' / 'joint-candidate-891-893-892-c07-01'
PINS = {}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path, expected):
    assert sha(path) == expected, str(path)
    PINS[str(path)] = expected
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write(name, value):
    (ROOT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def ref(path):
    return {'path': str(path), 'sha256': PINS[str(path)]}


def differences(before, after, pointer=''):
    if isinstance(before, dict) and isinstance(after, dict):
        rows = []
        for key in sorted(set(before) | set(after)):
            here = pointer + '/' + key.replace('~', '~0').replace('/', '~1')
            if key not in before:
                rows.append({'pointer': here, 'before_state': 'ABSENT', 'after': after[key]})
            elif key not in after:
                rows.append({'pointer': here, 'before': before[key], 'after_state': 'ABSENT'})
            else:
                rows.extend(differences(before[key], after[key], here))
        return rows
    if type(before) is type(after) and before == after:
        return []
    # Arrays are atomic, matching the author's declared complete-CFG diff convention.
    return [{'pointer': pointer, 'before': before, 'after': after}]


def main():
    assert not (ROOT / 'DELIVERY.json').exists(), 'Published supplement is immutable'
    old_packages = []
    for name, expected in [
        ('quota-comparability', 'fa0f9b91e75608b93459d4bc3511b0bc159f2ab899c9547e0e1cda9649103908'),
        ('quota-comparability-supplement-01', '2a85532efe0709c7c56461b44de0f58321a6fa2a59959ca6b7bdf15f910cac1f')]:
        folder = BASE / name
        delivery = read(folder / 'DELIVERY.json', expected)
        manifest = read(folder / 'FILES-SHA256.json', delivery['manifest_sha256'])
        assert all(sha(folder / key) == value for key, value in manifest.items())
        old_packages.append({'directory': str(folder), 'delivery_sha256': expected, 'payloads_verified_unchanged': len(manifest)})
    receipt_path = PRODUCT / 'FINAL-CANDIDATE-RECEIPT.json'
    receipt = read(receipt_path, 'f48521fd6919a4b114cfa923ddb7b8056114214aee8960cf146a9a55ff938297')
    index = read(PRODUCT / 'FILES-SHA256.json', 'e7fc9de7ff20487a0d275c7dd2e436b41b015851d62c0a61c1b0d2d60816cc59')
    source_map_path = PRODUCT / 'delivery' / 'FILES-SHA256.json'
    source_map = read(source_map_path, 'a7795759ad72a2b90750b8b5b1cd10c8e89ed493acee33585b19bfe5ced57e64')
    review_path = BASE / 'PRODUCT-INTAKE-INDEPENDENT-REVIEW-01.json'
    review = read(review_path, 'd3902114c9b9c8aa561722fbad6558d6c4fb5cf16b4ca3fde688d27548b4abbb')
    assert len(index) == 970 and len(source_map) == receipt['source_files'] == 900
    go_module_keys = sum(key.endswith('.go') or key in ['go.mod', 'go.sum'] for key in source_map)
    assert go_module_keys == review['product_Go_and_root_module_files'] == 516
    assert review['final_author_receipt'] == ref(receipt_path)
    assert review['source_map'] == ref(source_map_path)
    assert review['source_zip'] == receipt['source_zip']
    assert review['package_index_sha256'] == PINS[str(PRODUCT / 'FILES-SHA256.json')]
    assert receipt['joint_binary'] == {'state': 'NOT_BUILT', 'sha256': None}
    assert review['binary'] == 'NOT_BUILT' and review['formal_admission'] is False
    read_product = lambda name: read(PRODUCT / name, index[name])
    bindings = read_product('CONFIG-BINDINGS.json')
    lineage = read_product('configs/LINEAGE-CORRECTION.json')
    pairing = read_product('configs/PAIRING-CONTRACT.json')
    declared = read_product('configs/FIELD-DIFFS.json')
    dependencies = read_product('DEPENDENCY-INPUT-WORKLOAD-BINDINGS.json')
    reference891 = read_product('inputs/configs/891-PUBLIC-REFERENCE.json')
    cfgs = {name: read_product('configs/' + name) for name in bindings['complete_CFGs']}
    assert len(cfgs) == 4
    for name, expected in bindings['complete_CFGs'].items():
        assert expected == index['configs/' + name]
    default = cfgs['DEFAULT-CFG.json']
    handler = cfgs['HANDLER-CFG.json']
    off = cfgs['CAPACITY-FUNCTIONAL-OFF.json']
    on = cfgs['CAPACITY-FUNCTIONAL-ON.json']
    checked_diffs = {}
    for key, before, after, expected_count in [
        ('default_vs_891', reference891, default, 4), ('handler_vs_default', default, handler, 55),
        ('capacity_OFF_vs_default', default, off, 1), ('capacity_ON_vs_OFF', off, on, 1)]:
        actual = differences(before, after)
        assert sorted(actual, key=lambda r: r['pointer']) == sorted(declared[key], key=lambda r: r['pointer'])
        assert len(actual) == expected_count
        checked_diffs[key] = expected_count
    cfg_rows = []
    for name, cfg in cfgs.items():
        routing = cfg['routing']
        row = {'name': name, 'file': ref(PRODUCT / 'configs' / name),
            'family': '891_PUBLIC_FUNCTIONAL_DERIVED_NOT_FORMAL_G0',
            'queue_weight': routing['weights']['queue'], 'weight_key_count': len(routing['weights']),
            'configured_endpoint_count': sum(len(m['endpoints']) for m in cfg['models']),
            'explicit_decode_guard_present': 'decode_guard' in routing,
            'effective_decode_guard': None, 'actual_runtime_endpoints_or_argv': None,
            'normal_CFG_loader_run': bindings['normal_CFG_loader_run']}
        assert row['queue_weight'] == .10 and row['weight_key_count'] == 10
        assert row['explicit_decode_guard_present'] is False
        assert row['configured_endpoint_count'] == (1 if name == 'HANDLER-CFG.json' else 3)
        cfg_rows.append(row)
    assert pairing['actual_joint_argv_or_normalized_CFG_observed'] is False
    assert receipt['functional_configs_are_engineering_R0'] is False
    intake = {'status': 'FINAL_SOURCE_AUTHOR_METADATA_RECEIVED_AND_HASH_PINNED_NOT_BUILT_NOT_RUN',
        'supersedes_only': 'Prior preparation author/source-delivery pending items; original snapshots remain immutable.',
        'final_author_receipt': ref(receipt_path), 'source_map': ref(source_map_path),
        'package_index': ref(PRODUCT / 'FILES-SHA256.json'), 'lead_independent_review': ref(review_path),
        'sole_product_writer_as_recorded': receipt['sole_product_writer'],
        'source_zip_recorded_in_both_receipts': receipt['source_zip'],
        'source_zip_opened_or_rehashed_this_supplement': False,
        'metadata_population_verified_here': {'source_map_entries': 900, 'Go_and_module_map_keys': 516, 'package_index_entries': 970},
        'lead_review_evidence_not_reperformed_here': {
            'product_zip_tree_map_files_verified': review['product_zip_tree_map_files_verified'],
            'exact_component_map_pins_verified': review['exact_component_map_pins_verified'],
            'selected_input_exact_bytes_verified': review['selected_input_exact_bytes_verified'],
            'state': review['state']},
        'binary': receipt['joint_binary'], 'native_qualification': 'NOT_RUN',
        'Go_build_runtime_qualification': review['Go_syntax_type_build_runtime_race'],
        'prior_qualification_transferred': False, 'formal_admission': False,
        'W1_public_original_from_lead_review': review['W1_public_original'],
        'E2E_W1_blocked_by_this_finance_supplement': False}
    write('FINAL-SOURCE-INTAKE.json', intake)
    write('FUNCTIONAL-CFG-BINDINGS.json', {'status': 'EXACT_FUNCTIONAL_CFGS_RECEIVED_NOT_FORMAL_DG_CFG_FREEZE',
        'rows': cfg_rows, 'config_bindings': ref(PRODUCT / 'CONFIG-BINDINGS.json'),
        'lineage_correction': ref(PRODUCT / 'configs/LINEAGE-CORRECTION.json'),
        'declared_diffs': ref(PRODUCT / 'configs/FIELD-DIFFS.json'), 'independently_checked_atomic_array_diff_counts': checked_diffs,
        'pairing_contract': ref(PRODUCT / 'configs/PAIRING-CONTRACT.json'),
        'new_precision_vs_supplement01_relay': 'Final HANDLER has one configured fixture endpoint; DEFAULT/capacity-OFF/capacity-ON each have three. The earlier family-level relay remains a historical attribution, not a substitute for these exact CFGs.',
        'engineering_G0_reference_only': lineage['engineering_reference'],
        'engineering_G0_generated_here': False, 'functional_pass_equals_engineering_R0_pair': False,
        'cross_CFG_performance_resource_subtraction_allowed': False,
        'planned_argv_is_actual_argv': False})
    write('GAP-DELTA.json', {'status': 'PARTIAL_SOURCE_GAP_CLOSED_REMAINING_GATES_UNCHANGED',
        'closed_subitems': ['Actual sole-author final source receipt/source map/ZIP identity now received.',
            'Exact four public-functional CFG paths/SHAs and declared full-CFG difference identities now supplied.'],
        'still_pending': ['Joint binary remains NOT_BUILT; independent product/runtime and native qualification NOT_RUN.',
            'Engineering R0/G0 comparison freeze remains owned by existing L3/route line.',
            'Formal D/G complete CFG/backend/workload/bank/seed/token/error/TPOT and realized-distribution freeze.',
            'Formal native export quantile/population/units definition by actual owner; linear P99 remains an offline arithmetic proposal.',
            'Final native adapter/raw witness chain, actual argv/dependency/closure clocks and resources.',
            'Actual current quota applicability/available-funds proof and any required runtime authorization.'],
        'dependency_metadata': ref(PRODUCT / 'DEPENDENCY-INPUT-WORKLOAD-BINDINGS.json'),
        'public_functional_fixture_is_formal_workload': False,
        'old_binaries_reused_to_qualify_new_source': False,
        'C64_protected1030_independent': True, 'currency_and_current_available_quota': None,
        'historical66072_replayed': False, 'USER_ONLY_financial_authority': True,
        'current_user_spend_or_transfer_decisions': [],
        'currency_UNKNOWN_blocks_authorized_E2E_W1': False,
        'new_Go_native_HTTP_scan_formal_792_or_financial_actions': 0})
    write('SOURCE-PINS.json', {'pins': PINS, 'old_packages': old_packages,
        'read_scope': 'Known final JSON metadata, immutable indexes and complete functional CFGs only.',
        'raw_source_tree_ZIP_bank_input_body_labels_792_or_live_ledger_read': False,
        'prior_packages_modified': False})
    write('VALIDATION.json', {'status': 'PASS', 'metadata_source_pins': len(PINS),
        'source_and_total_index_populations': [900, 970], 'Go_module_manifest_keys': 516,
        'complete_functional_CFG_SHA_verified': 4, 'declared_atomic_array_diffs_verified': checked_diffs,
        'prior_payloads_SHA_verified_unchanged': [19, 7],
        'binary_or_runtime_tests': 'NOT_RUN_NOT_AUTHORIZED', 'new_financial_actions': 0})
    (ROOT / 'HANDOFF.md').write_text(
        '# 最终作者元数据接收补充02\n\n'
        '已按SHA读取最终回执f48521fd…、源码清单a7795759…(900项/516 Go+module键)、总索引e7fc9de7…(970项)及组长独立审d3902114…。ZIP 3e875e40…只引用两份收据共同绑定的身份，本补充未打开ZIP、重扫源码树或重做组长900树/ZIP、四componentmap、898原字节复核。\n\n'
        '作者待交更新为精确已收；四份功能CFG原件SHA及4/55/1/1声明差异已核对。最终HANDLER为1配置端点，DEFAULT及capacity功能OFF/ON各3，均queue0.10/10weights且无显式decode_guard；有效默认与实际argv仍未观测。此为对补充01族级转述的精化，原封包不改。功能CFG仍非657f工程G0，禁止跨CFG减性能/资源。\n\n'
        'binary仍NOT_BUILT，原Go/runtime/native资格NOT_RUN。正式D/G workload、adapter、quantile/population/units、资源与当前quota仍待真实owner；linear P99仅离线提案。原19+7 payload SHA全部不变，USER_ONLY及C641030独立边界不变。本补充不阻E2E W1，不启动Go/native/HTTP/扫描/正式臂/792或财务动作。\n', encoding='utf-8')
    files = {p.name: sha(p) for p in sorted(ROOT.iterdir()) if p.is_file() and p.name not in ['FILES-SHA256.json', 'DELIVERY.json']}
    write('FILES-SHA256.json', files)
    write('DELIVERY.json', {'status': 'FINAL_SOURCE_INTAKE_SUBSUPPLEMENT_ONLY_NOT_QUALIFICATION',
        'payload_files': len(files), 'manifest_sha256': sha(ROOT / 'FILES-SHA256.json'),
        'key_files': {name: files[name] for name in ['FINAL-SOURCE-INTAKE.json', 'FUNCTIONAL-CFG-BINDINGS.json', 'GAP-DELTA.json', 'VALIDATION.json']},
        'previous19_and7_unchanged': True, 'binary': 'NOT_BUILT', 'native': 'NOT_RUN',
        'formal_DG_or_financial_authorization': False, 'E2E_W1_blocked': False})
    assert all(sha(Path(path)) == expected for path, expected in PINS.items())
    assert all(sha(ROOT / name) == expected for name, expected in files.items())
    print(json.dumps({'status': 'PASS', 'payload_files': len(files), 'source_pins': len(PINS),
        'delivery_sha256': sha(ROOT / 'DELIVERY.json'), 'manifest_sha256': sha(ROOT / 'FILES-SHA256.json'),
        'key_files': json.loads((ROOT / 'DELIVERY.json').read_text(encoding='utf-8'))['key_files']}))


if __name__ == '__main__':
    main()
