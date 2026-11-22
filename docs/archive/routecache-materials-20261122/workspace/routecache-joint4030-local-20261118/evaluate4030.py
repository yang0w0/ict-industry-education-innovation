"""Acceptance uses aggregate statistics; never cherry-picks requests/windows."""
import hashlib,json,pathlib,sys
def evaluate(d,g,quality):
 def metric(a,group,name,key):return (a['groups'][group] if group else a['metrics'])[name][key]
 dt=metric(d,None,'ttft_ms','p99');gt=metric(g,None,'ttft_ms','p99')
 dp=metric(d,'generation','delivery_tpot_ms','mean');gp=metric(g,'generation','delivery_tpot_ms','mean')
 checks={
  'full_c64':all(a['concurrency']==64 and a['peak_observed_client_concurrency']==64 and a['dispatch_span_seconds']>=59 for a in [d,g]),
  'complete_records':all(a['native_summary'].get('is_complete') and a['counts']['requests']==a['counts']['native_raw_records']==a['counts']['native_metric_records'] for a in [d,g]),
  'zero_transport_failures':all(a['counts']['failed']==0 and a['counts']['truncated']==0 for a in [d,g]),
  'valid_measurements':all(a['counts'].get('successful_requests_missing_usage')==0 and a['counts'].get('oracle_unmeasured')==0 and not a['counts'].get('measurement_errors') for a in [d,g]),
  'seed_and_reuse_quality':quality.get('seed_count')==64 and quality.get('seed_correct')==64 and quality.get('new_reused')==0 and quality.get('oracle_wrong')==0,
  'ttft_p99_40pct':dt>0 and gt<=.60*dt,
  'origin_tpot_mean_30pct':dp>0 and gp<=.70*dp,
  'origin_tpot_p99_not_worse':metric(g,'generation','delivery_tpot_ms','p99')<=metric(d,'generation','delivery_tpot_ms','p99'),
  'rps_not_worse':g['success_rps_including_drain']>=d['success_rps_including_drain'],
 }
 return {'checks':checks,'target_met':all(checks.values()),'formal_acceptance':False,'ttft_p99_gain':1-gt/dt if dt>0 else None,'origin_tpot_mean_gain':1-gp/dp if dp>0 else None,'gateway':{'ttft_p99_ms':gt,'origin_tpot_mean_ms':gp,'origin_tpot_p99_ms':metric(g,'generation','delivery_tpot_ms','p99'),'all_delivery_tpot_mean_ms':metric(g,None,'delivery_tpot_ms','mean'),'rps':g['success_rps_including_drain'],'model_wrong_answers':g['counts']['oracle_wrong']},'direct_model_wrong_answers':d['counts']['oracle_wrong']}
def main(root):
 root=pathlib.Path(root);pairs=[]
 receipt=json.loads((root/'build-receipt.json').read_text())
 expected_input=hashlib.sha256((root/'inputs/main.jsonl').read_bytes()).hexdigest()
 for dp in sorted(root.glob('C64-*-D/analysis.json')):
  gp=dp.parent.with_name(dp.parent.name[:-1]+'G')/'analysis.json'
  qp=gp.parent/'reuse-quality.json'
  if not gp.exists() or not qp.exists():continue
  d=json.loads(dp.read_text());g=json.loads(gp.read_text());q=json.loads(qp.read_text())
  dm=json.loads((dp.parent/'manifest.json').read_text());gm=json.loads((gp.parent/'manifest.json').read_text())
  result=evaluate(d,g,q)
  result['checks']['same_inputs_and_engines']=dm['input_sha256']==gm['input_sha256']==expected_input and dm['engine_identities']==gm['engine_identities']
  mode=dp.parent.name.split('-')[-2]
  result['checks']['frozen_binary']=dm['gateway_sha256']==gm['gateway_sha256']==receipt['baseline_binary_sha256' if mode=='baseline' else 'binary_sha256']
  result['checks']['full_issue_duration']=dm['issue_seconds']==gm['issue_seconds']==60
  if mode in ['shadow','enforce']:
   stats=[]
   for path in [gp.parent/'diagnostics/before-instances.json',gp.parent/'diagnostics/after-instances.json']:
    stats.append(json.loads(path.read_text()).get('first_token_joint',{}) if path.exists() else {})
   before,after=stats
   delta={k:after.get(k,0)-before.get(k,0) for k in ['evaluated','supported','alternatives','preferred_changes']}
   result['joint_signal']=dict(mode=after.get('mode'),**delta)
   result['checks']['joint_signal_effective']=after.get('mode')==mode and delta['supported']>0 and (delta['preferred_changes']>0 if mode=='enforce' else delta['preferred_changes']==0)
  result['target_met']=all(result['checks'].values());result['pair']=dp.parent.name[:-2];pairs.append(result)
 enforce=[p for p in pairs if '-enforce' in p['pair']]
 expected={f'C64-r{i}-enforce' for i in range(1,4)}
 out={'pairs':pairs,'required_enforce_repeats':3,'target_met_three_repeats':{p['pair'] for p in enforce}==expected and all(p['target_met'] for p in enforce),'formal_acceptance':False,'scope':'TTFT P99 all valid responses; TPOT request mean on origin only; failures retained separately; zero-valued cache delivery not used to meet TPOT target'}
 (root/'target4030-summary.json').write_text(json.dumps(out,indent=2));return out
if __name__=='__main__':print(json.dumps(main(sys.argv[1] if len(sys.argv)>1 else pathlib.Path(__file__).parent)))
