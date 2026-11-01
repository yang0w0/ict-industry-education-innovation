import copy
import hashlib
import json
import unittest
from unittest.mock import patch
from perf_day import validate_calibration,failed_terminal,load_frozen_direct


def fixture():
    plan=dict(mode="direct_calibration",business_chat_cap=32,native_fixture_cap=0,
              warmup_count=8,formal_count=24,rps=8,concurrency=16,max_tokens=512,
              request_timeout_seconds=30,drain_seconds=10,wall_limit_seconds=90,
              mock_output_work_unit_range=[20,80],raw_SSE_capture=False,mock_port=49914,
              targets=["http://127.0.0.1:49914"],hard_limit_bytes=1073741824,
              early_stop_bytes=805306368,finish_reserve_bytes=67108864)
    rows=[dict(i=i,at_ms=(i-1)*125,max_tokens=512,stream=True,expected_answer_id="",
               warmup=i<=8,kind="novel" if i%2==0 else "semantic_rewrite") for i in range(1,33)]
    return plan,rows


class CalibrationGuards(unittest.TestCase):
    def test_frozen32_direct_scope(self):
        self.assertEqual(validate_calibration(*fixture())["business_chat_cap"],32)
        self.assertFalse(failed_terminal(dict(terminal_class="success",response_status=200,response_complete=True,output_units_valid=True)))
        self.assertFalse(failed_terminal(dict(terminal_class="not_dispatched")))
        for row in [dict(terminal_class="http_error",response_status=503),
                    dict(terminal_class="http_200_incomplete",response_status=200),
                    dict(terminal_class="success",response_status=200,response_complete=True,output_units_valid=False)]:
            self.assertTrue(failed_terminal(row))

    def test_no_proxy_or_added_inference(self):
        for change in (dict(targets=["http://127.0.0.1:49915"]),dict(business_chat_cap=33),
                       dict(max_tokens=64),dict(native_fixture_cap=1)):
            plan,rows=fixture();plan.update(change)
            with self.subTest(change=change),self.assertRaises(ValueError):validate_calibration(plan,rows)

    def test_labels_counts_and_length_not_silently_changed(self):
        for field,value in (("warmup",False),("max_tokens",64),("expected_answer_id","ans-S1")):
            plan,rows=fixture();rows[0][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):validate_calibration(plan,rows)

    def test_request512_not_claimed_output512(self):
        plan,rows=fixture();plan["mock_output_work_unit_range"]=[512,512]
        with self.assertRaises(ValueError):validate_calibration(plan,rows)

    def test_pre_registered_sensitivity_caps(self):
        for rate in (16,24):
            plan,_=fixture();plan.update(mode='direct_sensitivity',business_chat_cap=64+rate*60,
                warmup_count=64,formal_count=rate*60,formal_seconds=60,rps=rate,concurrency=128,
                drain_seconds=30,wall_limit_seconds=160,rng_seed=2026103103)
            rows=[dict(i=i,at_ms=int((i-1)*1000/rate),max_tokens=512,stream=True,expected_answer_id='',
                       warmup=i<=64,kind='novel' if i%2==0 else 'semantic_rewrite')
                  for i in range(1,plan['business_chat_cap']+1)]
            self.assertEqual(validate_calibration(plan,rows)['formal_count'],rate*60)
            plan['rps']=32
            with self.assertRaises(ValueError):validate_calibration(plan,rows)


