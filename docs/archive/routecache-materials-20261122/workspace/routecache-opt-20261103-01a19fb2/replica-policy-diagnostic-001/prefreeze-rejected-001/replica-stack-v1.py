"""Owned three-Mock namespace over pinned native lifecycle; importing starts nothing."""
import ast,copy,hashlib,json,sys,types
from pathlib import Path
BASE=Path(__file__).resolve().parents[1];sys.path.insert(0,str(BASE))
import matrix_timed_controller_v4 as parent
from helpers import sha
PINS={'native_stack.py':'0b0ef5677ec2e399f1fefcf495834f58733dc1ed215d1bdd8929f0298842d807','connection_diagnostic.py':'c23fb5539edbd34f60add57c2ef08931ded43bc4288a189c9174e1a95102eed3','acquire_timeout_diagnostic_v4.py':'2799468f6ed9b535651906f767298ae70ca683f05fba3f0c940d54813bde11ee','matrix_timed_controller_v4.py':'3838da6211b315ea3bd78ff17404d02d4ee0e3d14be16a1187e2453e43bcf845'}
POLICIES=('weighted_cost','first_token');NODES=(('mock','mock-a'),('mock-2','mock-b'),('mock-3','mock-c'))

def ownership(stack,native_pid,native_created,native_children,pid,created,controller_pid,controller_created):
    choices=[]
    if (pid,created)==(controller_pid,controller_created):choices.append(('controller_capture',controller_pid,controller_created,'controller'))
    if (pid,created)==(native_pid,native_created):choices.append(('native_root',native_pid,native_created,'native_Popen_PID_ctime'))
    elif native_children.get(pid)==created:choices.append(('native_descendant',native_pid,native_created,'sampled_psutil_recursive_native_child_PID_ctime'))
    for record in stack.processes:
        if (pid,created)==(record['pid'],record['create_time']):choices.append(('backend_root',record['pid'],record['create_time'],record['name']))
        elif any((x.get('pid'),x.get('create_time'))==(pid,created) for x in record.get('children',[])):choices.append(('backend_descendant',record['pid'],record['create_time'],'sampled_psutil_recursive_'+record['name']+'_child_PID_ctime'))
    if len(choices)!=1:return {'kind':None,'root_pid':None,'root_create_time':None,'witness':None,'reason':'Missing or ambiguous actual PID/creation/ancestry witness'}
    kind,root,ctime,witness=choices[0];return {'kind':kind,'root_pid':root,'root_create_time':ctime,'witness':witness,'reason':None}

def endpoints(config,ports):
    for model in config['models']:
        if len(model['endpoints'])!=1:raise RuntimeError('Frozen one-endpoint prototype changed')
        original=model['endpoints'][0];prefix=original['id'].removesuffix('mock-a')
        if prefix+ 'mock-a'!=original['id']:raise RuntimeError('Endpoint prototype id changed')
        model['endpoints']=[{**copy.deepcopy(original),'id':prefix+identity,'url':f'http://127.0.0.1:{ports[key]}'} for key,identity in NODES]
    return config

def extra_mocks(stack,directory,original):
    for key,identity in NODES[1:]:
        stack._reserve(key);argv=list(original);argv[argv.index('-addr')+1]=f'127.0.0.1:{stack._ports[key]}';argv[argv.index('-node-id')+1]=identity
        proc=stack._spawn(key,argv,directory,(key,),'arm');stack._wait(proc,f'http://127.0.0.1:{stack._ports[key]}/health')

def native_source():
    for name,digest in PINS.items():
        if sha(BASE/name)!=digest:raise RuntimeError('Pinned source changed: '+name)
    source=(BASE/'native_stack.py').read_text('utf-8')
    source=parent.once(source,'"mock": "mock", "gateway": "gateway"','"mock": "mock", "mock-2": "mock", "mock-3": "mock", "gateway": "gateway"')
    anchor='            self._wait(proc, f"http://127.0.0.1:{self._ports[\'mock\']}/health")'
    source=parent.once(source,anchor,anchor+'\n            _EXTRA_MOCKS(self,directory,argv)')
    original='''                for model in config["models"]:
                    for endpoint_config in model["endpoints"]:
                        endpoint_config["url"] = f"http://127.0.0.1:{self._ports['mock']}"'''
    source=parent.once(source,original,'                _THREE_ENDPOINTS(config,self._ports)\n                config["routing"]["strategy"]=self.policy')
    source=parent.once(source,'                             "response_sha256": hashlib.sha256(raw).hexdigest(), "sse_done": complete})','                             "response_sha256": hashlib.sha256(raw).hexdigest(), "sse_done": complete,\n                             "response_request_id": next((str(v) for k,v in headers.items() if str(k).lower()=="x-request-id"),None)})')
    return source

