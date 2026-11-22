"""Merge only the sealed answer delivery into our sealed tested integration."""
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

ROOT=Path(__file__).resolve().parents[1]
PEER=ROOT.parent/'l3-lifecycle-goal-20261113-01'
ANSWER=ROOT.parent/'routecache-parallel-20261113/answer'
OUT=ROOT/'integration-answer-v1-source';WORK=ROOT/'integration-answer-v1-merges'
sha=lambda b:hashlib.sha256(b).hexdigest()
read=lambda p:json.loads(p.read_text('utf-8-sig'))
def unpack(path,expected):
    assert sha(path.read_bytes())==expected
    with zipfile.ZipFile(path) as z:
        d={}
        for item in z.infolist():
            if item.is_dir():continue
            name=item.filename.replace('\\','/')
            assert not Path(name).is_absolute() and '..' not in Path(name).parts
            d[name]=z.read(item)
        return d
base=unpack(PEER/'handoff/v7-functional-gate-repro-02/source.zip','3abed1fb949873c15c65d8723bb68ab4a32b4589538a53fee2d79bfc4706f8f3')
ours=unpack(ROOT/'handoff/sealed-inputs-01/source-integrated-v7.zip','e191a91b7f93713d14e1e26753be7e3ba42f6d96f53051e86fb98df94cebe172')
theirs=unpack(ANSWER/'delivery/source.zip','63f4d5ae6d031f31d88277a79cbb0b8d1c86aa18b01222749ac07e366b20b3d9')
export=read(ANSWER/'delivery/EXPORT.json');result=read(ANSWER/'RESULT.json')
assert result['status']=='FUNCTIONAL_CLOSURE_PASS_GUARD_ENABLED'
assert result['full_race_archive_exact_source_maps_match'] is True
expected={k.replace('\\','/'):v for k,v in export['files_sha256'].items()}
assert {k:sha(v) for k,v in theirs.items()}==expected
changes=sorted(k for k,v in theirs.items() if k not in base or v!=base[k])
assert len(changes)==8 and set(changes)==set(export['changed'])
assert not OUT.exists() and not WORK.exists()
OUT.mkdir();WORK.mkdir();merged=dict(ours);merges=[];conflicts=[]
norm=lambda b:b.replace(b'\r\n',b'\n')
for i,name in enumerate(changes):
    if name not in ours or name not in base or norm(ours[name])==norm(base[name]):
        merged[name]=theirs[name];merges.append(dict(path=name,method='answer-only'));continue
    paths=[WORK/f'{i:02}-{tag}.txt' for tag in ('ours','base','answer')]
    for p,v in zip(paths,(ours[name],base[name],theirs[name])):p.write_bytes(norm(v))
    p=subprocess.run(['git','merge-file','-p','--diff3',*map(str,paths)],capture_output=True)
    (WORK/f'{i:02}-merged.txt').write_bytes(p.stdout)
    merges.append(dict(path=name,method='three-way',index=i,exit_code=p.returncode))
    if p.returncode:conflicts.append(name)
    else:merged[name]=p.stdout
support=unpack(PEER/'handoff/v6-structure-support-01/source-support.zip','447b78b57d01d12b6637ecc9c73f4c2b3ac945b97feb56f3ba552d30c61334a5')
added_support=[]
for name,data in support.items():
    assert not name.endswith('.go') and Path(name).name not in ('go.mod','go.sum')
    if name not in merged:merged[name]=data;added_support.append(name)
for name,data in merged.items():
    p=OUT/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
receipt=dict(stage='MERGE_CONFLICTS' if conflicts else 'MERGED_UNTESTED',
    output_source=str(OUT),merge_work=str(WORK),base_sha256='3abed1fb949873c15c65d8723bb68ab4a32b4589538a53fee2d79bfc4706f8f3',
    own_sealed_input_sha256='e191a91b7f93713d14e1e26753be7e3ba42f6d96f53051e86fb98df94cebe172',
    answer_input_sha256='63f4d5ae6d031f31d88277a79cbb0b8d1c86aa18b01222749ac07e366b20b3d9',
    upstream_result=result,merges=merges,conflicts=conflicts,support_added=added_support,
    output_sha256={k:sha(v) for k,v in merged.items()},
    preserved_own_runtime_changes='M0 speculative delay default0, M11 Stage1 bounded gate/Do/cancel wiring preserved by sealed three-way merge; M7 unchanged')
(ROOT/'INTEGRATION-answer-v1.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
print(json.dumps(dict(changed=changes,conflicts=conflicts,support_added=len(added_support))))
assert not conflicts,'Retained exact three-way conflict files require review before building'
