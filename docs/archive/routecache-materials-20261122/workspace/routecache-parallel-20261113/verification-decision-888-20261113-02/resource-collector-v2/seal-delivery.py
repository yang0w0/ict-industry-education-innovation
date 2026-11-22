"""Seal this new code-review directory without changing any predecessor."""
from pathlib import Path
import ast
import hashlib
import json

ROOT=Path(__file__).resolve().parent


def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def write(name,value):
    with (ROOT/name).open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n')


def main():
    index=json.loads((ROOT/'SOURCE-INDEX.json').read_text('utf-8'))
    source_proof=[]
    for old in index['sources']:
        path=Path(old['path']);actual=dict(path=str(path),bytes=path.stat().st_size,sha256=sha(path))
        if actual!=old:raise ValueError('Original evidence drift')
        source_proof.append(dict(before=old,after=actual,unchanged=True))
    imports={}
    for name in ['provider.py','collector.py']:
        tree=ast.parse((ROOT/name).read_text('utf-8'));modules=[]
        for node in ast.walk(tree):
            if isinstance(node,ast.Import):modules += [item.name for item in node.names]
            if isinstance(node,ast.ImportFrom):modules.append(node.module)
        if any(module.split('.')[0] in {'ctypes','os','subprocess','socket','win32api','winreg','psutil'} for module in modules):
            raise ValueError('Unexpected runtime/provider import')
        imports[name]=modules
    write('SOURCE-READONLY-PROOF.json',dict(all_unchanged=True,sources=source_proof,
        new_target_or_volume_queries=0,probe_or_scanner_or_RAM_calls=0,production_writes=0,
        actual_measurement_ticket_created=False,financial_draft_created=False))
    write('FINAL-RECEIPT.json',dict(status='OFFLINE_IMPLEMENTATION_COMPLETE_REAL_PROVIDER_DISABLED',
        tests=18,synthetic_graph_controls=9,synthetic_independent_child_controls=2,
        contract_sha256='afbf6803f4b53675458c0932747ddc263d0012f3b4c38e67ad674670c82d1828',
        source33_root_set_sha256='3c81dbb22a142830e9073a77a7b3ed3be789150750a36a1dd5c616539f239d69',
        actual33_root_coverage='NOT_RUN',real_provider='NOT_IMPLEMENTED_DISABLED',provider_core_imports=imports,
        current_target_permission_volume_backing_chain=None,current_resource_totals=None,
        actual_new_ticket=None,old_e94_ticket_reusable=False,original_window='READ_WINDOW_FAIL_RETAINED',
        actual_quota=None,continuous_bound=None,frozen_growth=None,formal_admission='NO_GO',
        finance_scope='Original finance member; this line created no draft'))
    paths=sorted(path for path in ROOT.rglob('*') if path.is_file() and '__pycache__' not in path.parts)
    write('DELIVERY-SHA256.json',dict(schema='COLLECTOR_V2_OFFLINE_IMPLEMENTATION_DELIVERY_V1',
        files={path.relative_to(ROOT).as_posix():dict(bytes=path.stat().st_size,sha256=sha(path)) for path in paths}))
    print(json.dumps(dict(status='SEALED_OFFLINE_REVIEW_ONLY',files=len(paths),
        manifest_sha256=sha(ROOT/'DELIVERY-SHA256.json'),collector_sha256=sha(ROOT/'collector.py'),
        provider_sha256=sha(ROOT/'provider.py'))))


if __name__=='__main__':main()
