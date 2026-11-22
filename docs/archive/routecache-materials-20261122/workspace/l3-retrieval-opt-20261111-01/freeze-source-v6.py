"""Freeze the final tested V6 source, separate reader and independent review."""
import argparse
import datetime as dt
import json
from pathlib import Path
import harness as h

def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def absolute(name):
    path=Path(name);return (path if path.is_absolute() else h.OUT/path).resolve()
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--m8-inventory',required=True)
    parser.add_argument('--safety-receipt',required=True);parser.add_argument('--build-receipt',default='epoch-v6/build-01.json')
    args=parser.parse_args();epoch=h.OUT/'epoch-v6';owner_path=epoch/'body-proof/FREEZE.json';owner=read(owner_path)
    for name in ('full_m8','vet_m8','race_m8'):assert owner[name]['exit_code']==0,name
    assert owner['race_m8']['source_unchanged']
    m8_inventory_path=absolute(args.m8_inventory);assert h.sha(m8_inventory_path)==owner['m8_inventory_sha256']
    m8_inventory=read(m8_inventory_path)
    entries=([(item['path'],item) for item in m8_inventory] if isinstance(m8_inventory,list) else list(m8_inventory.items()))
    for name,item in entries:
        path=Path(name);path=(path if path.is_absolute() else h.ROOT/path).resolve()
        assert path.is_relative_to(h.ROOT.resolve())
        digest=item['sha256'] if isinstance(item,dict) else item
        assert h.sha(path).lower()==digest.lower(),name
    review_path=absolute(args.safety_receipt);review=read(review_path)
    assert review['all_checks_pass'] is True and review['unresolved_blockers']==0
    assert review['source_sha256']
    for item in review['source_sha256']:
        path=Path(item['path']).resolve();assert path.is_relative_to(h.ROOT.resolve())
        assert h.sha(path).lower()==item['sha256'].lower(),item['path']
    build_path=absolute(args.build_receipt);build=read(build_path)
    assert all(item.get('exit_code',0)==0 for item in build)
    binary=h.OUT/'bin/candidate-v6-gateway.exe';binary_sha=h.sha(binary)
    assert build[-1]['sha256']==binary_sha
    names=set(read(epoch/'source-before.json'))
    names.update(path.relative_to(h.ROOT).as_posix() for path in (h.ROOT/'internal/cache').glob('*.go'))
    inventory={name:dict(sha256=h.sha(h.ROOT/name),bytes=(h.ROOT/name).stat().st_size) for name in sorted(names)}
    inventory_path=epoch/'source-after.json'
    with inventory_path.open('x',encoding='utf-8') as stream:json.dump(inventory,stream,indent=2)
    prior=read(h.OUT/'epoch-v5/SOURCE-FROZEN.json')
    value=dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),source_frozen=True,
        binary=str(binary),binary_sha256=binary_sha,source_inventory=str(inventory_path),source_inventory_sha256=h.sha(inventory_path),
        m8_freeze_sha256=h.sha(owner_path),m8_inventory_file=str(m8_inventory_path),m8_inventory_sha256=h.sha(m8_inventory_path),
        independent_review_file=str(review_path),independent_review_sha256=h.sha(review_path),
        integration_receipt_sha256=h.sha(build_path),protocol_sha256=h.sha(epoch/'PROTOCOL.json'),
        collection=prior['collection'],native_writer_sha256=prior['native_writer_sha256'],native_export_sha256=prior['native_export_sha256'],
        native_import_audit_sha256=prior['native_import_audit_sha256'],future_holdout_generated=0,future_query_contents_parsed=0)
    with (epoch/'SOURCE-FROZEN.json').open('x',encoding='utf-8') as stream:json.dump(value,stream,indent=2)
    print(json.dumps(dict(source_frozen=True,files=len(inventory),binary_sha256=binary_sha,source_inventory_sha256=h.sha(inventory_path))))

if __name__=='__main__':main()
