"""Source attribution and field mapping only; no runtime or financial action."""
import copy
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OLD = ROOT.parent / 'quota-comparability'
RESOURCE = ROOT.parent / 'resource-readiness' / 'MEASUREMENT-OWNERSHIP-INTERFACE.json'
PINS = {}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path, expected):
    assert digest(path) == expected, str(path)
    PINS[str(path)] = expected
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write(name, value):
    (ROOT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def verify(adaptation, cfg):
    assert adaptation['status'] == 'FIELD_MAPPING_ONLY_PENDING_NEW_JOINT_OWNER'
    assert adaptation['compiler_sets_inclusion_or_charge_policy'] is False
    assert adaptation['resource_source_is_new_financial_authorization'] is False
    assert adaptation['units']['bytes_are_additive_with_seconds'] is False
    assert adaptation['units']['wall_or_issue_seconds_are_quota_charge'] is False
    assert adaptation['units']['currency_unknown_blocks_authorized_engineering'] is False
    assert adaptation['physical_interval_policy']['parent_count_per_actual_interval'] == 1
    assert adaptation['physical_interval_policy']['arm_refs_are_additional_charges'] is False
    assert all(x['actual_value'] is None for x in adaptation['proposed_record_mapping'])
    assert len(adaptation['proposed_record_mapping']) == 12
    assert cfg['public_functional_CFG_family']['runtime_active_endpoint_count'] is None
    assert cfg['public_functional_CFG_family']['effective_decode_guard'] is None
    assert cfg['public_functional_CFG_family']['explicit_decode_guard_present_as_relayed'] is False
    assert cfg['functional_gate_equals_engineering_R0_pair'] is False
    assert cfg['cross_CFG_performance_or_resource_subtraction_allowed'] is False
    assert cfg['engineering_capacity_diag_pair']['formal_DG_authority'] is False
    assert cfg['engineering_capacity_diag_pair']['G0_reference']['sha256'] == '657f04d5f77b2a96c9a0fe123cf46cf7d22249433f81ecedfccef7eacfb59d79'
    assert cfg['final_joint_formal_DG_frozen_by_this_supplement'] is False


def main():
    assert not (ROOT / 'DELIVERY.json').exists(), 'Immutable supplement already published'
    delivery = read(OLD / 'DELIVERY.json', 'fa0f9b91e75608b93459d4bc3511b0bc159f2ab899c9547e0e1cda9649103908')
    manifest = read(OLD / 'FILES-SHA256.json', delivery['manifest_sha256'])
    assert len(manifest) == 19
    for name, sha in manifest.items():
        assert digest(OLD / name) == sha, name
    read(OLD / 'COMPARABILITY-MATRIX.json', manifest['COMPARABILITY-MATRIX.json'])
    read(OLD / 'MEASUREMENT-CONTRACT.json', manifest['MEASUREMENT-CONTRACT.json'])
    context = read(OLD / 'ROUTING-SOURCE-CONTEXT.json', manifest['ROUTING-SOURCE-CONTEXT.json'])
    resource = read(RESOURCE, '3dfb29e6c60b1207a00ebf9369d6447aacaa567b70b93abfc57b3be083352211')
    (ROOT / 'RESOURCE-INTERFACE-AS-READ.json').write_bytes(RESOURCE.read_bytes())
    assert digest(ROOT / 'RESOURCE-INTERFACE-AS-READ.json') == PINS[str(RESOURCE)]
    mappings = [
        ('parent_window_key', 'matrix.shared_processes/clocks; MEASUREMENT-CONTRACT.dependency_attribution', 'Real owning window/batch key; no proposed ID promoted to actual event'),
        ('process_instance_key', 'matrix.shared_processes; owner instance receipt', 'PID + creation FILETIME/equivalent domain + image path/SHA + role; PID alone insufficient'),
        ('scope_refs', 'matrix.prime/shared_processes; owner parent/arm reference chain', 'Arms reference the parent identity; never add the same interval again'),
        ('same_physical_interval_owner', 'MEASUREMENT-CONTRACT.dependency_attribution', 'Exactly one declared parent for one actual physical interval'),
        ('actual_started', 'MEASUREMENT-CONTRACT.clock_fields.startup_started plus instance start receipt', 'Actual instance start in declared clock domain; no receipt-mtime/start+elapsed fabrication'),
        ('actual_terminal', 'MEASUREMENT-CONTRACT.clock_fields.services_stopped/stdio_released/actual_window_returned', 'Distinct actual instance terminal, stdio closure and window return; one cannot substitute for another'),
        ('clock_domain', 'MEASUREMENT-CONTRACT.clock_rules/clock_id/UTC/monotonic_ns', 'Same-domain monotonic delta; record UTC alignment uncertainty and creation-time domain'),
        ('prime_health_cleanup_inclusion', 'matrix.prime/clocks; owning scope/quota protocol', 'Owner must explicitly include/exclude prime, readiness/health/control RPC and cleanup in parent policy; currently null'),
        ('quota_applicability_source', 'matrix.quota_authority; FREEZE-TEMPLATE.current_quota_scope_rule_sha256', 'Exact current owner rule/user decision and candidate/scope binding; not an interface-generated approval'),
        ('quota_charge_seconds', 'CONDITIONAL-BUDGET.current_required_quota_seconds', 'Only proven applicable quota-unit charge; issue or wall is not a substitute'),
        ('currency_amount', 'CONDITIONAL-BUDGET.monetary_amount/currency', 'Only actual applicable supplier contract/usage/invoice when real spend requires settlement'),
        ('identity_extensions_required', 'matrix.shared_processes; future owner record schema', 'Carry image path/SHA, role, creation clock/domain and start/terminal source receipts alongside proposed minimal record')]
    adaptation = {
        'status': 'FIELD_MAPPING_ONLY_PENDING_NEW_JOINT_OWNER',
        'resource_source': {'path': str(RESOURCE), 'sha256': PINS[str(RESOURCE)],
            'producer_owner_from_lead': '01a1d356-9c11-77a0-9a3b-4a2cebde4bcd',
            'source_status': resource['status'], 'finance_owner_field_in_source': resource['finance_owner_thread'],
            'local_exact_copy': 'RESOURCE-INTERFACE-AS-READ.json'},
        'base19_delivery_sha256': PINS[str(OLD / 'DELIVERY.json')],
        'source_record_fields': list(resource['proposed_record']),
        'units': {'source_units_verbatim': resource['units'], 'bytes_are_additive_with_seconds': False,
            'host_backing_namespace_bytes_double_added': False, 'RAM_point_bytes_are_currency_or_quota': False,
            'wall_or_issue_seconds_are_quota_charge': False, 'currency_unknown_blocks_authorized_engineering': False},
        'process_identity_required_from_source': resource['process_identity_required'],
        'physical_interval_policy': {'parent_count_per_actual_interval': 1, 'arm_refs_are_additional_charges': False,
            'signal_or_child_wall_added_to_already_included_parent': False,
            'independently_restarted_physical_instances_remain_distinct': True},
        'proposed_record_mapping': [{'resource_field': key, 'base_preparation_target': target,
            'binding_rule': rule, 'actual_value': None} for key, target, rule in mappings],
        'compiler_sets_inclusion_or_charge_policy': False, 'resource_source_is_new_financial_authorization': False,
        'current_rule_amount_available_balance_currency': None,
        'C64_protected1030_independent': resource['C64_protected1030_independent'],
        'current_actual_user_spend_or_transfer_decisions': [],
        'implementation_scope': 'Schema/field mapping only; no collector/adapter/runtime implementation or formal binding'}

    cfg = {
        'status': 'SOURCE_SCOPE_ATTRIBUTION_ONLY_NOT_CFG_FREEZE',
        'attribution': {'kind': 'VALIDATION_LEAD_RELAY_OF_COORDINATOR_ACTUAL_CHECK',
            'source_thread_id': '01a1d4a5-a285-7a91-ba62-c3b0d6c07853', 'date_asia_shanghai': '2026-11-14',
            'direct_raw_functional_CFG_read_by_this_compiler': False,
            'raw_joint_CFG_paths_SHAs_not_supplied_in_this_dispatch': True},
        'public_functional_CFG_family': {'names_as_relayed': ['DEFAULT', 'HANDLER', 'MARGINAL'],
            'base_as_relayed': '891 public functional CFG', 'MARGINAL_derives_from': 'DEFAULT',
            'queue_setting_as_relayed': .10, 'weights_descriptor_as_relayed': '10weights',
            'configured_endpoint_count_as_relayed': 3, 'runtime_active_endpoint_count': None,
            'explicit_decode_guard_present_as_relayed': False, 'effective_decode_guard': None,
            'exact_raw_CFG_paths': None, 'exact_raw_CFG_SHAs': None,
            'claims_not_inferred': ['Absent explicit decode_guard does not prove effective false.',
                'Configured three endpoints do not prove three active runtime backends.']},
        'engineering_capacity_diag_pair': {
            'G0_reference': context['engineering_references_as_received']['G0_full_CFG'],
            'queue_setting_as_relayed': .15, 'weights_descriptor_as_relayed': '6weights',
            'decode_guard_as_relayed': True, 'configured_endpoint_count_as_relayed': 8,
            'pair_preparer': 'Existing L3/route line via validation leader; not this compiler',
            'derivation': 'Both off/on configurations must derive from exact full G0 657f04d5…',
            'must_hold_fixed': ['same final build', 'same input/initial bank identity', 'actual effective argv',
                'all remaining complete CFG fields', 'resources/clock/denominator definitions'],
            'allowed_difference': 'Only preregistered capacity/diag off-on flag(s) within that exact engineering comparison',
            'actual_pair_build_bank_argv_freeze': None, 'formal_DG_authority': False},
        'functional_gate_equals_engineering_R0_pair': False,
        'cross_CFG_performance_or_resource_subtraction_allowed': False,
        'final_joint_formal_DG_frozen_by_this_supplement': False,
        'source900_full_CFG_workload_backend_banks_actualN_hardbound': 'PENDING_OR_UNKNOWN_AS_BEFORE',
        'old19_UNKNOWN_financial_and_performance_boundaries_changed': False,
        'current_new_performance_cost_or_resource_numbers': None}
    verify(adaptation, cfg)
    negatives = [
        ('wall_as_charge', lambda a, c: a['units'].update(wall_or_issue_seconds_are_quota_charge=True)),
        ('duplicate_parent_interval', lambda a, c: a['physical_interval_policy'].update(parent_count_per_actual_interval=2)),
        ('absence_inferred_false', lambda a, c: c['public_functional_CFG_family'].update(effective_decode_guard=False)),
        ('functional_equals_G0_pair', lambda a, c: c.update(functional_gate_equals_engineering_R0_pair=True)),
        ('cross_CFG_subtraction', lambda a, c: c.update(cross_CFG_performance_or_resource_subtraction_allowed=True)),
        ('interface_as_financial_grant', lambda a, c: a.update(resource_source_is_new_financial_authorization=True))]
    for name, mutate in negatives:
        a, c = copy.deepcopy(adaptation), copy.deepcopy(cfg)
        mutate(a, c)
        try:
            verify(a, c)
        except AssertionError:
            continue
        raise AssertionError(name)
    write('INTERFACE-ADAPTATION.json', adaptation)
    write('CFG-SCOPE-ATTRIBUTION.json', cfg)
    write('SOURCE-PINS.json', {'pins': PINS, 'base19_manifest_sha256': PINS[str(OLD / 'FILES-SHA256.json')],
        'base19_payload_files_hash_verified_unchanged': 19, 'old_packages_written_or_resealed': False,
        'raw_bank_labels_792_or_live_ledger_opened': False})
    write('VALIDATION.json', {'status': 'PASS', 'base19_payload_SHA_verified': 19,
        'source_pins_verified': len(PINS), 'exact_resource_copy_SHA_verified': True,
        'mapped_resource_record_fields': len(resource['proposed_record']), 'additional_identity_extension_mapping': 1,
        'negative_controls_rejected': [name for name, _ in negatives],
        'runtime_or_product_validation': 'NOT_RUN_NOT_AUTHORIZED', 'financial_actions': 0})
    (ROOT / 'HANDOFF.md').write_text(
        '# 配额可比性准备补充01\n\n'
        '本补充仅记录资源接口映射与CFG源归因，原19文件SHA全部核对，未重编、回写或重封。\n\n'
        '资源接口3dfb29e6…由9c11形成，仍待新joint owner审阅。bytes、RAM点值、wall、issue、可证quota秒、货币分列；PID+creation domain+image SHA/role/start/actual terminal共同确定实例，同一物理区间归一个parent，arm与signal引用不重复相加。prime/health/control/cleanup包含政策和额度适用来源仍待owner，不由编制者设定。\n\n'
        '组长转述总协调实核：DEFAULT/HANDLER/MARGINAL(DEFAULT派生)属于891公共功能CFG，queue0.10/10weights/3配置端点、无显式decode_guard。这里只保存转述归因，原CFG路径/SHA未随消息提供；无显式字段不推断有效false，配置端点数不推断实际backend数。\n\n'
        '工程G0为657f04d5…完整CFG，queue0.15/6weights/decode_guard true/8配置端点。功能门不等于工程R0 pair；既有L3/route线需从精确G0派生capacity/diag off-on，固定同build/bank/actual argv及其余CFG。不得跨CFG减性能或资源，不构成正式D/G冻结或授权。\n\n'
        '原19包的全部UNKNOWN、USER_ONLY财权、C641030独立和货币不阻断授权工程边界不变。无Go/native/HTTP/扫描/正式臂/792/记账/扣款/退款/转拨；当前没有新的用户财务决定。\n', encoding='utf-8')
    files = {p.name: digest(p) for p in sorted(ROOT.iterdir()) if p.is_file() and p.name not in ['FILES-SHA256.json', 'DELIVERY.json']}
    write('FILES-SHA256.json', files)
    write('DELIVERY.json', {'status': 'SOURCE_ATTRIBUTION_INTERFACE_MAPPING_SUPPLEMENT_ONLY',
        'base19_delivery_sha256': PINS[str(OLD / 'DELIVERY.json')], 'base19_unchanged': True,
        'payload_files': len(files), 'manifest_sha256': digest(ROOT / 'FILES-SHA256.json'),
        'key_files': {name: files[name] for name in ['INTERFACE-ADAPTATION.json', 'CFG-SCOPE-ATTRIBUTION.json', 'VALIDATION.json']},
        'new_joint_owner_binding': 'PENDING', 'new_formal_DG_or_financial_authorization': False,
        'performance_available_quota_currency': 'UNKNOWN', 'new_runtime_or_financial_actions': 0})
    assert all(digest(OLD / name) == sha for name, sha in manifest.items())
    assert all(digest(ROOT / name) == sha for name, sha in files.items())
    print(json.dumps({'status': 'PASS', 'payload_files': len(files), 'base19_unchanged': True,
        'negative_controls_rejected': len(negatives), 'delivery_sha256': digest(ROOT / 'DELIVERY.json'),
        'manifest_sha256': digest(ROOT / 'FILES-SHA256.json'),
        'key_files': json.loads((ROOT / 'DELIVERY.json').read_text(encoding='utf-8'))['key_files']}))


if __name__ == '__main__':
    main()
