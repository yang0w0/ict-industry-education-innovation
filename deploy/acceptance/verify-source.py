#!/usr/bin/env python3
"""Verify source before compilation, on the authorized isolated build host."""
import argparse
import json
from pathlib import Path
from source_integrity import describe_source


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',required=True,type=Path)
    parser.add_argument('--receipt',required=True,type=Path)
    parser.add_argument('--trusted-manifest-sha256')
    parser.add_argument('--isolated-build-host',action='store_true')
    args=parser.parse_args()
    if not args.isolated_build_host:parser.error('Lineage replay creates a temporary source tree; use the isolated build host only.')
    result=describe_source(args.source,args.trusted_manifest_sha256)
    args.receipt.parent.mkdir(parents=True,exist_ok=True)
    # The receipt excludes source contents and external/local absolute paths.
    receipt={key:value for key,value in result.items() if key!='files'}
    receipt['file_count']=len(result['files'])
    receipt['execution_validation']='not_inferred_from_source_integrity'
    args.receipt.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(receipt,ensure_ascii=False))


if __name__=='__main__':main()
