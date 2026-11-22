"""Only add finite1200 C2 materialization; old grammar/rows/sequence remain byte-identical."""
import inspect
from pathlib import Path
import matrix_workload_v1 as prior

ORIGINAL_V1_SHA256='d267ca7fd51271b740707ff5f84bd02db3aa2dad04d3f123b1f4e338b1aff476'
TIERS=(1,2,4,8,16,32,64)
CAPS={c:min(600*c,6000) for c in TIERS}
rows=prior.rows
line=prior.line

def materialize(directory,count=1200):
    if type(count) is not int or count!=1200:raise ValueError('This wrapper only adds frozenC2 cap1200')
    if prior.sha(Path(prior.__file__))!=ORIGINAL_V1_SHA256:raise RuntimeError('Original matrix generator changed')
    # Fresh function namespace changes only the allowedcap table and generator identity; no old globals/files are modified.
    namespace=dict(vars(prior));namespace.update(CAPS=CAPS,__file__=str(Path(__file__).resolve()))
    exec(compile(inspect.getsource(prior.materialize),str(Path(__file__))+'::original-materialize','exec'),namespace)
    return namespace['materialize'](directory,count)
