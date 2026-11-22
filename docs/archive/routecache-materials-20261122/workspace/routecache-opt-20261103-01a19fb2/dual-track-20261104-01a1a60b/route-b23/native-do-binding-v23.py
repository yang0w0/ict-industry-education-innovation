"""First runtime23 C64 native binding; root alone may admit or dispatch."""
import ast
import copy
import hashlib
from pathlib import Path
import time
import types

SEAL=Path(__file__).resolve().parent
BASE=SEAL.parent.parent
BINDING=BASE/'dual-track-20261104-01a1a60b/route-b/native_do_binding_v22.py'
RESOURCES=BASE/'dual-track-20261104-01a1a60b/route-b/native_do_binding_v22_attempt2.py'
for path,digest in [(BINDING,'fd96e2802af31b5b864bdb5b93e7a11367741c60b6fc7f4fa0a69f7e927e9650'),
        (RESOURCES,'652ff408d24d04ee08180b05e79f1b252194bbc0b3b26b1e85e52ebe34faf089')]:
    if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:raise RuntimeError('Pinned B22 source changed')
prior=types.ModuleType('_b23_inherited_resource_policy');prior.__file__=str(RESOURCES)
exec(compile(RESOURCES.read_text('utf-8'),str(RESOURCES),'exec'),prior.__dict__)
STABLE=copy.deepcopy(prior.STABLE)
source=BINDING.read_text('utf-8').replace('v22','v23').replace('B22','B23')
def once(old,new,count=1):
    global source
    if source.count(old)!=count:raise RuntimeError('B23 native binding anchor drift: '+old)
    source=source.replace(old,new)
once('t-01a1a60b/b1','t-01a1a60b/b3',2)
once("source=source.replace('38762','39762')","source=source.replace('38762','40262')")
once('REVISION=22','REVISION=23')
once("OWN=(*OWN,str(SEAL/'native_do_binding_v23.py'))",
     "OWN=(*OWN,str(SEAL/'native_do_binding_v23.py'),str(BASE/'dual-track-20261104-01a1a60b/route-b/native_do_binding_v22.py'),str(BASE/'dual-track-20261104-01a1a60b/route-b/native_do_binding_v22_attempt2.py'))")
anchor="module=types.ModuleType('_route_b_native_DO_v23_binding')"
once(anchor,"once(\"'formal_pairs_added':0,'performance_valid':False,'fair_D_O':True\",\"'formal_pairs_added':0,'performance_valid':False,'fair_D_O':True,'stable_prearm_headroom':_STABLE_POLICY\",3)\n"+anchor)
once("module.__dict__['_NEW_REVIEW_GATE']=require_review","module.__dict__['_NEW_REVIEW_GATE']=require_review\nmodule.__dict__['_STABLE_POLICY']=STABLE")
namespace={'__file__':str(__file__),'__name__':'_b23_native_binding','STABLE':STABLE}
exec(compile(source,str(BINDING)+'::same-gates-runtime23','exec'),namespace)
module=namespace['module'];c=module.c
resource_source=RESOURCES.read_text('utf-8');tree=ast.parse(resource_source)
guard_source='\n\n'.join(ast.get_source_segment(resource_source,node) for node in tree.body
    if isinstance(node,ast.FunctionDef) and node.name in ('stable_headroom','preflight'))
namespace.update(module=module,c=c,Path=Path,time=time,STABLE=STABLE,_preflight=c.preflight)
exec(compile(guard_source,str(RESOURCES)+'::unchanged-two-prearm-guards','exec'),namespace)
stable_headroom=namespace['stable_headroom'];preflight=namespace['preflight'];c.preflight=preflight

if __name__=='__main__':namespace['main']()
