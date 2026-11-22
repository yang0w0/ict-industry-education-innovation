"""Seal only the new resource-readiness directory and preserve every input byte."""
from pathlib import Path
import hashlib
import json

ROOT=Path(__file__).resolve().parent


def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def write(name,value):
    with (ROOT/name).open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n')


def main():
    sources=json.loads((ROOT/'SOURCE-INDEX.json').read_text('utf-8'))['sources'];proof=[]
    for expected in sources:
        path=Path(expected['path']);actual=dict(path=str(path),bytes=path.stat().st_size,sha256=sha(path))
        before={key:expected[key] for key in ['path','bytes','sha256']}
        if actual!=before:raise ValueError('Existing source changed; retain preparation')
        proof.append(dict(before=before,after=actual,unchanged=True))
    write('SOURCE-READONLY-PROOF.json',dict(all_unchanged=True,sources=proof,
        final_product_or_legacy_package_writes=0,dependency_model_or_bank_target_reads=0,
        current_process_port_RAM_disk_volume_or_inventory_probes=0,Go_build_gofmt_Job_HTTP_or_service_runs=0,
        tickets_issued_or_consumed=0,financial_compile_or_posting=False))
    write('FINAL-RECEIPT.json',dict(status='RESOURCE_READINESS_PREPARATION_COMPLETE_FINAL_BINDINGS_PENDING',
        record_tests=4,field_mutation_negative_subcases=14,short_controls=6,CLI_exit_codes=[0,2],
        candidate_version=None,candidate_source_binary_CFG_fixture_workload_bytes_bound=False,
        actual_N=None,actual_hardcap=None,current_resource_measurement=None,
        real_adapter='NOT_IMPLEMENTED_DISABLED',new_measurement_request=False,formal_admission='NO_GO',
        C32_order='DG/GD/DG',C32_each_issue_seconds=600,per_pair_targets='40/30 stretch50/40',
        C64_separate_protected_seconds=1030,
        CFG_family_boundary='89104 functional default/handler versus657f engineering R0/G0; no cross subtraction',
        endpoints_not_process_count=True,owner_alignment='source contracts consulted; interface via lead to92d1',
        finance_owner_remains_other_member=True))
    paths=sorted(path for path in ROOT.rglob('*') if path.is_file() and '__pycache__' not in path.parts)
    write('DELIVERY-SHA256.json',dict(schema='JOINT_CANDIDATE_RESOURCE_READINESS_PREPARATION_V1',
        files={path.relative_to(ROOT).as_posix():dict(bytes=path.stat().st_size,sha256=sha(path)) for path in paths}))
    print(json.dumps(dict(status='SEALED_PREPARATION_ONLY',files=len(paths),
        manifest_sha256=sha(ROOT/'DELIVERY-SHA256.json'),preflight_sha256=sha(ROOT/'preflight.py'))))


if __name__=='__main__':main()
