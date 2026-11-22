"""Retain actual full start_arm fixtures, with O/P namespace/asset adapters."""
from pathlib import Path
import hashlib
import json
import importlib.util
import tempfile

HERE=Path(__file__).resolve().parent
BASE=HERE.parent.parent
PIN=BASE/'dg22-cache-c30-infra2-20261105/runner/test-start-arm.py'
SOURCE=PIN.read_text('utf-8')
for before,after in (
    ("if config in ('B','D'):","if config in ('O','P'):"),
    ("config in ('B','D')", "config in ('O','P')"),
    ("config in ('C','D')", "config in ('O','P')"),
    ("if __name__=='__main__':main()", "if False:main()"),
):
    if before not in SOURCE:raise RuntimeError('Retained actual-start fixture anchor drift')
    SOURCE=SOURCE.replace(before,after)
exec(compile(SOURCE,str(PIN)+'::OP-full-asset-fixture-adapter','exec'),globals())


def pair_main():
    # Test-only records never reach binary_records(verify=True), admission or
    # dispatch. Real production paths/hashes are required before preparation.
    records={k:{'path':str(HERE.parent/'prepare/builds'/('gateway-'+k+'.exe')),
                'sha256':r.ORIGINAL_GATEWAY_SHA if k=='O' else '1'*64} for k in ('O','P')}
    r._fixture_binaries=records
    results={};negatives=[]
    with tempfile.TemporaryDirectory(prefix='actual-pair-start-',dir=HERE) as temporary:
        root=Path(temporary);assert root.resolve().is_relative_to(HERE.resolve())
        frozen={'normalized_config_sha256':r.NORMALIZED_D,
                'normalized_config_sha256_by_configuration':dict.fromkeys(('D','O','P'),r.NORMALIZED_D)}
        for config in ('O','P'):
            out=root/config;out.mkdir()
            results[config]=actual_start(config,out,frozen,port_shift=100)
            gateway=next(row for row in results[config]['spawns'] if row['role']=='gateway')
            assert Path(gateway['argv'][0])==Path(records[config]['path'])
            for failure in ('missing_pair_key','wrong_pair_hash','missing_D_key','wrong_D_hash','changed_score_threshold'):
                plan=json.loads(json.dumps(frozen))
                if failure=='missing_pair_key':del plan['normalized_config_sha256_by_configuration'][config]
                elif failure=='wrong_pair_hash':plan['normalized_config_sha256_by_configuration'][config]='0'*64
                elif failure=='missing_D_key':del plan['normalized_config_sha256_by_configuration']['D']
                elif failure=='wrong_D_hash':plan['normalized_config_sha256_by_configuration']['D']='0'*64
                out=root/(config+'-'+failure);out.mkdir()
                try:actual_start(config,out,plan,port_shift=200,change_threshold=failure=='changed_score_threshold')
                except (KeyError,RuntimeError) as error:negatives.append({'configuration':config,'case':failure,'rejected':True,'reason':str(error)})
                else:raise AssertionError('Wrong/missing normalization/threshold unexpectedly accepted')
        try:r.binary_records(verify=True)
        except RuntimeError:pass
        else:raise AssertionError('Test-only binary identities authorized real dispatch')
    r._fixture_binaries=None
    receipt={'schema':'DG22_parser_pair_actual_full_start_arm_fixture_v1','passed':True,'branches':results,
      'negative_cases':negatives,'normalized_O_P_and_D':r.NORMALIZED_D,
      'actual_supervisor_order':list(r.run.ORDER),'actual_gateway_asset_selection_by_O_P':True,
      'services_started':0,'HTTP_dispatched':0,'ledger_mutated':False,
      'production_builds_verified':False,'limitation':'No-process existing-plan actual-start fixture; provisional binary identities cannot pass dispatch admission.'}
    path=HERE/'start-arm-validation.json'
    if path.exists():raise FileExistsError('Preserve fixture receipt')
    path.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({'passed':True,'branches':2,'negative_cases':len(negatives),'services_started':0}))


if __name__=='__main__':pair_main()
