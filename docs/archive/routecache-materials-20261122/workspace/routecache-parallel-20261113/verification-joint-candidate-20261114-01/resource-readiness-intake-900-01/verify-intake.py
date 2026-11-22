"""Existing metadata/CFG bytes only; no source-tree/ZIP/bank traversal or measurement."""
from pathlib import Path
import hashlib
import json

ROOT=Path(__file__).resolve().parent


def read(path):return json.loads(Path(path).read_text('utf-8-sig'))


def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def need(value,message):
    if not value:raise ValueError(message)


def main():
    intake=read(ROOT/'INTAKE.json');delta=read(ROOT/'READINESS-DELTA.json');cfg=read(ROOT/'CFG-SUMMARY.json')
    need(intake['status']=='EXACT_FINAL_AUTHOR_METADATA_AND_FUNCTIONAL_CFG_RECEIVED','Intake state differs')
    need(intake['product_source']['source_files']==900 and intake['product_source']['Go_and_root_module_files']==516 and
         intake['product_source']['package_index']['entries']==970,'Metadata counts differ')
    need(intake['joint_binary']['state']=='NOT_BUILT' and intake['joint_binary']['sha256'] is None and
         intake['normal_CFG_loader_run'] is False,'Metadata qualification upgraded')
    need([row['configured_endpoint_count'] for row in cfg['configs']]==[3,1,3,3] and
         all(row['current_physical_process_count'] is None for row in cfg['configs']),'CFG endpoint/process boundary differs')
    need(delta['measurement_request_ready'] is False and delta['formal_admission']=='NO_GO','Metadata promoted to formal admission')
    need(all(delta['remains'][key] is None for key in ['formal_DG_workload','formal_actual_N','formal_hardcap','new_ticket']),
         'Unknown formal input was fabricated')
    for source in read(ROOT/'SOURCE-READONLY-PROOF.json')['sources']:
        expected=source['before'];path=Path(expected['path'])
        need(path.stat().st_size==expected['bytes'] and sha(path)==expected['sha256'],'Metadata source changed')
    base=Path(delta['base_preparation']['path']);base_map=read(base/'DELIVERY-SHA256.json')
    need(sha(base/'DELIVERY-SHA256.json')==delta['base_preparation']['manifest_sha256'],'Original28 manifest changed')
    for name,expected in base_map['files'].items():
        path=(base/name).resolve();need(path.is_relative_to(base),'Base path escape')
        need(path.stat().st_size==expected['bytes'] and sha(path)==expected['sha256'],'Original28 changed')
    if (ROOT/'DELIVERY-SHA256.json').exists():
        for name,expected in read(ROOT/'DELIVERY-SHA256.json')['files'].items():
            path=(ROOT/name).resolve();need(path.is_relative_to(ROOT),'Supplement path escape')
            need(path.stat().st_size==expected['bytes'] and sha(path)==expected['sha256'],'Supplement changed')
    print(json.dumps(dict(status='PASS_FINAL_METADATA_INTAKE_ONLY',source_files=900,Go_module_files=516,index_entries=970,
        base28_unchanged=True,binary='NOT_BUILT',native='NOT_RUN',formal_admission='NO_GO',resource_probes=0)))


if __name__=='__main__':main()
