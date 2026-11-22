"""Read-only smoke over existing closed artifacts; no new service or load."""
from pathlib import Path
import csv
import importlib.util
import json
import tempfile

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('followup_report', HERE/'report.py')
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)
with tempfile.TemporaryDirectory(prefix='closed-data-fixture-',dir=HERE) as name:
    output = Path(name)
    old_plan = r.core.read(r.BASE/'dg22-c30-20261105/revision-v2/plan.json')
    tables = r.core.previous.native_tables(output,Path(old_plan['campaign_root']))
    r.ACTIVE_PLAN = old_plan
    arm = r.core.report_arm(2,'C',old_plan,Path(old_plan['campaign_root']),output,tables)
    assert arm['issued'] == 1541 and arm['TPOT_partition_check']['passed']
    assert arm['decode_guard']['anchor_at'] is not None
    assert arm['decode_guard']['accepted_fit_observations'] is None
    assert arm['decode_guard']['accepted_calibration_observations'] is None
    assert arm['decode_guard']['witnessed_fit_samples_lower_bound'] > 0
    assert arm['decode_guard']['training_origin_only_passed'] is True
    full = output/'full'; full.mkdir()
    tables = r.core.previous.native_tables(full,r.BASE/'h30')
    original = tables.arm(2,'full')
    with (full/'arm-02/requests.csv').open(encoding='utf-8-sig',newline='') as stream:
        detail = list(csv.DictReader(stream))
    r.ACTIVE_PLAN = {'campaign_root':str(r.BASE/'h30')}
    proof = r.provenance({},detail,r.core.read(Path(original['batch'])/'backend-cost-verification.json'),full/'arm-02')
    assert proof['HIT_count'] == proof['verified_correct'] == 496
    assert proof['UNKNOWN'] == proof['incorrect'] == 0
    assert proof['all_answer_provenance_correct'] is True and proof['fact_answer_truth'] == 'UNKNOWN'
    result = {'passed':True,'zero_load':True,'old_off_population':1541,'old_full_population':1918,
              'old_full_HIT_provenance':proof,
              'old_off_visible_fit_samples_lower_bound':arm['decode_guard']['witnessed_fit_samples_lower_bound'],
              'old_off_visible_calibration_samples_lower_bound':arm['decode_guard']['witnessed_calibration_samples_lower_bound'],
              'accepted_global_training_counts':'UNKNOWN, not replaced by submissions or visible-cell lower bounds'}
    (HERE/'report-validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps(result))
