import unittest
from schema import DESIGN,TABLES,BoundedOutput,CapacityError,serialize
from report_abba import cell_row,stat,adjudicate

class SerializerBounds(unittest.TestCase):
 def test_exact_widest_rows(self):
  for table,(prefix,_,limit) in TABLES.items():
   row={key:'x'*width for key,width in DESIGN[prefix+'_columns_max_bytes'].items()}
   self.assertEqual(len(serialize(table,row)),limit)
 def test_no_truncation_escaping_or_overwidth(self):
  row={key:'U' for key in DESIGN['request_columns_max_bytes']}
  for value in ('x'*65,'comma,','line\n','汉字','quote"'):
   with self.subTest(value=value):
    row['native_uuid']=value
    with self.assertRaises(CapacityError):serialize('requests',row)
 def test_A_unbounded_fit_count_48004_is_preserved(self):
  row=cell_row('A1',0,('mock-a',0,2,0));row['fit_count']='48004';row['cal_count']='48004';serialize('cells',row)
  self.assertEqual(row['fit_count'],'48004')
 def test_counter_rejects_beyond_population(self):
  out=BoundedOutput();out.counts['requests']=192016
  with self.assertRaises(CapacityError):out.row('requests',{k:'U' for k in DESIGN['request_columns_max_bytes']})
 def test_error_and_unknown_request_row_is_retained(self):
  out=BoundedOutput();row={k:'U' for k in DESIGN['request_columns_max_bytes']};row.update(arm='B1',native_uuid='error-uuid',input_sha256='a'*64,input_ordinal='0',kind='NEW',cache_status='UNKNOWN',backend_id='UNKNOWN',status='503',ttft_ms='UNKNOWN',tpot_ms='UNKNOWN',backend_queue_ms='UNKNOWN',backend_decode_ms='UNKNOWN',guard_reason='UNKNOWN',observation_reason='NOT_SUBMITTED',processing_phase='UNKNOWN',error_sha256='b'*64)
  out.row('requests',row);self.assertEqual(out.close()['rows']['requests'],1)
 def test_quantile_is_original_linear_odd_even(self):
  self.assertEqual(stat([1,2,100])['p50'],2);self.assertEqual(stat([1,2,100,101])['p50'],51)
 def test_aggregate_max_envelope(self):
  out=BoundedOutput();row={k:48004 for k in DESIGN['aggregate_schema_keys']};row.update(arm='A1',epoch=2**64-1,window_start_ns=2**64-1,window_end_ns=2**64-1,used_cells='UNKNOWN',active_cells='UNKNOWN')
  for k in row:
   if k.startswith(('ttft_','tpot_')):row[k]=-1.0000000000000002e-6
  out.aggregate(row);self.assertLessEqual(out.aggregate_bytes,1024)
 def test_frozen_adjudication_uses_all_seven_protections(self):
  keys=('ttft_p99_ms','tpot_mean_ms','success_rps','ttft_p50_ms','tpot_p50_ms','fast_miss_ttft_p50_ms','fast_miss_tpot_p50_ms')
  arms={label:{'integrity_passed':True,'metrics':dict.fromkeys(keys,'100')} for label in ('A1','B1','B2','A2')}
  for b in ('B1','B2'):arms[b]['metrics']['ttft_p99_ms']='97';arms[b]['metrics']['success_rps']='99'
  self.assertEqual(adjudicate(arms)['decision'],'CONDITIONAL_KEEP')
  arms['B1']['metrics']['fast_miss_tpot_p50_ms']='103';self.assertEqual(adjudicate(arms)['decision'],'INCONCLUSIVE')

if __name__=='__main__':unittest.main(verbosity=2)
