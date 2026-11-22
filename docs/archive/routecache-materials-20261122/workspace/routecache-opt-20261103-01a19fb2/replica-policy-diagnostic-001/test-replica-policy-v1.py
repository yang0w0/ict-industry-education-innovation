"""Narrow offline native CLI/owned graph/config/lifecycle tests; no HTTP, services or deletion."""
import ast,copy,gzip,json,shutil,tempfile,types,unittest
from pathlib import Path
from unittest.mock import patch
import controller as c
import replica_stack_v1 as s
import verify_replica_v1 as v
class ReplicaPolicy(unittest.TestCase):
    def setUp(self):self.identity=c.candidate_identity();self.g=s.graph(self.identity['binary'])
    def test_real_native_count_only_cli_and_reject_drift(self):
        argv=c.command({'endpoint':'http://127.0.0.1:1/v1/chat/completions','api_key':'offline'},c.ROOT/'preview',c.BASE/'matrix-001/data/c064/requests.jsonl')
        self.assertTrue(c.validate_cli(argv)['passed']);self.assertNotIn('--benchmark-duration',argv);self.assertNotIn('--benchmark-grace-period',argv)
        for kwargs in ({'count':512.0},{'concurrency':32},{'workers':16}):
            with self.assertRaises(ValueError):c.command({},Path('.'),Path('.'),**kwargs)
        wrong=argv.copy();wrong[wrong.index('--request-count')+1]='511'
        with self.assertRaises(RuntimeError):c.validate_cli(wrong)
    def test_returned_graph_is_one_owned_namespace_original_assets_unchanged(self):
        import native_stack
        self.assertIs(self.g.acquire.native_stack,self.g.native);self.assertIs(self.g.bench.native_stack,self.g.native);self.assertIs(self.g.acquire.connection.native_stack,self.g.native)
        self.assertIsNot(native_stack,self.g.native);self.assertNotEqual(native_stack.ASSETS['gateway'][0],self.g.native.ASSETS['gateway'][0]);self.assertEqual(self.g.native.ASSETS['gateway'][1],self.identity['binary']['sha256'])
        tree=ast.parse(s.native_source());self.assertTrue(any(isinstance(n,ast.ClassDef) and n.name=='NativeStack' for n in tree.body));ast.parse(c.runner_source())
    def test_three_model_endpoints_and_only_policy_normalized_difference(self):
        config=self.g.acquire.YAML(typ='safe').load(self.g.native.ASSETS['business_template'][0].read_text('utf-8'));ports={'mock':10001,'mock-2':10002,'mock-3':10003,'gateway':10004,'embedding':10005,'reranker':10006,'qdrant_http':10007}
        s.endpoints(config,ports);config['server']['listen']='127.0.0.1:10004';l3=config['cache']['l3'];l3['embedding']['endpoint']='http://127.0.0.1:10005/v1/embeddings';l3['reranker']['endpoint']='http://127.0.0.1:10006/rerank';l3['vector_store']['address']='http://127.0.0.1:10007'
        for m in config['models']:self.assertEqual(len(m['endpoints']),3);self.assertEqual(len({e['id'] for e in m['endpoints']}),3)
        a=copy.deepcopy(config);b=copy.deepcopy(config);a['routing']['strategy']='weighted_cost';b['routing']['strategy']='first_token'
        self.assertEqual(self.g.acquire.normalized_config(a,ports),self.g.acquire.normalized_config(b,ports))
        b['routing']['weights']['gpu']+=.01;self.assertNotEqual(self.g.acquire.normalized_config(a,ports),self.g.acquire.normalized_config(b,ports))
        a['models'][0]['endpoints'][1]['url']='http://127.0.0.1:20002'
        with self.assertRaises(RuntimeError):self.g.acquire.normalized_config(a,ports)
    def test_extra_Mocks_keep_curve_only_addr_and_node_identity_change(self):
        argv=['mock.exe','-addr','127.0.0.1:10001','-node-id','mock-a','-rng-seed','2026110101','-max-inflight','1024','-tpot-ms','8'];calls=[]
        fake=types.SimpleNamespace(_ports={'mock':10001})
        def reserve(key):fake._ports[key]=10002+len(calls)
        def spawn(name,args,directory,ports,scope):calls.append((name,args,ports,scope));return name
        fake._reserve=reserve;fake._spawn=spawn;fake._wait=lambda p,url:None;s.extra_mocks(fake,Path('.'),argv)
        self.assertEqual([x[0] for x in calls],['mock-2','mock-3'])
        for name,args,ports,scope in calls:
            self.assertEqual(scope,'arm');self.assertEqual(ports,(name,));self.assertEqual(args[5:],argv[5:]);self.assertEqual(args[0],argv[0]);self.assertEqual(args[args.index('-rng-seed')+1],'2026110101')
    def test_native_cleanup_traverses_every_owned_arm_process(self):
        m=self.g.native;native=m.NativeStack.__new__(m.NativeStack);native._arm={'arm':'l3','case_id':'test','directory':Path('owned')};native._ports={'mock':1,'gateway':2};native.processes=[{'scope':'arm','stopped':False,'name':n} for n in ('mock','mock-2','mock-3','gateway')];stopped=[]
        def stop(row):row['stopped']=True;stopped.append(row['name']);return {'name':row['name'],'surviving_owned_pids':[],'unknown_owned_pids':[]}
        native._stop=stop;native._write=lambda p,v:None;native._release=lambda names:None;native.stop_arm()
        self.assertEqual(stopped,['gateway','mock-3','mock-2','mock']);self.assertIsNone(native._arm)
    def test_fixed512_source_population_is_unmodified_half_half(self):
        import itertools,matrix_workload_v1 as w
        pairs=list(itertools.islice(w.rows(),512));self.assertEqual(len(pairs),512);self.assertEqual(sum(x[1]['cohort']=='NEW' for x in pairs),256);self.assertEqual(len({x[0]['session_id'] for x in pairs}),512)
        for n,index in [('requests.jsonl',0),('labels.jsonl',1)]:
            with (c.BASE/'matrix-001/data/c064'/n).open('rb') as f:body=b''.join(f.readline() for _ in range(512))
            self.assertEqual(body,b''.join(w.line(x[index]) for x in pairs))
    def test_ownership_uses_actual_ancestry_PID_ctime_and_unknown_stays_null(self):
        stack=types.SimpleNamespace(processes=[{'pid':10,'create_time':1.0,'name':'mock-2','children':[{'pid':11,'create_time':2.0}]}]);args=(stack,20,3.0,{21:4.0})
        self.assertEqual(s.ownership(*args,11,2.0,99,9.0)['kind'],'backend_descendant')
        self.assertEqual(s.ownership(*args,21,4.0,99,9.0)['kind'],'native_descendant')
        self.assertIsNone(s.ownership(*args,11,6.0,99,9.0)['kind'])
        self.assertIsNone(s.ownership(*args,200,1.0,99,9.0)['kind'])
    def test_three_original_stage_logs_all_IDs_primes_and_negative_populations(self):
        parent=c.ROOT/'fixtures';parent.mkdir(exist_ok=True);base=Path(tempfile.mkdtemp(prefix='stage-',dir=parent)).resolve()
        def cleanup():
            if base==parent.resolve() or parent.resolve() not in base.parents:raise RuntimeError('Fixture cleanup escaped owned scope')
            for p in (base,*base.parents):
                if p.exists() and (p.is_symlink() or getattr(p.stat(),'st_file_attributes',0)&1024):raise RuntimeError('Fixture cleanup reparse')
            shutil.rmtree(base)
        self.addCleanup(cleanup);(base/'native/prime').mkdir(parents=True);stages={name:[] for name,_ in s.NODES};access=[];traces=[]
        for i in range(4):
            rid=f'prime-{i}';node=s.NODES[i%3][1];name=s.NODES[i%3][0]
            (base/f'native/prime/source-{i+1:02d}.json').write_text(json.dumps({'response_request_id':rid,'status':200,'sse_done':True}),'utf-8')
            access.append({'msg':'request','path':'/v1/chat/completions','request_id':rid,'cache_status':'MISS','backend_id':node});stages[name].append({'event':'mock_request_stages','request_id':rid,'backend_id':node,'status':'completed','output_work_units':20})
        for i,(name,node) in enumerate(s.NODES):
            rid=f'native-{i}';access.append({'msg':'request','path':'/v1/chat/completions','request_id':rid,'cache_status':'MISS','backend_id':node});stages[name].append({'event':'mock_request_stages','request_id':rid,'backend_id':node,'status':'completed','output_work_units':20});traces.append({'metadata':{'conversation_id':f'label-{i}'},'trace_data':{'response_headers':{'X-Request-Id':rid}},'metrics':{'usage_completion_tokens':{'value':20}}})
        (base/'native/gateway.stdout.log').write_text(''.join(json.dumps(x)+'\n' for x in access),'utf-8')
        def publish(values):
            for name,_ in s.NODES:
                with gzip.open(base/f'native/{name}.stderr.log.gz','wt',encoding='utf-8') as f:
                    f.write('listening\n');f.writelines('2026/11/04 00:00:00 '+json.dumps(x)+'\n' for x in values[name])
        full={'counts':{'backend_generation_diagnostic_requests':3}};publish(stages);r=v.stage_union(base,traces,full);self.assertEqual(r['selected_backend_generation_requests'],3);self.assertEqual(len(r['excluded_exact_prime_response_request_ids']),4);self.assertEqual(r['per_node_generation_counts'],{'mock-a':1,'mock-b':1,'mock-c':1})
        duplicate=copy.deepcopy(stages);duplicate['mock-3'].append({**stages['mock'][-1],'backend_id':'mock-c'});publish(duplicate)
        with self.assertRaises(ValueError):v.stage_union(base,traces,full)
        missing=copy.deepcopy(stages);missing['mock-2']=[x for x in missing['mock-2'] if x['request_id']!='native-1'];publish(missing)
        with self.assertRaises(ValueError):v.stage_union(base,traces,full)
        extra=copy.deepcopy(stages);extra['mock-3'].append({'event':'mock_request_stages','request_id':'unregistered-RPC','backend_id':'mock-c','status':'completed','output_work_units':20});publish(extra)
        with self.assertRaises(ValueError):v.stage_union(base,traces,full)
if __name__=='__main__':unittest.main()
