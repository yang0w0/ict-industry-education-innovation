"""Prepare a separate offline support revision; never start a service or request."""
from pathlib import Path
import difflib
import hashlib
import json
import ast
from native_run import verify_native

ROOT = Path(__file__).resolve().parent
SUPPORT = ROOT / 'native/support-yaml-v4'
SEAL = ROOT / 'native/NATIVE-SUPPORT-SEAL-v4.json'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def write_once(path, value):
    data = value.encode('utf-8')
    if path.exists():
        assert path.read_bytes() == data, str(path)
    else:
        path.write_bytes(data)

def main():
    parent = verify_native()
    assert parent == 'aa4a090b0d47ab658d26199080de2332c0a24fc4ab5e4f701d47c52a937f5a01'
    SUPPORT.mkdir(exist_ok=True)
    original = (ROOT / 'native_run.py').read_bytes().decode('utf-8')
    nl = '\r\n' if '\r\n' in original else '\n'
    old = nl.join(["        save(folder/'qdrant.json',qcfg)", "        q=Owned(folder,'qdrant',[plan['qdrant'],'--config-path',folder/'qdrant.json','--disable-telemetry'],48333,'/readyz',[48333,48334]);owned.append(q)"])
    new = nl.join(["        qdrant_config=(folder/'qdrant.yaml').resolve()", "        save(qdrant_config,qcfg)", "        if not qdrant_config.is_absolute() or not qdrant_config.is_file():", "            raise FileNotFoundError('absolute Qdrant config missing: '+str(qdrant_config))", "        q=Owned(folder,'qdrant',[plan['qdrant'],'--config-path',qdrant_config,'--disable-telemetry'],48333,'/readyz',[48333,48334]);owned.append(q)"])
    assert original.count(old) == 1
    revised = original.replace(old, new)
    assert revised.count("'native/NATIVE-SEAL.json'") == 2
    revised = revised.replace("'native/NATIVE-SEAL.json'", "'native/NATIVE-SUPPORT-SEAL-v4.json'")
    # Exact reversibility proves there are no unrelated driver edits.
    assert revised.replace("'native/NATIVE-SUPPORT-SEAL-v4.json'", "'native/NATIVE-SEAL.json'").replace(new, old) == original
    evaluator = (ROOT / 'native_evaluate.py').read_bytes().decode('utf-8')
    before = 'from native_run import verify_native, file_sha, PLANROOT'
    after = 'from native_run_yaml_v4 import verify_native, file_sha, PLANROOT'
    assert evaluator.count(before) == 1
    revised_eval = evaluator.replace(before, after)
    assert revised_eval.replace(after, before) == evaluator
    for name, body in [('native_run_yaml_v4.py', revised), ('native_evaluate_yaml_v4.py', revised_eval)]:
        ast.parse(body, filename=name)
        write_once(ROOT / name, body)
    diff = ''.join(difflib.unified_diff(original.splitlines(True), revised.splitlines(True), fromfile='native_run.py (frozen v3)', tofile='native_run_yaml_v4.py'))
    diff += ''.join(difflib.unified_diff(evaluator.splitlines(True), revised_eval.splitlines(True), fromfile='native_evaluate.py (frozen v3)', tofile='native_evaluate_yaml_v4.py'))
    write_once(SUPPORT / 'CHANGE.diff', diff)
    observed = ROOT / 'native/runs/native-v7-01/native-v7-G0-v1/qdrant.json'
    assert observed.is_absolute() and observed.is_file()
    json.loads(observed.read_bytes())
    checks = {'status': 'PASS_OFFLINE_ONLY', 'parent_native_seal_sha256': parent, 'exact_driver_reverse_diff': True, 'changes': ['Qdrant CLI config filename .json -> .yaml; same qcfg and save serializer', 'Resolve absolute path and verify file exists before launch', 'Route new driver/evaluator integrity checks to the separate support seal'], 'candidate_source_binary_configs_unchanged': True, 'input_GT_judge_unchanged': True, 'request_initiation_budget_seconds': 900, 'ports_unchanged': True, 'old_failed_run_untouched': True, 'observed_old_config_exists': True, 'observed_old_config_is_valid_JSON': True, 'runtime_yaml_acceptance': 'NOT_RUN_REQUIRES_NEW_SINGLE_USE_GRANT', 'service_or_candidate_execution': 0}
    write_once(SUPPORT / 'OFFLINE-CHECKS.json', json.dumps(checks, ensure_ascii=True, indent=2) + '\n')
    parent_manifest = json.loads((ROOT / 'native/NATIVE-SEAL.json').read_text(encoding='utf-8'))
    files = dict(parent_manifest['files'])
    for relative in ['native/NATIVE-SEAL.json', 'native_run_yaml_v4.py', 'native_evaluate_yaml_v4.py', 'prepare_native_yaml_v4.py', 'native/support-yaml-v4/CHANGE.diff', 'native/support-yaml-v4/OFFLINE-CHECKS.json']:
        files[relative] = sha(ROOT / relative)
    manifest = {'version': 4, 'kind': 'SEPARATE_NATIVE_SUPPORT_YAML_SUFFIX_FIX', 'parent_native_seal_sha256': parent, 'files': files, 'input_version': 3, 'request': 'holdout-native-v1', 'request_initiation_budget_seconds': 900, 'old_grant_consumed_failed': 'native-v7-01', 'new_single_use_grant_required': True, 'sealed_before_requests': True}
    write_once(SEAL, json.dumps(manifest, ensure_ascii=True, indent=2) + '\n')
    for name, expected in files.items():
        assert sha(ROOT / name) == expected, name
    from native_run_yaml_v4 import verify_native as verify_new
    assert verify_new() == sha(SEAL)
    print(json.dumps({'status': 'PASS_OFFLINE_ONLY', 'support_seal_sha256': sha(SEAL), 'parent_seal_unchanged': parent, 'bound_files': len(files), 'runtime_execution': 0}))

if __name__ == '__main__':
    main()
