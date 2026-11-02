#!/usr/bin/env python3
"""Download pinned prebuilt resources on an explicitly dedicated new server; no SDK/Git."""
import sys
sys.dont_write_bytecode=True
import argparse
import json
import os
from pathlib import Path
import platform
import build_resources as B
import install_resources as I
import l3ctl as L


def require_dedicated(value):
    if not value or platform.system()!='Linux':raise ValueError('Online installation requires an explicitly dedicated Linux server')
    # Refuse known benchmark processes, regardless of this install's directory.
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():continue
        try:name=(proc/'comm').read_text().strip()
        except (FileNotFoundError,PermissionError,ProcessLookupError):continue
        if name.startswith(('loadgen','gateway-paginat','gateway-closed','search-driver')):
            raise ValueError('An active benchmark process exists; online resource installation refused')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--bootstrap-manifest-sha256',required=True);parser.add_argument('--download-root',type=Path,required=True);parser.add_argument('--destination',type=Path,required=True);parser.add_argument('--state-dir',type=Path,required=True);parser.add_argument('--base-port',type=int,default=18890);parser.add_argument('--dedicated-server',action='store_true');parser.add_argument('--asset-cache',type=Path)
    args=parser.parse_args();require_dedicated(args.dedicated_server)
    here=Path(__file__).resolve().parent
    if not args.destination.is_absolute() or not args.state_dir.is_absolute() or args.destination.exists() or args.state_dir.exists():raise ValueError('Use new absolute program and data directories')
    payload,package=B.build(args.download_root,online_bootstrap=here,bootstrap_anchor=args.bootstrap_manifest_sha256,asset_cache=args.asset_cache)
    I.install(payload,args.destination,package['resource_manifest_sha256'])
    configured=L.configure(args.destination,args.state_dir,package['resource_manifest_sha256'],args.base_port)
    receipt={'schema':'routecache_l3_online_install_v1','success':True,'source_commit':I.verify(args.destination,package['resource_manifest_sha256'])['source_commit'],
             'package':package,'configuration':configured,'compiled_on_server':False,'downloaded_generation_model':False,
             'services_started':False,'asset_source':'locked publisher downloads' if args.asset_cache is None else 'individually hash-verified supplied download cache',
             'isolation':'explicit dedicated-server selection and known benchmark-process refusal; no host ownership is inferred from directory alone'}
    B.save(args.download_root/'online-install-receipt.json',receipt);print(json.dumps(receipt,ensure_ascii=False))


if __name__=='__main__':main()
