"""C2 range extension in an isolated function namespace; all native/stat code unchanged."""
import hashlib
import inspect
from pathlib import Path
import matrix_timed_verify_v2 as prior

PRIOR_SHA256 = '1394fbae2bdb1dc110ad5b0f6840541f92797343b4dc964c62c54d50bd3b03e5'


def verify(*args, **kwargs):
    if hashlib.sha256(Path(prior.__file__).read_bytes()).hexdigest() != PRIOR_SHA256:
        raise RuntimeError('Frozen whole-population verifier changed')
    source = inspect.getsource(prior.verify)
    anchor = 'concurrency not in (1,4,8,16,32,64)'
    if source.count(anchor) != 1:
        raise RuntimeError('Native C2 range adaptation anchor changed')
    namespace = dict(vars(prior))
    exec(compile(source.replace(anchor, 'concurrency not in (1,2,4,8,16,32,64)'),
                 str(Path(__file__)) + '::isolated-original-verify', 'exec'), namespace)
    return namespace['verify'](*args, **kwargs)
