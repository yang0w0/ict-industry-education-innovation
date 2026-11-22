"""Resolve only independent insertions in the two retained interface documents."""
import hashlib
import argparse
import json
from pathlib import Path
import shutil

ROOT=Path(__file__).resolve().parents[1]
ap=argparse.ArgumentParser();ap.add_argument('--receipt',default='INTEGRATION.json');args=ap.parse_args()
receipt=(ROOT/args.receipt).resolve();assert receipt.is_relative_to(ROOT)
d=json.loads(receipt.read_text('utf-8-sig'))
assert d['conflicts']==['docs/interfaces/api.md','docs/interfaces/config.md']
original=receipt.with_name(receipt.stem+'.three-way-original.json')
assert not original.exists()
shutil.copy2(receipt,original)
for name in ['docs/interfaces/api.md','docs/interfaces/config.md']:
    index=d['own_changed'].index(name)
    src=Path(d.get('merge_work',ROOT/'integration-merges'))/f'{index:02}-merged.txt'
    lines=src.read_text('utf-8').splitlines(keepends=True)
    out=[];i=0;count=0
    while i<len(lines):
        if not lines[i].startswith('<<<<<<< '):
            out.append(lines[i]);i+=1;continue
        i+=1;left=[];base=[];right=[]
        while not lines[i].startswith('||||||| '):left.append(lines[i]);i+=1
        i+=1
        while not lines[i].startswith('======='):base.append(lines[i]);i+=1
        i+=1
        while not lines[i].startswith('>>>>>>> '):right.append(lines[i]);i+=1
        i+=1
        assert not ''.join(base).strip(), 'Not an independent insertion; manual review required'
        out+=left+right;count+=1
    text=''.join(out)
    assert not any(x in text for x in ('<<<<<<<','|||||||','>>>>>>>'))
    target=Path(d.get('output_source',ROOT/'integration-source'))/name
    target.write_text(text,encoding='utf-8',newline='\n')
    d.setdefault('documentation_resolutions',[]).append(dict(path=name,blocks=count,
        rule='Retain both independently added contracts/changelogs; empty original side verified'))
    d['output_sha256'][name]=hashlib.sha256(target.read_bytes()).hexdigest()
v1=json.loads((ROOT/'incoming-cache/v1/QUALIFIED.upstream.json').read_text('utf-8-sig'))
v1map={k.replace('\\','/'):v for k,v in v1['source_sha256'].items()}
assert all(d['output_sha256'][name]==v1map[name] for name in d['sealed_v1_documentation_extras'])
d['sealed_v1_extras_all_match_qualified_source_map']=True
d['conflicts']=[];d['stage']='MERGED_UNTESTED'
receipt.write_text(json.dumps(d,indent=2),encoding='utf-8')
print('Resolved3 independent insertion blocks; sealed v1 documentation hashes match; build/tests NOT RUN')
