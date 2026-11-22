"""Copy only audited read-only/lease/finalize helpers into this new root."""
import ast
from prepare import ROOT,sha
old=ROOT.with_name('joint-public-w1r2-20261114-02')/'controller.py'
text=old.read_text(encoding='utf-8');tree=ast.parse(text)
names={'safe_parent_env','audit_environment','inventory','lease_paths','check_leases','publish','heavy_snapshot','finalize'}
header="""from prepare import ROOT,read,sha,save
from pathlib import Path
import os,re,time,json
OWNER='01a1d356-9a61-7e83-856d-6fbbf3f7fe90'
COORD='01a1d26f-bfb4-7330-a17d-5cbcddcda329'
LEADER='01a1d4a5-a285-7a91-ba62-c3b0d6c07853'
LINE=ROOT.parents[1]
RUN_ID='joint-sse-capacity-cross-20261114-03-run-01'
PORTS=[]
def free_ports():return None
"""
for node in tree.body:
    if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='PARENT_ENV_KEYS' for t in node.targets):header+=ast.get_source_segment(text,node)+'\n'
    if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name in names:header+=ast.get_source_segment(text,node).replace('runs/public-run-all-01','runs/cross-01')+'\n\n'
target=ROOT/'runtime_contract.py';assert not target.exists();target.write_text(header,encoding='utf-8',newline='\n')
print('READY: audited lease/identity/finalize helper contract; no native execution')
