#!/usr/bin/env python3
"""Install only manifest-owned, independently verified L3 resource files."""
import sys
sys.dont_write_bytecode=True
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil


def digest(path):
    with path.open('rb') as source:return hashlib.file_digest(source,'sha256').hexdigest()


def safe_path(root,name):
    relative=PurePosixPath(name)
    if relative.is_absolute() or '..' in relative.parts or '\\' in name:raise ValueError('Unsafe resource path')
    path=root.joinpath(*relative.parts)
    if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():raise ValueError('Resource path escapes its owned directory')
    return path


def verify(root,anchor):
    manifest_path=root/'RESOURCE-MANIFEST.json'
    if not anchor or digest(manifest_path)!=anchor:raise ValueError('External resource manifest SHA256 does not match')
    value=json.loads(manifest_path.read_text(encoding='utf-8'))
    if value.get('schema')!='routecache_l3_resource_manifest_v1' or value.get('platform')!='linux-x64':raise ValueError('Unsupported resource manifest')
    files=value.get('files')
    if not isinstance(files,list) or not files or len(files)>500:raise ValueError('Invalid resource manifest inventory')
    names=set()
    for record in files:
        name=record['path']
        if name in names:raise ValueError('Duplicate resource inventory path')
        names.add(name);path=safe_path(root,name)
        if not path.is_file() or path.stat().st_size!=record['bytes'] or digest(path)!=record['sha256']:raise ValueError('Resource identity mismatch: '+name)
    actual={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
    if actual-names-{'RESOURCE-MANIFEST.json','INSTALL-OWNERSHIP.json'}:raise ValueError('Unowned file in resource payload')
    return value


def install(source,destination,anchor,upgrade_state=None):
    if not source.is_absolute() or not destination.is_absolute():raise ValueError('Absolute resource and destination paths required')
    source=source.resolve();destination=destination.resolve()
    if not source.is_absolute() or not destination.is_absolute() or destination.exists() or destination.is_relative_to(source):raise ValueError('Installation needs a new absolute destination outside payload')
    manifest=verify(source,anchor)
    updated=None
    if upgrade_state is not None:
        if not upgrade_state.is_absolute():raise ValueError('Absolute upgrade state directory required')
        upgrade_state=upgrade_state.resolve()
        updated=json.loads((upgrade_state/'instance.json').read_text(encoding='utf-8'))
        processes=json.loads((upgrade_state/'processes.json').read_text(encoding='utf-8'))
        models={a['id']:a['sha256'] for a in manifest['assets'] if a['id'] in ('embedding','reranker')}
        if updated.get('schema')!='routecache_cpu_l3_instance_v1' or updated.get('state_dir')!=str(upgrade_state) or processes.get('instance_id')!=updated.get('instance_id') or processes.get('processes'):
            raise ValueError('Upgrade requires a stopped, owned instance ledger')
        if manifest.get('profile')!='cpu-l3' or models!=updated.get('model_asset_sha256'):
            raise ValueError('Model assets changed; existing collection cannot be silently reused')
        if upgrade_state.is_relative_to(destination):raise ValueError('Upgrade must retain data outside program destination')
    destination.mkdir(parents=True)
    ownership={'schema':'routecache_l3_install_ownership_v1','resource_manifest_sha256':anchor,'version':manifest['version'],'files':[]}
    for record in manifest['files']+[{'path':'RESOURCE-MANIFEST.json','sha256':anchor}]:
        original=safe_path(source,record['path']);target=safe_path(destination,record['path'])
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(original,target)
        ownership['files'].append({'path':record['path'],'sha256':record['sha256']})
    (destination/'INSTALL-OWNERSHIP.json').write_text(json.dumps(ownership,indent=2)+'\n',encoding='utf-8')
    if updated is not None:
        transition={'schema':'routecache_l3_upgrade_transition_v1','instance_id':updated['instance_id'],'ports':updated['ports'],
                    'from_resources':updated['resources'],'from_manifest_sha256':updated['resource_manifest_sha256'],
                    'to_resources':str(destination),'to_manifest_sha256':anchor,'model_asset_sha256':updated['model_asset_sha256']}
        transition_path=upgrade_state/'upgrade-transition.json.new'
        transition_path.write_text(json.dumps(transition,indent=2)+'\n',encoding='utf-8');transition_path.replace(upgrade_state/'upgrade-transition.json')
        updated.update(resources=str(destination),resource_manifest_sha256=anchor,source_commit=manifest['source_commit'])
        temporary=upgrade_state/'instance.json.new'
        temporary.write_text(json.dumps(updated,indent=2)+'\n',encoding='utf-8');temporary.replace(upgrade_state/'instance.json')
        ownership['upgrade_existing_data_preserved']=True
    return ownership


def uninstall(resources,state):
    """Caller must stop its verified instances first. Changed/unlisted data is retained."""
    if not resources.is_absolute() or not state.is_absolute():raise ValueError('Absolute resource and state paths required')
    resources=resources.resolve();state=state.resolve()
    if not state.is_dir():raise ValueError('Owned user state directory must exist before uninstall')
    if state.is_relative_to(resources):raise ValueError('User state must remain outside the program installation')
    run=state/'processes.json'
    if run.exists() and json.loads(run.read_text(encoding='utf-8')).get('processes'):raise ValueError('Stop and verify owned L3 services before uninstall')
    ownership=json.loads((resources/'INSTALL-OWNERSHIP.json').read_text(encoding='utf-8'))
    if ownership.get('schema')!='routecache_l3_install_ownership_v1':raise ValueError('Installation ownership is unavailable')
    retained=[];removed=[]
    for item in ownership['files']:
        path=safe_path(resources,item['path'])
        if path.exists():
            if path.is_file() and digest(path)==item['sha256']:path.unlink();removed.append(item['path'])
            else:retained.append(item['path'])
    receipt={'schema':'routecache_l3_uninstall_receipt_v1','removed_owned_files':removed,'retained_modified_files':retained,
             'user_state_preserved':state.exists(),'unlisted_files_preserved':True}
    (state/'uninstall-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    return receipt


if __name__=='__main__':
    parser=argparse.ArgumentParser();sub=parser.add_subparsers(dest='command',required=True)
    add=sub.add_parser('install');add.add_argument('--source',required=True,type=Path);add.add_argument('--destination',required=True,type=Path);add.add_argument('--manifest-sha256',required=True);add.add_argument('--upgrade-state',type=Path)
    remove=sub.add_parser('uninstall');remove.add_argument('--resources',required=True,type=Path);remove.add_argument('--state-dir',required=True,type=Path)
    args=parser.parse_args()
    result=install(args.source,args.destination,args.manifest_sha256,args.upgrade_state) if args.command=='install' else uninstall(args.resources,args.state_dir)
    print(json.dumps(result,ensure_ascii=False))
