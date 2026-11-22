import pathlib,shutil,subprocess,sys
P=pathlib.Path(__file__).resolve().parent
R=P.parent/'routecache-batch8192-confirm-c64-20261118'
assert not R.exists();R.mkdir(mode=0o700)
names=['gateway','deployment-receipt.json','build-receipt.json','local-validation.json','gateway.patch','changed-source.tar.gz','changed-source-manifest.json','batch8192-receipt.json','run_c64.py','optimization_summary.py','backend_phases.py','package_evidence.py']
for name in names:shutil.copy2(P/name,R/name)
for name in ['prepare_c64.py','status.py','validate_c64.py','verify_final.py']:
 text=(P/name).read_text().replace(str(P),str(R))
 if name=='prepare_c64.py':text=text.replace("'batch8192-","'batch8192confirm-").replace("'batch8192_","'batch8192confirm_")
 (R/name).write_text(text)
subprocess.run([sys.executable,str(R/'prepare_c64.py')],check=True)
