"""Read stored file receipts only; never query dependencies or resource targets."""
from pathlib import Path
import hashlib
import json

ROOT=Path(__file__).resolve().parent


def read(path):return json.loads(Path(path).read_text('utf-8-sig'))


def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    manifest=read(ROOT/'DELIVERY-SHA256.json')
    for name,expected in manifest['files'].items():
        path=(ROOT/name).resolve()
        if not path.is_relative_to(ROOT) or path.stat().st_size!=expected['bytes'] or sha(path)!=expected['sha256']:
            raise ValueError('Preparation file drift: '+name)
    for expected in read(ROOT/'SOURCE-INDEX.json')['sources']:
        path=Path(expected['path'])
        if sha(path)!=expected['sha256'] or path.stat().st_size!=expected['bytes']:raise ValueError('Original record drift')
    current=read(ROOT/'CURRENT-READINESS-CFG-CORRECTED.json')
    if current['binding_records_consistent'] or current['measurement_request_ready'] or current['formal_admission']!='NO_GO':
        raise ValueError('Unknown binding was upgraded')
    classification=read(ROOT/'CFG-CLASSIFICATION.json')
    if classification['same_weighted_cost_name_proves_isomorphism'] or classification['configured_endpoints_prove_process_count']:
        raise ValueError('CFG/process evidence boundary changed')
    routing=read(ROOT/'ROUTING-INTAKE.json')
    if any(routing[key] is not None for key in ['actual_N','actual_hardcap','current_allocated_bank_or_volume_bytes']):
        raise ValueError('Engineering context became a new formal measurement')
    request=read(ROOT/'MEASUREMENT-REQUEST.preparation.json')
    if request['is_ticket'] or request['new_ticket_requested_now'] or request['actual_adapter_code'] is not None:
        raise ValueError('Preparation promoted to ticket or actual adapter')
    print(json.dumps(dict(status='PASS_OFFLINE_PREPARATION_ONLY',files=len(manifest['files']),
        candidate_final_bindings='WAITING',real_provider='DISABLED',measurement_request_ready=False,resource_probes=0)))


if __name__=='__main__':main()
