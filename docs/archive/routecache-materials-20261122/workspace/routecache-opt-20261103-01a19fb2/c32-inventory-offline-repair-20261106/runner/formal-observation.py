"""Future en32 namespace binding. Import never creates a group or service."""
from pathlib import Path
import hashlib,importlib.util,json,sys,types

HERE=Path(__file__).resolve().parent;SUITE=HERE.parent;BASE=SUITE.parent
BINDING=SUITE/'inventory-binding.json'
CONTRACT_SHA='9410d8b8e81fc10e1d2faee9521d7516654fd16fa306056b3ecef03c0070e6aa'
_LOG_GATES={}

def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def identity(path):
    path=Path(path)
    with path.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
    return dict(path=str(path),bytes=path.stat().st_size,sha256=digest)
def binding():
    path=BASE/'inventory_binding_v5.py'
    spec=importlib.util.spec_from_file_location('_contract2_formal_inventory_binding',path)
    module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
    digest=identity(BINDING)['sha256'];module.verify_binding(BINDING,digest)
    return module,digest
def require_chain(initial):
    gate=read(SUITE/'formal-chain-readiness.json')
    if (gate.get('passed') is not True or gate.get('stage')!='SINGLE_QDRANT_PASSED'
            or gate.get('contract_freeze_sha256')!=CONTRACT_SHA
            or gate.get('charged_before_formal_seconds')!=initial
            or initial!=64912 or gate.get('archived_file_count')!=6
            or gate.get('same_observation_version_parameters_frequency') is not True):
        raise RuntimeError('Offline, exact6 archival and the single Qdrant acceptance must pass before creating en32')
    paths={'offline_unit':SUITE/'unit-result.json','offline_fullscope':SUITE/'fullscope/result.json',
           'archive6':SUITE/'archive6/completion.json','qdrant':SUITE/'qdrant-check/result.json'}
    for key in ('offline_unit','offline_fullscope','archive6','qdrant'):
        row=gate[key]
        if Path(row['path']).resolve()!=paths[key].resolve() or identity(row['path'])!=row or read(row['path']).get('passed') is not True:
            raise RuntimeError('Missing or changed successful chain receipt: '+key)
    archive=read(gate['archive6']['path'])
    if archive.get('exact_file_count')!=6 or archive.get('prior17_and_hash_manifests_unchanged') is not True:
        raise RuntimeError('Actual exact-six completion and preserved prior evidence are required')
    qdrant=read(gate['qdrant']['path'])
    if qdrant.get('new_charge_seconds')!=250 or qdrant.get('charged_total_seconds')!=64912:
        raise RuntimeError('Single accepted diagnostic charge differs from the frozen formal initial budget')
    if qdrant.get('background_log_errors')!=[]:
        raise RuntimeError('Actual diagnostic background storage logs must have no error')
    records=qdrant.get('processes')
    if not isinstance(records,list) or len(records)!=1 or records[0].get('stopped') is not True or records[0].get('forced') is not False:
        raise RuntimeError('One exact diagnostic Qdrant instance must be closed without forced cleanup')
    module,digest=binding()
    if gate.get('observation_binding_sha256')!=digest:raise RuntimeError('Accepted observation binding differs')
    return gate
def bind_static(parent):
    module,digest=binding()
    original=parent.run
    clone=types.ModuleType('_contract2_formal_static_inventory')
    clone.__dict__.update(original.__dict__);clone.__name__='_contract2_formal_static_inventory'
    receipt=module.bind_static_namespace(clone,binding_path=BINDING,binding_sha256=digest)
    parent.run=clone
    return receipt
