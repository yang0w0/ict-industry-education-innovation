"""Recover frozen report from existing eight native arms, without new traffic.

Fix only zero-HIT evidence-index materialization in this separate adapter.
Original frozen report, plan, native data and failed output remain unchanged.
"""
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import sys

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent


def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output-dir',type=Path,default=HERE/'results-recovery-01')
    args=parser.parse_args()
    output=args.output_dir.resolve()
    if not output.is_relative_to(HERE) or output.exists():raise ValueError('Use a new task-owned recovery output directory')
    planpath=HERE/'runner/plan.json'
    reportpath=HERE/'reporting/report.py'
    before={str(p):sha(p) for p in (planpath,reportpath)}
    spec=importlib.util.spec_from_file_location('_frozen_report_recovery_only',reportpath)
    report=importlib.util.module_from_spec(spec);spec.loader.exec_module(report)
    report.ACTIVE_PLAN=report.core.read(planpath)
    original=report.provenance
    zero_arms=[]
    def materialize_empty_only(gate,detail,cost,out):
        result=original(gate,detail,cost,out)
        target=out/'HIT-provenance.jsonl.gz'
        hits=[r for r in detail if r['cache_status']=='HIT']
        if not target.exists():
            if hits:raise ValueError('Nonempty HIT population lacks real per-HIT evidence; do not synthesize')
            report.core.jsonl(target,[])
            zero_arms.append(int(out.name.split('-')[-1]))
        return result
    report.core.provenance=materialize_empty_only
    sys.argv=[str(reportpath),'--plan',str(planpath),'--output-dir',str(output)]
    report.core.main()
    if before!={str(p):sha(p) for p in (planpath,reportpath)}:raise RuntimeError('Frozen input changed during report recovery')
    receipt={'schema':'C30_infra2_existing_data_report_recovery_v1','new_business_requests':0,
             'frozen_files_mutated':False,'input_sha256':before,'empty_HIT_indexes_materialized_for_arms':zero_arms,
             'change':'Empty compressed JSONL evidence file for actual zero-HIT arms only; all nonzero HIT and native formulas unchanged',
             'output':str(output),'source':str(Path(report.ACTIVE_PLAN['campaign_root']))}
    (output/'report-recovery-receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({'recovered':True,'output':str(output),'empty_HIT_arm_indexes':zero_arms,'new_business_requests':0}))


if __name__=='__main__':main()
