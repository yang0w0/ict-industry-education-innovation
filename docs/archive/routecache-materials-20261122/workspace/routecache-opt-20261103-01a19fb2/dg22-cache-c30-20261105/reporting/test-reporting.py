"""No-load smoke checks against empty and already-closed old artifacts."""
from pathlib import Path
import importlib.util
import json
import tempfile

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('cache_report', HERE/'report.py')
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)

with tempfile.TemporaryDirectory(prefix='report-fixture-', dir=HERE) as temporary:
    root = Path(temporary)
    empty = report.previous.native_tables(root, root/'nonexistent-campaign')
    assert empty.arm(1, 'full') is None
    plan = report.read(report.BASE/'dg22-c30-20261105/revision-v2/plan.json')
    old = report.previous.native_tables(root, Path(plan['campaign_root']))
    arm = report.report_arm(2, 'C', plan, Path(plan['campaign_root']), root, old)
    assert arm['issued'] == 1541
    assert arm['TPOT_partition_check']['passed']
    assert arm['groups']['DISABLED']['requests'] == 1541
    assert arm['decode_guard']['phase_counts'] == {'fit': 278, 'cal': 253, 'enforce': 1010}
    assert arm['HIT_provenance']['HIT_count'] == 0
    assert arm['acceptance_checks']['HIT_answer_provenance_correct'] is True
    full_root = root/'old-full-fixture'
    full_root.mkdir()
    full_tables = report.previous.native_tables(full_root, report.BASE/'h30')
    full_arm = full_tables.arm(2, 'full')
    with (full_root/'arm-02/requests.csv').open(encoding='utf-8-sig', newline='') as stream:
        full_detail = list(report.csv.DictReader(stream))
    for row in full_detail:
        row['ttft_ms'] = float(row['ttft_ms'])
        row['tpot_ms_per_Mock_unit'] = float(row['tpot_ms_per_Mock_unit'])
    full_groups, check = report.groups(full_detail, full_tables.distribution)
    assert full_arm['issued'] == 1918 and full_groups['HIT']['requests'] == 496 and check['passed']
    full_proof = report.provenance(report.read(Path(full_arm['verification'])), full_detail,
                                   report.read(Path(full_arm['batch'])/'backend-cost-verification.json'), full_root/'arm-02')
    assert full_proof['all_Do_zero'] is True and full_proof['UNKNOWN'] == 496
    result = {'passed': True, 'empty_campaign': True, 'old_closed_requests': arm['issued'],
                      'old_full_requests': full_arm['issued'], 'old_full_HIT': full_groups['HIT']['requests'],
                      'quality': arm['acceptance_checks'], 'new_business_requests': 0}
    report.save(HERE/'reporting-validation.json', result)
    print(json.dumps(result))
