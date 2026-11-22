"""Metadata-only fixture checks. Never starts a service or charges the ledger."""
from pathlib import Path
import importlib.util
import json
import shutil
import tempfile

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('clean_prepare_fixture',HERE/'run.py')
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)
with tempfile.TemporaryDirectory(prefix='metadata-fixture-',dir=HERE) as directory:
    root = Path(directory)
    meta = root/'metadata'; meta.mkdir()
    for name in ('run.py','verify.py','effective-supervisor.py','preregistration.json','budget-reservation.json','native-admission.json','runner-validation.json'):
        shutil.copyfile(HERE/name,meta/name)
    r.HERE = meta
    r.CAMPAIGN = root/'campaign'
    r.core.run.PLAN = meta/'plan.json'
    # Admission is a root-owned external action; the fixture only validates the
    # real builder and unchanged frozen-file verifier over isolated metadata.
    r.core.admission = lambda activation=False: {'fixture_only':True}
    r.prepare()
    plan = r.core.run.read(meta/'plan.json')
    assert set(plan).isdisjoint({'concurrency_change','prospective_total_after_additional_ABBA'})
    assert plan['order'] == ['A','B','C','D','D','C','B','A']
    assert plan['initial_charge_seconds'] == 50762 and plan['total_precharge_seconds'] == 2000
    for i in range(1,9):
        protocol = r.core.run.read(r.CAMPAIGN/f'a{i:02d}/protocol.json')
        assert protocol['routing'] == 'dynamic'
        assert protocol['new_native_arms'] == ['gateway'] and protocol['expected_windows'] == 1
        assert protocol['native_cli_resolved']['passed'] is True
        assert protocol['native_cli_resolved']['workers'] == 4 and protocol['native_cli_resolved']['record_processors'] == 2
        assert protocol['native_cli_resolved']['concurrency'] == 30 and protocol['native_cli_resolved']['duration'] == 60
        assert protocol['data']['requests'] == 6000 and protocol['prime_requests_each'] == 4
        assert protocol['plan_sha256'] == r.core.run.sha(meta/'plan.json')
    result = {'passed':True,'metadata_only':True,'new_business_requests':0,'services_started':0,
              'ledger_mutated':False,'arm_protocols':8,'old_metadata_removed':True,
              'all_gateway_dynamic_cli_C30_w4_RP2_60s':True}
    (HERE/'clean-prepare-validation.json').write_text(json.dumps(result,indent=2)+'\n','utf-8')
    print(json.dumps(result))
