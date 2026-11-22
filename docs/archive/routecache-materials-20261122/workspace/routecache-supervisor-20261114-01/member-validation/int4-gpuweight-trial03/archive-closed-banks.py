"""Byte-preserving dedup of CLOSED own test-bank archives; never runtime banks.

All active/new banks remain ordinary independent copies of the unchanged legacy
source. Existing archive paths/content stay intact; only duplicate file storage
is shared after all recorded actors have exited.
"""
import hashlib,json,os,time,shutil
from pathlib import Path
R=Path(__file__).resolve().parent;MEMBER=R.parent.resolve()
if shutil.disk_usage(R).free>=10_000_000_000:
    raise SystemExit('Enough disk: stop extra archiving; see archive-recovery-journal.json')
roots=[MEMBER/'routing-normalize-round02'/a for a in ('A1','B1','B2','A2')]
roots += [MEMBER/'int4-dg-diagnostic01'/a for a in ('functional','G')]
roots += [MEMBER/'int4-score-probe02/G']
def read(p):return json.loads(p.read_text('utf-8-sig'))
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
for a in roots:
    assert a.resolve().is_relative_to(MEMBER)
    assert read(a/'cleanup.json')['all_ports_free']
    for p in read(a/'closures.json'):assert not p['forced'] and p['exit_code'] in (0,3221225786)
    if (a/'shared-closure.json').exists():
        p=read(a/'shared-closure.json');assert not p['forced'] and p['job_after']['active_processes']==0
catalog={};replaced=[];scanned=0;reclaimed=0;began=time.monotonic()
for a in roots:
    storage=(a/'qdrant/storage').resolve();assert storage.is_relative_to(MEMBER)
    for p in sorted(storage.rglob('*')):
        if not p.is_file():continue
        path=p.resolve();assert path.is_relative_to(storage)
        scanned+=1;size=p.stat().st_size
        if size<1048576:continue
        digest=sha(p);key=(size,digest)
        if key not in catalog:catalog[key]=p;continue
        original=catalog[key];assert original.resolve().is_relative_to(MEMBER)
        if os.path.samefile(original,p):continue
        if original.stat().st_nlink>=900:catalog[key]=p;continue
        temp=p.with_name(p.name+'.archive-identical-link')
        assert not temp.exists()
        try:os.link(original,temp)
        except OSError as error:
            if getattr(error,'winerror',None)==1142:catalog[key]=p;continue
            raise
        try:os.replace(temp,p)
        finally:
            if temp.exists():temp.unlink()
        assert sha(p)==digest
        reclaimed+=size;replaced.append(dict(path=str(p),same_bytes_archive_canonical=str(original),bytes=size,sha256=digest))
        with (R/'archive-success-journal.jsonl').open('a',encoding='utf-8') as journal:
            journal.write(json.dumps(replaced[-1],ensure_ascii=False)+'\n');journal.flush();os.fsync(journal.fileno())
receipt=dict(status='CLOSED_ARCHIVES_BYTE_PRESERVED_DEDUPLICATED',archive_roots=[str(a/'qdrant/storage') for a in roots],
    old_source_bank_touched=False,active_runtime_bank_touched=False,raw_or_receipt_bytes_changed=False,
    no_old_archive_may_be_started_for_writing=True,new_runtime_rule='full ordinary fresh copy from legacy initial source; no hardlinks; verify entire original manifest before native startup',
    scanned_files=scanned,files_storage_shared=len(replaced),logical_duplicate_bytes_reclaimed=reclaimed,elapsed_seconds=time.monotonic()-began,files=replaced)
(R/'closed-bank-archive-deduplication.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:receipt[k] for k in ('status','scanned_files','files_storage_shared','logical_duplicate_bytes_reclaimed','elapsed_seconds')}))
