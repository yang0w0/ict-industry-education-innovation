"""Freeze unchanged six engineering configurations against tested v11 bytes."""
import shutil
import benchlib as b

old=b.ROOT/'control-profiles-v8'
out=b.ROOT/'control-profiles-v11'
record=b.a.read(old/'FROZEN.json')
qualified=b.ROOT/'qualified/v11-integer-reuse'
binding=b.a.read(qualified/'QUALIFIED.json')
assert b.a.sha(qualified/'gateway.exe')==binding['binary_sha256']
assert b.a.sha(qualified/'tested-source.zip')==binding['source_zip_sha256']
assert b.a.read(b.ROOT/'service/integer-contract-v11-01/RESULT.json')['passed']
out.mkdir(exist_ok=False)
for item in record['profiles'].values():
    path=old/item['path']
    assert b.a.sha(path)==item['sha256']
    shutil.copy2(path,out/item['path'])
record.update(status='FROZEN_V11_ENGINEERING_CONTROLS_NATIVE_C32_NOT_RUN',
    parent_manifest_sha256=b.a.sha(old/'FROZEN.json'),
    source_export='qualified/v11-integer-reuse/tested-source.zip',
    source_zip_sha256=binding['source_zip_sha256'],
    qualified_map='qualified/v11-integer-reuse/QUALIFIED.json',
    binary_sha256=binding['binary_sha256'],
    limits=['Same configuration bytes as v7/v8; all candidate native C32 observations still pending.',
        'v11 closed development integer proof passed, not generic holdout or performance.',
        'Recovery heat/score ties and right-censored D/L exposure require actual timelines.',
        'Full original pool is development-only due canonical/template leakage; final requires fresh unseen heldout.',
        'No optimum/configuration adopted. Final direct D/G target belongs to integration; proxy B is separate.'])
b.save(out/'FROZEN.json',record)
print('six unchanged profiles bound to tested v11; C32 NOT_RUN')
