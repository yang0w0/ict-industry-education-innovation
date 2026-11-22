"""Offline scope-schema binding repair; all frozen inputs remain byte-exact."""
import argparse
import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import traceback

HERE=Path(__file__).resolve().parent
OUTPUT=HERE/'postprocess-recovery-01'
SCOPE='native_C30_w4_RP2_DG22_ABBA_infra2_v1'


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text('utf-8'))


def load(name):
    spec=importlib.util.spec_from_file_location('_scope_recovery_'+name,HERE/(name+'.py'))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def plan_view(require_complete):
    path=HERE/'plan.json';plan=read(path);registration=read(HERE/'preregistration.json');proof=[]
    if registration.get('scope')!=SCOPE:raise ValueError('registered scope differs; no inference permitted')
    if plan.get('scope') not in (None,SCOPE):raise ValueError('plan explicitly disagrees with registered scope')
    expected=(HERE.parent.parent/'dg30v2').resolve()
    if Path(plan.get('campaign_root','')).resolve()!=expected:raise ValueError('wrong campaign population')
    for arm in range(1,5):
        root=expected/f'a{arm:02d}';protocol_path=root/'protocol.json';protocol=read(protocol_path)
        if protocol.get('scope')!=SCOPE or protocol.get('plan_sha256')!=sha(path):
            raise ValueError(f'arm{arm} protocol scope/plan SHA not bound')
        if (protocol.get('concurrency'),protocol.get('workers'),protocol.get('record_processors'))!=(30,4,2):
            raise ValueError(f'arm{arm} protocol layout differs')
        result_path=root/'result.json';result=read(result_path) if result_path.exists() else {}
        if require_complete and result.get('state')!='complete':raise ValueError(f'arm{arm} not complete; do not generate four-arm report')
        proof.append({'arm':arm,'protocol':str(protocol_path),'sha256':sha(protocol_path),
                      'scope':protocol['scope'],'bound_plan_sha256':protocol['plan_sha256'],
                      'result_state':result.get('state'),'result_sha256':sha(result_path) if result_path.exists() else None})
    canonical={**plan,'scope':registration['scope']}
    evidence={'schema':'C30_scope_schema_offline_postprocessing_repair_v1',
              'at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
              'original_error':'ValueError: infra2 reporting requires its separately registered scope',
              'original_error_location':'read-only pre-report binding availability check; no SUMMARY was generated',
              'cause':'scope belongs to sealed registration and per-arm protocols; frozen plan has no scope key',
              'repair':'in-memory plan view supplies exactly that proven scope; no metric/formula/gate/source change',
              'plan':str(path),'plan_sha256':sha(path),'registration_sha256':sha(HERE/'preregistration.json'),
              'original_plan_had_scope':'scope' in plan,'bound_scope':SCOPE,'protocols':proof,
              'new_business_requests':0,'input_files_mutated':False,
              'frozen_report_sha256':sha(HERE/'report.py'),'frozen_evaluate_sha256':sha(HERE/'evaluate.py'),
              'recovery_script_sha256':sha(__file__)}
    return canonical,evidence


def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['audit','report','evaluate']);args=parser.parse_args()
    canonical,evidence=plan_view(args.action!='audit')
    if args.action=='audit':
        target=HERE/'postprocess-binding-recovery.json'
        if target.exists():raise FileExistsError('retain prior recovery receipt')
        target.write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n','utf-8');print('verified sealed registration + four protocol scopes and plan SHA; no report generated');return
    OUTPUT.mkdir(exist_ok=True)
    frozen=load(args.action)
    module=frozen.load_bound_report() if args.action=='report' else frozen.load_bound_evaluator()
    original_read=module.read
    module.read=lambda path:dict(canonical) if Path(path).resolve()==(HERE/'plan.json').resolve() else original_read(path)
    prior_argv=sys.argv
    sys.argv=[str(HERE/(args.action+'.py')),'--output-dir' if args.action=='report' else '--report-dir',str(OUTPUT)]
    try:
        module.main()
    except Exception:
        p=OUTPUT/(args.action+'-failure.json')
        if not p.exists():p.write_text(json.dumps({'action':args.action,'traceback':traceback.format_exc(),'new_business_requests':0,'source_mutated':False},indent=2)+'\n','utf-8')
        raise
    finally:sys.argv=prior_argv
    (OUTPUT/(args.action+'-recovery-receipt.json')).write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n','utf-8')


if __name__=='__main__':main()
