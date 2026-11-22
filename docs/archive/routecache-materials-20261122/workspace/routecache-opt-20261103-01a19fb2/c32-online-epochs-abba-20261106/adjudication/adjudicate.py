"""Exact-decimal ABBA adjudicator. No network, processes, load or metric repair."""
from pathlib import Path
from fractions import Fraction
from decimal import Decimal, InvalidOperation, localcontext
import argparse, hashlib, json

HERE=Path(__file__).resolve().parent
RULES=HERE/'rules-v2.json'

def sha(path):
 with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def read(path):
 return json.loads(Path(path).read_text(encoding='utf-8-sig'),parse_float=Decimal)

def exact(value):
 if isinstance(value,bool) or value is None:raise ValueError('not a numeric metric')
 try:d=Decimal(str(value))
 except (InvalidOperation,ValueError):raise ValueError('invalid decimal')
 if not d.is_finite() or d<=0:raise ValueError('metric must be finite and positive')
 return Fraction(d)

def decimal(f):
 with localcontext() as c:
  c.prec=40
  return str(Decimal(f.numerator)/Decimal(f.denominator))

def evaluate(data,rules=None):
 rules=rules or read(RULES)
 result={'schema':'RouteCache_ABBA_verdict_v2','rule_version':2,'decision':'INCONCLUSIVE','b24_retained':True,
  'interpretation':rules['statistical_interpretation'],'pairs':[],'integrity_issues':[],'common_primary_gains':[],'same_protection_failures':[]}
 arms=data.get('arms') or {}
 for arm in rules['execution_order']:
  a=arms.get(arm)
  if not isinstance(a,dict) or a.get('integrity_passed') is not True:
   result['integrity_issues'].append(f'{arm}: integrity_passed is not true')
  for metric in rules['metrics']:
   try:exact((a or {}).get('metrics',{}).get(metric))
   except (ValueError,TypeError,AttributeError):result['integrity_issues'].append(f'{arm}/{metric}: missing or invalid')
 if result['integrity_issues']:return result
 failures=[];gains=[]
 for control,candidate in rules['pairs']:
  pair={'control':control,'candidate':candidate,'metrics':{},'failed_protections':[],'primary_gains':[]}
  for metric,spec in rules['metrics'].items():
   a=exact(arms[control]['metrics'][metric]);b=exact(arms[candidate]['metrics'][metric]);ratio=b/a
   threshold=Fraction(Decimal(spec['protection_ratio']));lower=spec['direction']=='lower'
   passed=ratio<=threshold if lower else ratio>=threshold
   item={'A':str(arms[control]['metrics'][metric]),'B':str(arms[candidate]['metrics'][metric]),'B_over_A':decimal(ratio),'B_over_A_exact':f'{ratio.numerator}/{ratio.denominator}',
    'protection_pass':passed,'protection_ratio':spec['protection_ratio'],'improvement_pct':decimal((1-ratio if lower else ratio-1)*100)}
   if not passed:pair['failed_protections'].append(metric)
   if 'primary_gain_ratio' in spec:
    gain=Fraction(Decimal(spec['primary_gain_ratio']));hit=ratio<=gain if lower else ratio>=gain
    item['primary_gain_pass']=hit;item['primary_gain_ratio']=spec['primary_gain_ratio']
    if hit:pair['primary_gains'].append(metric)
   pair['metrics'][metric]=item
  result['pairs'].append(pair);failures.append(set(pair['failed_protections']));gains.append(set(pair['primary_gains']))
 result['same_protection_failures']=sorted(set.intersection(*failures))
 result['common_primary_gains']=sorted(set.intersection(*gains))
 if result['same_protection_failures']:
  result['decision']='REJECT';result['reason']='same_protection_fails_in_both_pairs'
 elif any(failures):
  result['decision']='INCONCLUSIVE';result['reason']='single_pair_or_mixed_protection_failure'
 elif result['common_primary_gains']:
  result['decision']='CONDITIONAL_KEEP';result['reason']='all_protections_pass_and_common_primary_gain_at_least_3pct'
 else:
  result['decision']='NO_DEMONSTRATED_GAIN';result['reason']='all_protections_pass_but_no_same_primary_reaches_3pct_in_both_pairs'
 return result

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--input',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);args=ap.parse_args()
 freeze=HERE/'freeze-v2.json'
 if freeze.is_file():
  frozen=read(freeze)
  for identity in frozen['artifacts']:
   target=HERE/identity['name']
   if sha(target)!=identity['sha256']:raise SystemExit(f'frozen adjudication artifact changed: {target.name}')
 result=evaluate(read(args.input));result['rules_sha256']=sha(RULES);result['input_sha256']=sha(args.input)
 args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(result['decision'])

if __name__=='__main__':main()
