"""Independent small-audit composition only; starts no services or HTTP."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'ict-industry-education-innovation-develop/tests/l3-acceptance'))
import extreme_load as E
import finite_campaign as F
import json
import argparse
parser=argparse.ArgumentParser();parser.add_argument('--case-id',required=True)
args=parser.parse_args();root=Path(__file__).resolve().parents[1]
pair=F.pair_reference(root,args.case_id)
plan=E.read(pair['D']['plan']['path'])
pair['rps']=plan['rps_rational']
pair['scenario']=plan['scenario']
pair['tier']='L'+str(plan['evidence_tier'])
pair['round']=plan['round']
pair['seconds']=plan['formal_seconds']
pair['seed']=plan['rng_seed']
verdict=json.loads(json.dumps(F.inspect_pair(pair),default=str))
E.save(root/'main'/('pair-'+args.case_id+'.json'),pair)
E.save(root/'main'/('verdict-'+args.case_id+'.json'),verdict)
print(json.dumps(verdict))