def active_scope(root,stack):
    expected=Path(root)/'c032/nt'
    if Path(stack.base).resolve()!=expected.resolve():raise RuntimeError('Actual owned stack physical path differs')
    arm=getattr(stack,'_arm',None)
    if not isinstance(arm,dict) or arm.get('arm')!='l3' or arm.get('primed') is not True:
        raise RuntimeError('Four original initialization requests must complete before scope binding')
    prime=read(Path(arm['directory'])/'prime/result.json')
    if prime.get('arm')!='l3' or prime.get('success') is not True or prime.get('source_requests')!=4:
        raise RuntimeError('Actual four-source prime success receipt is required; the primed flag alone is not completion proof')
    if (Path(arm['directory'])/'prime/failure.json').exists():
        raise RuntimeError('Failed prime evidence prevents observation scope activation')
    collection=arm.get('collection')
    if not isinstance(collection,str) or not collection:raise RuntimeError('Actual stack collection identity missing')
    config=stack.yaml.load((Path(arm['directory'])/'private/gateway.yaml').read_text(encoding='utf8'))
    vector=config['cache']['l3']['vector_store']
    if vector['collection']!=collection or vector['address']!=f"http://127.0.0.1:{stack._ports['qdrant_http']}":
        raise RuntimeError('Actual gateway collection/owned Qdrant endpoint differs')
    storage=(expected/'dependencies/qdrant-storage').resolve(strict=True)
    scope=dict(storage_root=str(storage),collection=collection,shard='0')
    scope['temp_segments']=True  # Exact documented namespace; v5 handles absent->first birth->fixed identity.
    return scope
def bind_local_runner(original):
    from formal_logs import Gate
    def factory(parent,root,stack,kind):
        if kind!='G':raise RuntimeError('Only the frozen complete gateway arms are allowed')
        runner=original(parent,root,stack,kind)
        original_collectors=runner.live_collectors
        bound=[]
        def collectors(action_root,out,actual_stack):
            if actual_stack is not stack or Path(action_root)!=Path(root) or bound:
                raise RuntimeError('Explicit initialized stack collector may be bound once')
            scope=active_scope(root,stack);module,digest=binding()
            receipt=module.bind_runner(runner,binding_path=BINDING,binding_sha256=digest,active_scope=scope)
            bound.append(True)
            own,aggregate=original_collectors(action_root,out,actual_stack)
            gate=Gate(stack,out);stack._formal_log_gate=gate
            _LOG_GATES[str(Path(root).resolve())]=gate
            original_resources=runner.collect_live_resources
            def resources(own_collector,aggregate_collector):
                gate.poll()
                try:values=original_resources(own_collector,aggregate_collector)
                except BaseException as original_error:
                    try:gate.poll()
                    except BaseException as log_error:original_error.add_note('Additional required-log failure: '+repr(log_error))
                    raise
                gate.poll();return values
            runner.collect_live_resources=resources
            # This file is created before the first collect, never during a scan.
            runner.save(Path(out)/'observation-v5-binding.json',dict(passed=True,receipt=receipt,
                scope=scope,parameters=dict(max_attempts=3,max_elapsed_seconds=45,max_history_bytes=8388608),
                frequency='Retained native supervisor cadence unchanged for A and B',
                observation_cost_subtracted=False,log_gate_live_observation_complete=False,
                timely_live_detection_guaranteed=False,terminal_log_gate_required=True))
            return own,aggregate
        runner.live_collectors=collectors
        return runner
    return factory

def bind_close_stack(original):
    def close(parent,stack,kind):
        try:value=original(parent,stack,kind)
        except BaseException as original_error:
            gate=getattr(stack,'_formal_log_gate',None)
            if gate is not None:
                try:gate.finish()
                except BaseException as log_error:original_error.add_note('Additional terminal log failure: '+repr(log_error))
            raise
        gate=getattr(stack,'_formal_log_gate',None)
        if gate is not None:gate.finish()
        return value
    return close

def bind_primary_quality(original):
    def quality(root,kind):
        gate=_LOG_GATES.get(str(Path(root).resolve()))
        if gate is None:raise RuntimeError('No exact owned terminal log gate for this arm')
        gate.finish()
        path=Path(root)/'batches/c032-gateway/observation-log-gate.json'
        receipt=read(path)
        if receipt.get('passed') is not True or receipt.get('live_observation_complete') is not True:
            raise RuntimeError('Strict terminal gzip/error/capture gate must pass before arm acceptance')
        return original(root,kind)
    return quality
