"""Synthetic protocol/accounting only: real Popen and connect are forbidden."""
import contextlib, copy, io, json, tempfile, types, unittest
from pathlib import Path
from unittest.mock import patch
import probe as p

PLAN=p.read(p.PLAN)

class Bank:
    def __init__(self):self.total=62862;self.events=[]
    def charged(self):return self.total
    def event(self,**event):
        self.events.append(event)
        if event['event']=='LOAD_CHARGED_BEFORE_ACTIVATION':self.total+=event['charged_seconds']
    @contextlib.contextmanager
    def dispatch_guard(self,scope):yield

class FakeRuntime:
    fail_create=False;lose_on_restart=False;bank=None
    def __init__(self,plan,deadline):
        self.plan=plan;self.deadline=deadline;self.calls=[];self.records=[];self.capture=types.SimpleNamespace(count=0,nonhealth=0,total=0);self.storage_peak=123;self.owner=Path('synthetic-owner');self.active=False;self.saved=False;self.stops=[]
    def start(self,index):
        if self.bank:p.require(self.bank.total==63112,'Fake activation happened before charge')
        p.require(index==len(self.records) and index<2,'Extra start')
        self.active=True;self.records.append({'index':index,'pid':100+index,'create_time':123,'stopped':False})
        if index==1 and self.lose_on_restart:self.saved=False
    def stop(self,reason):
        if self.active:self.stops.append(reason);self.records[-1]['stopped']=True;self.active=False
    def close(self):self.stop('outer_finally')
    def note(self,*args,**kwargs):pass
    def monitor(self,*args):pass
    def data_manifest(self,phase):p.require(not self.active,'Manifest before close')
    def rpc(self,method,path,body=None):
        self.calls.append((method,path,copy.deepcopy(body)));self.capture.count+=1;self.capture.nonhealth+=1
        if path=='/':return 200,{'version':'1.15.1'}
        base='/collections/'+self.plan['collection_name']
        if method=='PUT' and path==base:
            if self.fail_create:return 500,{'status':{'error':'synthetic failure'}}
            result=True
        elif method=='PUT' and path.endswith('/index?wait=true'):result={'status':'completed'}
        elif method=='PUT' and path.endswith('/points?wait=true'):self.saved=True;result={'status':'completed'}
        elif method=='GET' and path==base:
            result={'points_count':8 if self.saved else 0,'config':{'params':{'vectors':self.plan['collection_body']['vectors']},'optimizer_config':{'default_segment_number':1},'wal_config':{'wal_capacity_mb':1}},'payload_schema':{k:{'data_type':'keyword'} for k in self.plan['required_keyword_indexes']}}
        elif path.endswith('/points/scroll'):result={'points':p.points()[:4],'next_page_offset':None}
        elif path.endswith('/points/search'):result=[{'id':1,'score':1.0}]
        elif path.endswith('/points'):result=p.points()
        else:raise AssertionError((method,path))
        return 200,{'status':'ok','result':result}

