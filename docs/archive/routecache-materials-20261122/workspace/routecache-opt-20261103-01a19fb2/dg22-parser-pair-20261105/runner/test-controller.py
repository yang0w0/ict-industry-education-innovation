"""Real clean plan/protocol consumer test; no production build/load/charge."""
from pathlib import Path
from unittest.mock import patch
import hashlib
import importlib.util
import json
import shutil
import sys
import tempfile

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('parser_pair_clean_prepare_fixture',HERE/'run.py')
r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)


def main():
    ledger=r.BASE/'load-ledger.jsonl';ledger_before=r.run.sha(ledger)
    source_before=r.run.sha(HERE/'run.py')
    with tempfile.TemporaryDirectory(prefix='clean-pair-prepare-',dir=HERE) as temporary:
        root=Path(temporary);assert root.resolve().is_relative_to(HERE.resolve())
        runner=root/'runner';runner.mkdir();campaign=root/'campaign'
        for name in ('run.py','verify.py','effective-supervisor.py','test-start-arm.py','start-arm-validation.json','test-controller.py'):
            shutil.copyfile(HERE/name,runner/name)
        (runner/'controller-validation-v3.json').write_text(json.dumps({'passed':True,'run_source_sha256':source_before}),'utf-8')
        records={}
        for configuration in ('O','P'):
            path=root/('fake-gateway-'+configuration+'.exe');path.write_bytes(('fixture only '+configuration).encode())
            records[configuration]={'path':str(path),'sha256':r.run.sha(path)}
        build_receipt=root/'fake-build-receipt.json';build_receipt.write_text('{"fixture_only":true}','utf-8')
        identity={'parser_gateway_binaries':records,'build_receipt':{'path':str(build_receipt),'sha256':r.run.sha(build_receipt)}}
        (runner/'runtime-identity.json').write_text(json.dumps(identity),'utf-8')
        reg=runner/'preregistration.json';reg.write_text(json.dumps({'initialization':'original four real completed origin primes only','fixture_only':True}),'utf-8')
        budget=runner/'budget-reservation.json';budget.write_text(json.dumps({'new_scope':r.SCOPE,'C30_new_reserved_seconds':1000,
            'C64_pending_seconds':1000,'protected_seconds':14640,'charged_before':56012}),'utf-8')
        admission=runner/'native-admission.json';admission.write_text(json.dumps({'scope':r.SCOPE,'root_admitted':False,
            'preregistration_sha256':r.run.sha(reg),'budget_receipt_sha256':r.run.sha(budget)}),'utf-8')
        with patch.object(r,'HERE',runner),patch.object(r,'CAMPAIGN',campaign),patch.object(r.run,'PLAN',runner/'plan.json'),\
             patch.object(r,'binary_records',lambda verify=False:records),patch.object(r.core.graph('O').bench,'charged',lambda:56012):
            r.prepare()
            plan,_=r.verify_frozen()
            assert plan['order']==['O','P','P','O'] and plan['total_precharge_seconds']==1000
            assert plan['parser_gateway_binaries']==records
            assert all(plan['normalized_config_sha256_by_configuration'][k]==r.NORMALIZED_D for k in ('D','O','P'))
            assert plan['input_sha256']==r.run.sha(r.BASE/'dg30v2/data/requests.jsonl')
            protocols=[]
            for index,configuration in enumerate(r.ORDER,1):
                protocol=r.run.read(campaign/f'a{index:02d}/protocol.json');protocols.append(protocol)
                assert protocol['candidate']==records[configuration] and protocol['arm_kind']==configuration
                assert protocol['runtime_variant']=='DG22' and protocol['cache_enabled'] is protocol['L3_enabled'] is True
                assert protocol['routing']=='dynamic' and protocol['scope']==r.SCOPE
                assert protocol['plan_sha256']==r.run.sha(r.run.PLAN)
                assert r.parent.validate_cli(protocol['native_cli'],30)==protocol['native_cli_resolved']
            try:r.execute(1)
            except RuntimeError as error:assert 'activation admission' in str(error)
            else:raise AssertionError('root_admitted false accepted activation')
            previous=campaign/'a01';r.run.save(previous/'result.json',{'state':'complete'})
            with patch.object(r,'admission',lambda activation=False:None),patch.object(r,'verify_frozen',lambda:(plan,None)),\
                 patch.object(r.run,'execute_one',side_effect=AssertionError('unreviewed previous HIT must not dispatch')):
                try:r.execute(2)
                except RuntimeError as error:assert 'actual-HIT' in str(error)
                else:raise AssertionError('Missing preceding HIT audit accepted')
                r.run.save(previous/'post-arm-correctness-verification.json',{'passed':False})
                try:r.execute(2)
                except RuntimeError as error:assert 'actual-HIT' in str(error)
                else:raise AssertionError('Failed preceding HIT audit accepted')
                r.run.save(runner/'plan-stop.json',{'no_further_native_arms':True})
                try:r.execute(1)
                except RuntimeError as error:assert 'stopped' in str(error)
                else:raise AssertionError('Stopped plan accepted')
    assert r.run.sha(ledger)==ledger_before and r.run.sha(HERE/'run.py')==source_before
    receipt={'schema':'parser_pair_real_clean_prepare_no_process_fixture_v1','passed':True,
        'actual_clean_prepare_and_verify_consumed':True,'all_four_actual_protocols_and_CLI_consumed':True,
        'actual_existing_fake_plan_normalized_D_O_P':True,'root_false_and_missing_or_failed_previous_HIT_audit_rejected':True,
        'plan_stop_rejected':True,'services_started':0,'HTTP_dispatched':0,'ledger_mutated':False,
        'fake_build_identity_only':True,'production_build_validation':'Not substituted as proof; real successful receipt/SHA still required before root freeze',
        'run_source_sha256':source_before}
    output=HERE/'controller-validation-v3.json'
    if output.exists():raise FileExistsError('Preserve prior controller validation')
    output.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({'passed':True,'protocols':4,'services_started':0,'ledger_mutated':False}))


if __name__=='__main__':main()
