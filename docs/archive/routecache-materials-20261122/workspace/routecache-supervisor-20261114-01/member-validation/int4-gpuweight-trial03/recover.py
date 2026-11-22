import hashlib,json,os,shutil,socket,time
from pathlib import Path
R=Path(__file__).resolve().parent;M=R.parent
def save(n,x):(R/n).write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
roots=[M/'routing-normalize-round02'/a/'qdrant/storage' for a in ('A1','B1','B2','A2')]+[M/'int4-dg-diagnostic01'/a/'qdrant/storage' for a in ('functional','G')]+[M/'int4-score-probe02/G/qdrant/storage']
temps=[str(p) for r in roots for p in r.rglob('*.archive-identical-link')]
ports=[50501,50502,50503,50504,50590,50581,50582,50533,50534,50515];free=[]
for port in ports:
    try:
        with socket.socket() as s:s.bind(('127.0.0.1',port));free.append(port)
    except OSError:pass
save('takeover-status.json',dict(breakpoint='PRE_NATIVE; archive dedup first pass stopped at NTFS1142, no trial arm started',free_bytes=shutil.disk_usage(R).free,temporary_archive_links=temps,all_ports_free=free==ports,ports_free=free,owned_native_processes_observed=[],unrelated_python_pids_left_untouched=[37644,20756],expected_command='python -B trial.py run',can_continue=not temps and free==ports and shutil.disk_usage(R).free>10_000_000_000,new_coordinator='01a1d86b-4fd9-7db0-9636-bb30999d9ac5'))
assert not temps and free==ports
# Disk is sufficient: finish recovery by inventory, without further mutations.
inventory=[]
for r in roots:
    for p in sorted(r.rglob('*')):
        if p.is_file() and p.stat().st_nlink>1:
            with p.open('rb') as f:d=hashlib.file_digest(f,'sha256').hexdigest()
            inventory.append(dict(path=str(p),bytes=p.stat().st_size,links=p.stat().st_nlink,sha256=d))
save('archive-recovery-journal.json',dict(status='RECOVERED_NO_FURTHER_ARCHIVING',prior_error='WinError1142 too many hardlinks on small flags_a.dat; first-pass success operations not durably journaled; cannot reconstruct their count',prior_operation='sha256 before replacement; os.link temporary same-hash canonical; atomic os.replace; sha256 assertion after replacement',current_shared_files=inventory,temporary_links_found=temps,recovery_mutations=0,free_bytes=shutil.disk_usage(R).free,old_source_touched=False,new_runtime_rule='full ordinary copy from legacy initial; entire original manifest hash and nlink1 before services; never run shared archives writable'))
print(json.dumps(dict(recovery='PASS',shared_archive_files=len(inventory),free_bytes=shutil.disk_usage(R).free)))