def graph(binary):
    native=types.ModuleType('_replica_native_owned');native.__file__=str(BASE/'native_stack.py');native.__dict__.update(_EXTRA_MOCKS=extra_mocks,_THREE_ENDPOINTS=endpoints)
    exec(compile(native_source(),native.__file__+'::three-owned-Mocks','exec'),native.__dict__)
    path=Path(binary['path']).resolve(strict=True)
    if sha(path)!=binary['sha256'] or path.stat().st_size!=binary['bytes']:raise RuntimeError('Candidate runtime binary changed')
    native.ASSETS['gateway']=(path,binary['sha256'])
    bench=parent.clone('_replica_bench','bench.py',{'native_stack':native},('import native_stack\n',))
    connection=parent.clone('_replica_connection','connection_diagnostic.py',{'native_stack':native,'bench':bench},('import native_stack\n','import bench\n'))
    acquire=parent.clone('_replica_acquire','acquire_timeout_diagnostic_v4.py',{'native_stack':native,'bench':bench,'connection':connection},('import native_stack\n','import bench\n','import connection_diagnostic as connection\n'))
    code=(BASE/'acquire_timeout_diagnostic_v4.py').read_text('utf-8')
    normalized=ast.get_source_segment(code,next(n for n in ast.parse(code).body if isinstance(n,ast.FunctionDef) and n.name=='normalized_config'))
    normalized=parent.once(normalized,"        for endpoint in model['endpoints']:","        for index,endpoint in enumerate(model['endpoints']):")
    normalized=parent.once(normalized,"normalized_authority(endpoint['url'], ports['mock'], 'mock')","normalized_authority(endpoint['url'], ports[('mock','mock-2','mock-3')[index]], ('mock','mock-2','mock-3')[index])")
    namespace=dict(vars(acquire));exec(compile(normalized,__file__+'::three-URL-normalization','exec'),namespace)
    def normalize(config,ports):
        result=namespace['normalized_config'](config,ports);result['routing']['strategy']='<declared-policy>';return result
    acquire.normalized_config=normalize
    class Stack(acquire.AcquireStack):
        def __init__(self,state_root,*,base_name,owner_root):
            owner=Path(owner_root).resolve(strict=True);state=Path(state_root).resolve(strict=True)
            if state!=owner/'s' or owner!=Path(__file__).resolve().parent or base_name not in ('nc','nt'):raise ValueError('Exact short owned replica state required')
            super().__init__(state,capacity=1024,base_name=base_name);self.root=owner
        def set_role(self,policy):
            if policy not in POLICIES:raise ValueError('Only two declared policies')
            self.policy=policy;super().set_role('control-2ms')
        def start_arm(self,arm,outdir,case_id):
            if arm!='l3' or self.policy not in POLICIES:raise ValueError('Both arms are Gateway L3 with same three replicas')
            result=connection.DiagnosticStack.start_arm(self,arm,outdir,case_id)
            actual=actual_config(Path(outdir),self.policy,acquire)
            if self.expected_config_identity is not None and actual['normalized_config_sha256']!=self.expected_config_identity:raise RuntimeError('Configuration changed beyond declared policy/fresh identities')
            return result
        def stop_arm(self):
            try:return super().stop_arm()
            finally:
                self._release(('mock-2','mock-3'))
                for key,_ in NODES[1:]:self._ports.pop(key,None)
    return types.SimpleNamespace(native=native,bench=bench,acquire=acquire,Stack=Stack)

def actual_config(batch,policy,acquire):
    result=acquire.verify_actual_config(batch,'control-2ms');config=acquire.YAML(typ='safe').load((Path(batch)/'native/private/gateway.yaml').read_text('utf-8'));ports=acquire.read(Path(batch)/'native/ready.json')['ports']
    if config['routing'].get('strategy')!=policy:raise RuntimeError('Actual routing policy mismatch')
    for model in config['models']:
        if len(model['endpoints'])!=3:raise RuntimeError('Actual endpoint count differs from three')
        if [x['url'] for x in model['endpoints']]!=[f'http://127.0.0.1:{ports[key]}' for key,_ in NODES]:raise RuntimeError('Actual replica authority mismatch')
        if len({x['id'] for x in model['endpoints']})!=3:raise RuntimeError('Duplicate actual endpoint id')
    result.update(policy=policy,replicas=3,scope='Same resources/endpoints; normalized policy and fresh identities only');return result