class Tests(unittest.TestCase):
    def setUp(self):
        self.guards=[patch.object(p.subprocess,'Popen',side_effect=AssertionError('Real Popen forbidden')),patch.object(p.socket.socket,'connect',side_effect=AssertionError('Real RPC forbidden'))]
        for guard in self.guards:guard.start();self.addCleanup(guard.stop)
    def test_fixed_protocol_20calls_persist_and_restart_exactly_once(self):
        rt=FakeRuntime(PLAN,p.Deadline());p.fixed_procedure(rt,PLAN)
        self.assertEqual(len(rt.calls),20);self.assertEqual(len(rt.records),2);self.assertEqual(rt.stops,['fixed_restart','terminal_cleanup'])
        self.assertEqual(sum('/index?' in x[1] for x in rt.calls),8)
        self.assertEqual(rt.calls[1][2],PLAN['collection_body'])
        self.assertEqual(p.sha(p.PLAN), '8697549228a32816eb2135045bc7e896db29ace7e4d4d7d142518f097bf878c2')
        self.assertEqual(len(p.rawjson(PLAN['collection_body'])),138)
        self.assertEqual(p.hashlib.sha256(p.rawjson(PLAN['collection_body'])).hexdigest(),PLAN['collection_request_sha256'])
        self.assertEqual(p.hashlib.sha256(p.rawjson({'points':p.points()})).hexdigest(),PLAN['upsert_request_sha256'])
    def test_create_failure_stops_without_retry_or_restart(self):
        rt=FakeRuntime(PLAN,p.Deadline());rt.fail_create=True
        with self.assertRaisesRegex(RuntimeError,'HTTP failure'):p.fixed_procedure(rt,PLAN)
        self.assertEqual(len(rt.calls),2);self.assertEqual(len(rt.records),1);self.assertFalse(rt.active)
    def test_restart_lost_points_fails_and_stops(self):
        rt=FakeRuntime(PLAN,p.Deadline());rt.lose_on_restart=True
        with self.assertRaisesRegex(RuntimeError,'Point count mismatch'):p.fixed_procedure(rt,PLAN)
        self.assertEqual(len(rt.records),2);self.assertFalse(rt.active)
    def test_shared_clock_work_and_cleanup_boundaries(self):
        now=[10];d=p.Deadline(lambda:now[0]);now[0]=210
        with self.assertRaises(TimeoutError):d.remaining()
        self.assertEqual(d.remaining(cleanup=True),40);now[0]=250
        with self.assertRaises(TimeoutError):d.remaining(cleanup=True)
    def test_eight_points_vectors_scope(self):
        self.assertEqual(len(p.points()),8)
        for point in p.points():self.assertEqual(len(point['vector']),512);self.assertEqual(sum(point['vector']),1)
        self.assertEqual([x['payload']['tenant_scope'] for x in p.points()].count('diag-tenant-a'),4)
    def test_shared_factory_writes_actual_yaml_and_rejects_nonpath_drift(self):
        with tempfile.TemporaryDirectory(prefix='synthetic-',dir=p.HERE) as temp:
            owner=Path(temp)/'d01';target=p.paths.stack_base(owner)/'dependencies/qdrant.yaml';target.parent.mkdir(parents=True)
            yaml=p.YAML(typ='safe');value=p.paths.write_qdrant_config(yaml,target,owner,12345,12346)
            self.assertEqual(yaml.load(target.read_text(encoding='utf-8')),value)
            value['storage']['performance']['max_search_threads']=9
            with self.assertRaisesRegex(RuntimeError,'differs'):p.paths.verify_qdrant_config(value,owner,12345,12346)
    def test_capture_no_overwrite_and_bounded_group(self):
        with tempfile.TemporaryDirectory(prefix='synthetic-',dir=p.HERE) as temp:
            root=Path(temp)/'http';cap=p.Capture(root);cap.record('PUT','owned',b'body',200,{},b'ok',True)
            self.assertEqual((root/'000001.request').read_bytes(),b'body')
            cap.count=0
            with self.assertRaises(FileExistsError):cap.record('PUT','owned',b'new',200,{},b'ok',True)
            self.assertEqual((root/'000001.request').read_bytes(),b'body')
            cap.total=4194304
            with self.assertRaisesRegex(RuntimeError,'cap exceeded'):cap.record('GET','owned',b'',200,{},b'x',True)
    def test_charge_before_first_start_once_for_two_starts(self):
        bank=Bank();state={};p.charge_once(bank,62862,state)
        rt=FakeRuntime(PLAN,p.Deadline());rt.bank=bank;p.fixed_procedure(rt,PLAN)
        self.assertEqual(bank.total,63112);self.assertEqual([e['event'] for e in bank.events],['GROUP_RESERVED','LOAD_CHARGED_BEFORE_ACTIVATION'])
        self.assertTrue(state['reservation_id']);self.assertEqual(len(rt.records),2)
    def execute_fake(self,fsync_fail_call=None,precharge_fail=False):
        bank=Bank();written={};sync_calls=[0]
        def fsync(fd):
            sync_calls[0]+=1
            if fsync_fail_call==sync_calls[0]:raise OSError('synthetic fsync failure')
        def factory(plan,deadline):
            rt=FakeRuntime(plan,deadline);rt.bank=bank;return rt
        admission={'charged_before':62862}
        with tempfile.TemporaryDirectory(prefix='synthetic-',dir=p.HERE) as temp:
            root=Path(temp);(root/'load-ledger.jsonl').touch()
            with patch.dict(p.sys.modules,{'bench':bank}),patch.object(p,'validate_ready',return_value=(PLAN,admission)),patch.object(p,'Runtime',side_effect=factory),patch.object(p,'ROOT',root),patch.object(p,'write_new',side_effect=lambda name,value:written.update({Path(name).name:copy.deepcopy(value)})),patch.object(p,'sha',return_value='synthetic'),patch.object(p.psutil,'virtual_memory',return_value=types.SimpleNamespace(available=0 if precharge_fail else 100*p.GIB)),patch.object(p.psutil,'disk_usage',return_value=types.SimpleNamespace(free=100*p.GIB)),patch.object(p.os,'fsync',side_effect=fsync):
                result=p.execute('synthetic')
        return bank,result,written
    def test_execute_fake_all_close_and_fixed_charge(self):
        bank,result,written=self.execute_fake();self.assertTrue(result['passed']);self.assertEqual(result['new_charge_seconds'],250)
        self.assertEqual(result['HTTP_calls'],20);self.assertTrue(all(x['stopped'] for x in result['processes']))
        self.assertEqual(bank.events[-1]['released_reserved_seconds'],0);self.assertIn('result.json',written)
    def test_execute_reconciles_charge_appended_then_fsync_failure(self):
        bank,result,written=self.execute_fake(fsync_fail_call=2)
        self.assertFalse(result['passed']);self.assertEqual(result['new_charge_seconds'],250);self.assertEqual(bank.total,63112)
        self.assertEqual(result['HTTP_calls'],0);self.assertEqual(bank.events[-1]['released_reserved_seconds'],0)
    def test_execute_reserved_only_failure_closes_unspent(self):
        bank,result,written=self.execute_fake(fsync_fail_call=1)
        self.assertFalse(result['passed']);self.assertEqual(result['new_charge_seconds'],0)
        self.assertEqual(bank.events[-1]['released_reserved_seconds'],250)
    def test_precharge_gate_failure_has_no_reservation_or_charge(self):
        bank,result,written=self.execute_fake(precharge_fail=True)
        self.assertFalse(result['passed']);self.assertEqual(bank.total,62862);self.assertEqual(bank.events,[])
    def test_actual_owners_not_created_by_synthetics(self):
        self.assertFalse(p.paths.diagnostic_case().exists())
    def test_rpc_refuses_foreign_listener_without_network(self):
        rt=object.__new__(p.Runtime);rt.http=12345;rt.deadline=p.Deadline();rt.monitor=lambda:None;rt.owned_listeners=lambda:set()
        with self.assertRaisesRegex(RuntimeError,'not owned'):rt.rpc('GET','/')

if __name__=='__main__':unittest.main(verbosity=2)
