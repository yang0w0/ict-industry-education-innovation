"""Seal only this new revision. Original code/data remain read-only."""
from pathlib import Path
import hashlib
import json

ROOT=Path(__file__).resolve().parent


def ref(path):
    path=Path(path)
    with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
    return dict(path=str(path),bytes=path.stat().st_size,sha256=digest)


def write(name,value):
    with (ROOT/name).open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n')


def main():
    baseline=json.loads((ROOT/'BASELINE-SOURCE.json').read_text('utf-8'))
    rows=[]
    for source in baseline['sources']:
        actual=ref(source['path'])
        if actual!=source:raise ValueError('Base source changed')
        rows.append(dict(before=source,after=actual,unchanged=True))
    auth=ROOT.parent/'authority-resources-controller'
    for name,expected in [('RETURN.json','e073f4cacbf60b574c6b5bee79213ffae16b1790d0cc8370dfb8bd2d0dab97e4'),
                          ('inventory.json','cf10abe38fa63b75a4633b80f6c0e7feb842b8eee86fead06daef8b182606b34')]:
        actual=ref(auth/'read-window-01'/name)
        if actual['sha256']!=expected:raise ValueError('Original window changed')
        rows.append(dict(before=actual,after=actual,unchanged=True))
    write('SOURCE-READONLY-PROOF.json',dict(sources=rows,all_unchanged=True,base25_files_modified=0,
        original_window_modified=False,new_Windows_or_target_or_volume_queries=0,actual_collection=0))
    write('FINAL-RECEIPT.json',dict(status='TWO_OFFLINE_RECORD_VALIDATION_FIXES_COMPLETE',tests=26,
        focused_mount_controls=4,focused_absence_controls=4,CLI_exit_codes=[0,2,0,0],
        raw_tag='0xA0000003 required as before/current/after actual integer values',
        path_binding='external declared scope -> absolute root -> each path/name/parent-child identity -> parent witness -> each exact query',
        shared_Temp_parent_stamp_change_separate=True,actual_provider='DISABLED',new_ticket=None,
        original_window='READ_WINDOW_FAIL_RETAINED',actual33_root_coverage='NOT_RUN',formal_admission='NO_GO',
        source_base25_manifest_sha256='d1aa9bd5753f18b0ee5e735f16c0f85cf3c38747ae156255a5c90649ccd6f25f'))
    paths=sorted(path for path in ROOT.rglob('*') if path.is_file() and '__pycache__' not in path.parts)
    write('DELIVERY-SHA256.json',dict(schema='COLLECTOR_V2_REVISION01_OFFLINE_DELIVERY',
        files={path.relative_to(ROOT).as_posix():{key:value for key,value in ref(path).items() if key!='path'} for path in paths}))
    print(json.dumps(dict(status='SEALED_REVISION_ONLY',files=len(paths),manifest=ref(ROOT/'DELIVERY-SHA256.json')['sha256'],
        collector=ref(ROOT/'collector.py')['sha256'],fixtures=ref(ROOT/'fixtures.py')['sha256'])))


if __name__=='__main__':main()
