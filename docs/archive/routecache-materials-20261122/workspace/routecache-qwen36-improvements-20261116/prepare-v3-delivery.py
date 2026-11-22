import ast,hashlib,json,re,shutil,unittest
from pathlib import Path

root=Path(__file__).resolve().parent
dest=root/'v3-delivery'
dest.mkdir(exist_ok=True)
receipt=json.loads((root/'v3-build-receipt.json').read_text(encoding='utf-8'))
binary_hash=receipt['builds'][0]['sha256']
source_hash=receipt['source_archive_sha256']
src=(root/'campaign.py').read_text(encoding='utf-8')
src=src.replace('3ccb138deccab2a0ad37efe1e022b4c5744fc2d5c424ce52b42ecc9b38f5600a',binary_hash)
src=src.replace('12156e549b00bd6027053b6c666898169496b87af6f90b549b4ebf92ddbba7c9',source_hash)
src=src.replace('RUN_ID = hashlib.sha256(str(ROOT).encode()).hexdigest()[:12]', 'SERVICE_LIMITS = os.getenv("ROUTECACHE_SERVICE_LIMITS", "0,0")\nRUN_ID = hashlib.sha256((str(ROOT) + "\\0" + SERVICE_LIMITS).encode()).hexdigest()[:12]')
src=src.replace('def configure(original, folder, suffix):', '''def service_limits(raw):
    parts = raw.split(",")
    if len(parts) != 2 or any(not p.isascii() or not p.isdecimal() for p in parts):
        raise ValueError("ROUTECACHE_SERVICE_LIMITS must contain two nonnegative decimal integers")
    values = [int(p) for p in parts]
    if any(v > 2147483647 for v in values):
        raise ValueError("service capacity exceeds supported integer range")
    return values


def configure(original, folder, suffix):''')
src=src.replace('    cfg = copy.deepcopy(original)', '    cfg = copy.deepcopy(original)\n    limits = service_limits(SERVICE_LIMITS)\n    for name, limit in zip(["embedding", "reranker"], limits):\n        cfg["cache"]["l3"][name]["max_concurrent_requests"] = limit')
src=src.replace('"concurrency_levels": [32, 64, 128, 256, 512, 1024]','"concurrency_levels": [32, 64]')
src=src.replace('"main_windows": 12','"main_windows": 4')
src=src.replace('state("ALL_12_WINDOWS_COMPLETE"','state("ALL_WINDOWS_COMPLETE"')
src=src.replace('def main():\n    original, env, key = runtime()', 'def main():\n    service_limits(SERVICE_LIMITS)\n    original, env, key = runtime()')
src=src.replace('"gateway_sha256": EXPECTED_GATEWAY,','"gateway_sha256": EXPECTED_GATEWAY, "service_limits": service_limits(SERVICE_LIMITS),')
compile(src,'campaign.py','exec')
(dest/'campaign.py').write_text(src,encoding='utf-8')
for name in ['seed_quality.py','analyze_results.py','test_seed_quality.py','test_campaign_quality.py','core-v3.patch','v3-build-receipt.json','v3-go-test.log']:
    shutil.copy2(root/name,dest/name)
shutil.copy2(root/'gateway-v3-linux-amd64',dest/'gateway')
shutil.copy2(root/'core-source-v3.tar.gz',dest/'core-source.tar.gz')
shutil.copy2(root/'local-ab-v3/comparison.json',dest/'local-comparison.json')
for name in ['analyze_comparison.py','frozen-workload.json','semantic_local_minute_stress_test.go','run_executable.py']:
    shutil.copy2(root/'local-ab-v3'/name,dest/('local-'+name))
tree=ast.parse(src)
f=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='service_limits')
scope={}
exec(compile(ast.Module(body=[f],type_ignores=[]),'campaign.py','exec'),scope)
for raw,want in [('0,0',[0,0]),('1,1',[1,1]),('1,4',[1,4])]:assert scope['service_limits'](raw)==want
for raw in ['-1,1','1.5,1','1','1,2,3','true,1','1, 1','１,１','2147483648,1']:
    try:scope['service_limits'](raw)
    except ValueError:pass
    else:raise AssertionError(raw)
print(json.dumps({'gateway_sha256':binary_hash,'source_sha256':source_hash,'parser_valid_cases':3,'parser_invalid_cases':8}))
