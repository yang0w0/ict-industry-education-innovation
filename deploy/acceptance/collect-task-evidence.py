#!/usr/bin/env python3
import argparse
import os
from pathlib import Path
from task_evidence import collect_task_evidence

parser=argparse.ArgumentParser()
parser.add_argument('--config',required=True,type=Path)
parser.add_argument('--resource',required=True,type=Path)
parser.add_argument('--output',required=True,type=Path)
parser.add_argument('--task-id',action='append')
parser.add_argument('--isolated-build-host',action='store_true')
args=parser.parse_args()
if not args.isolated_build_host or os.environ.get('GITHUB_ACTIONS')!='true':parser.error('Only the explicitly owned isolated hosted CI fixture may collect raw synthetic diagnostics.')
collect_task_evidence(args.config,args.resource,args.output,args.task_id)
