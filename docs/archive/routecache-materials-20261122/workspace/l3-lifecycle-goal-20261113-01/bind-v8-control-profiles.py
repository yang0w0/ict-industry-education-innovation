"""Rebind unchanged full engineering profiles to the tested answer delivery."""
import json
from pathlib import Path
import shutil
import benchlib as b

old=b.ROOT/'control-profiles-v7';out=b.ROOT/'control-profiles-v8'
receipt=b.a.read(old/'FROZEN.json')
qualified=b.a.read(b.ROOT/'qualified/v8-answer/QUALIFIED.json')
assert b.a.sha(b.ROOT/'qualified/v8-answer/gateway.exe')==qualified['binary_sha256']
assert b.a.sha(b.ROOT/'qualified/v8-answer/tested-source.zip')==qualified['source_zip_sha256']
out.mkdir(exist_ok=False)
for record in receipt['profiles'].values():
    source=old/record['path'];assert b.a.sha(source)==record['sha256']
    shutil.copy2(source,out/record['path'])
receipt.update(status='FROZEN_V8_ENGINEERING_CONTROLS_NATIVE_NOT_RUN_NOT_FINAL',
    parent_manifest_sha256=b.a.sha(old/'FROZEN.json'),source_export='qualified/v8-answer/tested-source.zip',
    source_zip_sha256=qualified['source_zip_sha256'],qualified_map='qualified/v8-answer/QUALIFIED.json',
    binary_sha256=qualified['binary_sha256'],
    limits=['Exact native lifecycle and C32 measurements pending; no candidate adopted.',
        'v7 controlled holdout utility failed; v8 response-envelope fix does not establish semantic generalization or restored seed admission.',
        'A candidate developed from exposed holdout findings needs a fresh unseen final set.',
        'Formal directD/G target belongs to integration; historical proxyB is separate.'])
b.save(out/'FROZEN.json',receipt)
with (b.ROOT/'handoff-cache.md').open('a',encoding='utf-8') as f:
    f.write('\n## v8完整工程对照（未实跑）\n\n`control-profiles-v8/FROZEN.json` 将六份原完整配置逐字节绑定答案交付v8的831文件和已测二进制；每份配置SHA与v7相同，未改变安全门、TTL、上下文、score/margin、D/L/权重、预算或原池。新SSE修复不等于已修复泛化误拒；完整配置仍仅供工程分解，不是终测提名。memo线可引用该完整guard-only/Gref，再另冻自己的有效端口及功能配置。\n')
print('six unchanged full profiles rebound to qualified v8; native NOT_RUN')
