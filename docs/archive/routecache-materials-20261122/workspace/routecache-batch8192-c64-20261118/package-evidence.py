import hashlib,json,pathlib,tarfile
R=pathlib.Path(__file__).resolve().parent
assert json.loads((R/'validation.json').read_text())['evidence_checks_passed']
names=['C64-D','C64-G','inputs','helpers','campaign.py','prepare_c64.py','run_c64.py','monitor.py','seed_quality.py','analyze_results.py','summarize.py','selected-quality.json','engines.json','campaign-plan.json','campaign-status.json','completed-windows.json','comparison-summary.json','validation.json','deployment-receipt.json','build-receipt.json','gateway.patch','changed-source.tar.gz','changed-source-manifest.json','new-config-source','optimization_summary.py','optimization-summary.json','backend_phases.py','backend-phase-summary.json','local-validation.json','C64-report.txt','set_batch.py','batch8192-receipt.json','batch4096-receipt.json','final-state.json']
files=[]
names+=['round-summary.json','source-restore-validation.json','verify_final.py','retry_batch.py','first-startup-error.json']
for name in names:
 p=R/name
 if not p.exists():continue
 files.extend([x for x in p.rglob('*') if x.is_file() and '__pycache__' not in x.parts] if p.is_dir() else [p])
assert not any('private' in p.name for p in files)
manifest={str(p.relative_to(R)):{'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in files}
(R/'file-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
archive=R/'c64-evidence.tar.gz'
with tarfile.open(archive,'w:gz') as t:
 for p in files+[R/'file-manifest.json']:t.add(p,arcname=str(p.relative_to(R)),recursive=False)
receipt={'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'archive_bytes':archive.stat().st_size,'file_count':len(files),'private_process_environment_excluded':True}
(R/'archive-receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))