def formal_fixture():
    phase_rows={};start=1
    for name,count in (("source",4),("warmup",64),("formal",240)):
        phase_rows[name]=[dict(i=i,at_ms=(i-start)*1000 if name=="source" else int((i-start)*1000/24),
             prompt="a valid question "+str(i),max_tokens=512,stream=True,expected_answer_id="",
             warmup=name!="formal",kind="novel" if i%2 else "semantic_rewrite")
             for i in range(start,start+count)]
        start+=count
    raw=lambda v:json.dumps(v,separators=(',',':')).encode()
    files={name.encode():b''.join(raw(row)+b'\n' for row in rows) for name,rows in phase_rows.items()}
    digest=lambda b:hashlib.sha256(b).hexdigest()
    manifest=raw(dict(schema="performance_day_formal_data_v2",files={
        name+'-trace.jsonl':dict(path=name,sha256=digest(files[name.encode()])) for name in phase_rows}))
    protocol=raw(dict(data_manifest_sha256=digest(manifest)))
    files.update({b'manifest':manifest,b'protocol':protocol})
    plan=dict(mode='direct_screen',arm='D',rps=24,concurrency=128,max_tokens=512,
        request_timeout_seconds=30,drain_seconds=30,native_fixture_cap=0,source_count=4,
        warmup_count=64,formal_count=240,business_chat_cap=308,raw_SSE_capture=True,
        sample_interval_seconds=1,wall_limit_seconds=420,cleanup_reserve_seconds=180,
        audit_timeout_seconds=120,evidence_reserve_seconds=30,rng_seed=2026103103,
        targets=['http://127.0.0.1:49930'],mock_port=49930,hard_limit_bytes=1073741824,
        early_stop_bytes=805306368,finish_reserve_bytes=67108864,formal_protocol_path='protocol',
        data_manifest_path='manifest',formal_protocol_sha256=digest(protocol),data_manifest_sha256=digest(manifest),
        phases=[dict(name=name,trace_path=name,trace_sha256=digest(files[name.encode()]),count=len(rows),concurrency=1 if name=='source' else 128) for name,rows in phase_rows.items()])
    return plan,files


class FormalGuards(unittest.TestCase):
    def test_frozen_prefix_source_warm_formal(self):
        plan,files=formal_fixture()
        with patch('pathlib.Path.read_bytes',lambda p:files[str(p).encode()]):
            phases=load_frozen_direct(plan)
        self.assertEqual([len(rows) for _,_,rows,_ in phases],[4,64,240])
        self.assertEqual([p[0] for p in phases],['source','warmup','formal'])

    def test_no_changed_baseline_or_counts(self):
        for key,value in [('rps',16),('max_tokens',64),('business_chat_cap',309),('rng_seed',1),
                          ('sample_interval_seconds',.25),('cleanup_reserve_seconds',0)]:
            plan,files=formal_fixture();plan[key]=value
            with self.subTest(key=key),patch('pathlib.Path.read_bytes',lambda p:files[str(p).encode()]),self.assertRaises(ValueError):
                load_frozen_direct(plan)

    def test_no_source_concurrency_or_phase_order_drift(self):
        for change in ('concurrency','order'):
            plan,files=formal_fixture()
            if change=='concurrency':plan['phases'][0]['concurrency']=128
            else:plan['phases'].reverse()
            with self.subTest(change=change),patch('pathlib.Path.read_bytes',lambda p:files[str(p).encode()]),self.assertRaises(ValueError):
                load_frozen_direct(plan)

    def test_question_only_encoding_never_executable(self):
        plan,files=formal_fixture()
        rows=[json.loads(line) for line in files[b'source'].splitlines()]
        for row in rows:row['question']=row.pop('prompt')
        body=b''.join(json.dumps(row,separators=(',',':')).encode()+b'\n' for row in rows)
        files[b'source']=body
        sha=hashlib.sha256(body).hexdigest();plan['phases'][0]['trace_sha256']=sha
        manifest=json.loads(files[b'manifest']);manifest['files']['source-trace.jsonl']['sha256']=sha
        files[b'manifest']=json.dumps(manifest,separators=(',',':')).encode()
        plan['data_manifest_sha256']=hashlib.sha256(files[b'manifest']).hexdigest()
        files[b'protocol']=json.dumps(dict(data_manifest_sha256=plan['data_manifest_sha256']),separators=(',',':')).encode()
        plan['formal_protocol_sha256']=hashlib.sha256(files[b'protocol']).hexdigest()
        with patch('pathlib.Path.read_bytes',lambda p:files[str(p).encode()]),self.assertRaises(ValueError):
            load_frozen_direct(plan)


if __name__=="__main__":unittest.main()
