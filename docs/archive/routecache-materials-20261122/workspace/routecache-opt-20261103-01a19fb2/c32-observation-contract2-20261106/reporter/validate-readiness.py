"""Small receipts only. Existing l32fx is a duplicate fixture, never new data."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
import hashlib,io,json,time,unittest
from schema import DESIGN,TABLES,BoundedOutput,CAPACITY,ROOT
from report_abba import analyze_arm,compare,validate_protocol,LABELS,OLD,ADJUDICATION

HERE=Path(__file__).resolve().parent
def identity(path):
 with path.open('rb') as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
 return {'path':str(path),'bytes':path.stat().st_size,'sha256':sha}
def main():
 tool_names=('schema.py','report_abba.py','test_reporter.py','validate_readiness.py');tools_before=[identity(HERE/n) for n in tool_names]
 manifest_path=HERE.parent/'runner/plan.json';manifest=json.loads(manifest_path.read_text(encoding='utf8'));campaign=Path(manifest['campaign'])
 if not campaign.is_absolute() or campaign.resolve()!=(ROOT/'ep32').resolve():raise AssertionError('physical campaign must be exact plan-bound ep32')
 prepared=[validate_protocol(campaign/f'a{i:02}',label) for i,label in enumerate(LABELS,1)]
 if not all(p['passed'] for p in prepared):raise AssertionError(prepared)
 log=io.StringIO();suite=unittest.defaultTestLoader.discover(str(HERE),pattern='test_reporter.py');tests=unittest.TextTestRunner(stream=log,verbosity=2).run(suite)
 (HERE/'serializer-tests.log').write_text(log.getvalue(),encoding='utf8')
 if not tests.wasSuccessful():raise SystemExit(log.getvalue())
 sink=BoundedOutput();start=time.perf_counter();fixture=ROOT/'l32fx/a02'
 a,ar,native=analyze_arm(fixture,'A1',sink,fixture=True);b,br,_=analyze_arm(fixture,'B1',sink,fixture=True)
 pairs={name:compare(ar,br,name,sink) for name in ('A1B1','A2B2')}
 assert a['integrity_passed'] and b['integrity_passed'],(a['issues'],b['issues'])
 assert a['requests']==b['requests']==20028 and a['HIT_verdicts']=={'SAFE_REPLAY':3746}
 assert a['initialization_guard_observed']['decision_denominator']==4 and a['initialization_guard_observed']['submitted']==4
 assert a['A_membership_source_inferred']['initialization_rejected_source_inferred']==4
 assert a['A_membership_source_inferred']['fit_accepted_source_inferred']==253 and a['A_membership_source_inferred']['cal_accepted_source_inferred']==231
 assert sink.counts['cells']<=10+2*len(b['B_checkpoint_projection_times'])
 assert pairs['A1B1']['common']==pairs['A2B2']['common']==20028
 assert all(v['delta_ttft']['min']==v['delta_ttft']['max']==0 and v['delta_tpot']['min']==v['delta_tpot']['max']==0 for p in pairs.values() for v in p['groups'].values())
 assert a['metrics']['ttft_p50_ms']=='320.52835' and a['metrics']['tpot_p50_ms']=='13.607784343715238'
 bounds=sink.close()
 old=json.loads(CAPACITY.read_text(encoding='utf8'))
 delta=104328*4;derived=old['report_design']['derived_total_bytes']+delta
 capacity={'schema':'report_capacity_v2_pre_activation','source_capacity':identity(CAPACITY),'change':'fit/cal count columns3→5 bytes for A<=48004, B<=256; per-cell486→490','additional_bytes':delta,'derived_report_bytes':derived,'reserved_report_bytes':201326592,'remaining_bytes':201326592-derived,'group_forecast_bytes_unchanged':2924431086,'request_row_bytes':582,'request_max_rows':192016,'pair_row_bytes':221,'pair_max_rows':96008,'cell_row_bytes':490,'cell_max_rows':104328,'aggregate_row_bytes':1024,'aggregate_max_rows':260,'headers_indexes_budget':524288,'summary_receipts_budget':4194304,'all_column_widths':{name:DESIGN[prefix+'_columns_max_bytes'] for name,(prefix,_,_) in TABLES.items()}}
 (HERE/'capacity-v2.json').write_text(json.dumps(capacity,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 contract={'schema':'bound_four_gateway_reporter_contract_v1','execution_order':['A1','B1','B2','A2'],'pairs':[['A1','B1'],['A2','B2']],'physical_campaign':str(campaign),'delivery_manifest':identity(manifest_path),'arm_directories':{label:str(campaign/f'a{i:02}/batches/c032-gateway') for i,label in enumerate(('A1','B1','B2','A2'),1)},'profile':'G for every arm; no D/direct inference','prepared_protocols':prepared,'unknown_encoding':'U in single/short fields; UNKNOWN otherwise; no absent→zero conversion','A_cells':'one static final-membership record; count/timestamps SOURCE_INFERRED; numeric model/error only if visible in actual decision, else UNKNOWN; supported U for timeless static record','B_cells':'<=2 queried node projections from the LAST actual decision in each20s epoch, selected by ModelReadAt+sequence; read timestamps recorded per epoch. This is last observed decision as of read, NOT epoch-end current residency. Other resident cells and actual slot count UNKNOWN; no key-union<=64 assumption (mid-epoch reclaim exists).','initialization':'all four CSV rows and all submitted feedback included; observed guard/acceptance/reasons and pre-native20s clock bins separately counted; source warmup rejection explicitly inferred for old A. Native metric/group denominators exclude init.','A_observation_accepted':'U when old flat field absent; source-derived acceptance reported separately','no_future_fill':'completed feedback used only for explicit offline membership reconstruction; never alters original decision fields','raw_retention':'all native UUIDs plus four initialization rows; errors retained via SHA and original raw; any bound violation fails whole report without truncation','outputs':['requests.csv','common.csv','cells.csv','epoch-aggregate.jsonl','all-native-metrics.json','SUMMARY.json','adjudication-input.json','verdict-v2.json','input-identities.json','REPORT.md','report-receipt.json'],'bound_per_request_columns':21,'capacity':capacity,'adjudication_freeze':identity(ADJUDICATION/'freeze-v2.json'),'actual_run_command':'python report_abba.py --campaign <plan.campaign> --output <fresh-report-directory>','noise_policy':'no heavy reporting while any performance arm active; only after all four close or a hard failure'}
 (HERE/'report-contract.json').write_text(json.dumps(contract,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 tools_after=[identity(HERE/n) for n in tool_names]
 if tools_before!=tools_after:raise AssertionError('reporter tools changed during validation')
 for prepared_arm in prepared:
  p=prepared_arm['protocol_identity']
  if identity(Path(p['path']))!=p:raise AssertionError('prepared protocol changed during reporter validation')
 if identity(manifest_path)!=contract['delivery_manifest']:raise AssertionError('physical campaign manifest changed during reporter validation')
 receipt={'schema':'bound_reporter_readiness_v1','passed':True,'at_beijing':datetime.now(timezone(timedelta(hours=8))).isoformat(),'synthetic_test_methods':tests.testsRun,'fixture_only':True,'fixture_mapping':{k:str(fixture) for k in ('A1','B1','B2','A2')},'real_arm_reads':2,'logical_four_G_pair_tests':True,'fixture_requests_per_arm':20028,'fixture_HIT_correct_SAFE_REPLAY':3746,'fixture_errors_preserved':0,'fixture_initialization_training_events':4,'fixture_A_source_inferred_fit_cal':[253,231],'prepared_actual_protocol_headers_passed':all(p['passed'] for p in prepared),'prepared_protocols':prepared,'new_performance_data':False,'fixture_native_mean_P50_P95_P99_recomputed':True,'fixture_pair_delta_all_zero':True,'actual_verdict_generated':False,'native_P50_definition':'zero-based (n-1)q linear interpolation; preserve raw native fields','elapsed_fixture_seconds':time.perf_counter()-start,'serializer_bounds':bounds,'capacity_v2':identity(HERE/'capacity-v2.json'),'reserved_bytes':201326592,'boundbytes':derived,'contract':identity(HERE/'report-contract.json'),'tools':tools_after,'tool_inputs_unchanged':True,'retained_helpers':[identity(OLD),identity(OLD.parent/'hit_provenance.py'),identity(ROOT/'independent_verify.py')],'new_load_seconds':0,'new_budget_charge':0}
 if sum(p.stat().st_size for p in HERE.iterdir() if p.is_file())>524288:raise AssertionError('prep/header/index reserve exceeded')
 (HERE/'report-readiness.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps({k:receipt[k] for k in ('passed','synthetic_test_methods','fixture_requests_per_arm','elapsed_fixture_seconds','boundbytes','reserved_bytes','actual_verdict_generated')},ensure_ascii=False))
if __name__=='__main__':main()
