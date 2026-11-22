from pathlib import Path
import hashlib
import json
import zipfile
from collect_sources import ROOT,read,sha,save,critical


def main():
    archive=ROOT/'authority-resources-controller.zip'
    if archive.exists() or (ROOT/'DELIVERY-SHA256.json').exists():raise ValueError('Existing seal retained')
    after=critical()
    unchanged=after==read(ROOT/'OWNER-BEFORE.json')
    save('OWNER-SEALED-READONLY-PROOF.json',dict(unchanged=unchanged,before=read(ROOT/'OWNER-BEFORE.json'),after=after,
         actual_services_started=0,HTTP=0,Go_jobs=0,formal_loads=0,full_inventory_calls=0,stable_RAM_samples=0,
         authority_nonce_issued=0,authority_nonce_consumed=0,canonical_ledger_writes=0,real_ticket_writes=0))
    if not unchanged:raise ValueError('Critical external source drift; retain evidence')
    save('FINAL-RECEIPT.json',dict(status='REVIEW_AND_POINT_EVIDENCE_COMPLETE_REAL_WINDOW_NOT_AUTHORIZED',
        boundary_tests=16,legacy_modules=17,phase_bindings=9,scope_roots=33,
        candidate_nonce_status='UNISSUED_PROPOSAL',G_sha256=sha(ROOT/'controller-review/config/G-full.proposed.json'),
        request_sha256=sha(ROOT/'RESOURCE-WINDOW-REQUEST.json'),schema_sha256=sha(ROOT/'MACHINE-TICKET.schema.json'),
        exact_owning_issuer='01a1d26f-bfb4-7330-a17d-5cbcddcda329',
        exact_recipient='01a1d356-9c11-77a0-9a3b-4a2cebde4bcd',formal_admission='NO_GO',
        exact_current_fee_amount=None,new_runtime_growth_upper_bound=None,
        maximum_possible_written_run_bytes=68714496,all_owner_critical_bytes_unchanged=True))
    paths=sorted(path for path in ROOT.rglob('*') if path.is_file() and '__pycache__' not in path.parts)
    table={path.relative_to(ROOT).as_posix():{'bytes':path.stat().st_size,'sha256':sha(path)} for path in paths}
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as zipped:
        for path in paths:zipped.write(path,path.relative_to(ROOT).as_posix())
        zipped.writestr('ARCHIVE-SHA256.json',json.dumps(table,ensure_ascii=False,indent=2)+'\n')
    table[archive.name]={'bytes':archive.stat().st_size,'sha256':sha(archive)}
    save('DELIVERY-SHA256.json',dict(schema='FINAL888_AUTHORITY_RESOURCE_REVIEW_DELIVERY_V1',files=table))
    print(json.dumps(dict(status='SEALED_REVIEW_ONLY',files=len(table),archive_sha256=sha(archive))))


if __name__=='__main__':main()
