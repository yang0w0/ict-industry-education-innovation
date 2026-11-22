"""Shared physical paths, exact frozen Qdrant config and on-disk binding."""
from pathlib import Path

DELIVERY_ROOT=Path(__file__).resolve().parent
EXPERIMENT_ROOT=DELIVERY_ROOT.parent
FORMAL_ROOT=EXPERIMENT_ROOT/'en32'
DIAGNOSTIC_ROOT=EXPERIMENT_ROOT/'in32'

def formal_arm(index):
    if type(index) is not int or not 1<=index<=4:raise ValueError('arm index1..4 required')
    return FORMAL_ROOT/f'a{index:02d}'

def diagnostic_case():return DIAGNOSTIC_ROOT/'d01'

def stack_base(owner):
    owner=Path(owner)
    if not owner.is_absolute() or owner.name not in ('a01','a02','a03','a04','d01'):
        raise ValueError('absolute a01..a04 or d01 owner required')
    return owner/'c032/nt'

def qdrant_paths(owner):
    base=stack_base(owner)/'dependencies'
    return {key:str(base/name) for key,name in (
        ('storage_path','qdrant-storage'),('snapshots_path','qdrant-snapshots'),('temp_path','qdrant-temp'))}

def qdrant_config(owner,http_port,grpc_port):
    if any(type(p) is not int or not 0<p<65536 for p in (http_port,grpc_port)) or http_port==grpc_port:
        raise ValueError('distinct valid Qdrant ports required')
    return {'log_level':'WARN','service':{'enable_cors':False,'host':'127.0.0.1','http_port':http_port,'grpc_port':grpc_port},
        'storage':{'performance':{'max_optimization_threads':2,'max_search_threads':8},
            'wal':{'wal_capacity_mb':1,'wal_segments_ahead':0},**qdrant_paths(owner)},'telemetry_disabled':True}

def verify_qdrant_config(actual,owner,http_port,grpc_port):
    expected=qdrant_config(owner,http_port,grpc_port)
    if actual!=expected:raise RuntimeError('Actual Qdrant config differs from shared frozen factory')
    return expected

def write_qdrant_config(yaml,target,owner,http_port,grpc_port):
    target=Path(target)
    if target!=stack_base(owner)/'dependencies/qdrant.yaml':raise ValueError('Only exact owned Qdrant config path may be written')
    expected=qdrant_config(owner,http_port,grpc_port)
    with target.open('w',encoding='utf-8') as stream:yaml.dump(expected,stream)
    return verify_qdrant_config(yaml.load(target.read_text(encoding='utf-8')),owner,http_port,grpc_port)

def manifest():
    return {'delivery_root':str(DELIVERY_ROOT),'physical_formal_root':str(FORMAL_ROOT),
        'physical_diagnostic_root':str(DIAGNOSTIC_ROOT),
        'formal_arms':{str(i):str(formal_arm(i)) for i in range(1,5)},
        'diagnostic_owner':str(diagnostic_case()),'shared_qdrant_factory':'paths.qdrant_config',
        'only_physical_paths_changed':True}
