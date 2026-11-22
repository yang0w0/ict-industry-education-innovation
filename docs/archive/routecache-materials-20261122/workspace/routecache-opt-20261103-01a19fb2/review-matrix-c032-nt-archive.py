"""Exact C32 NT read-only review, reusing the accepted C16 full-byte/closure audit."""
import hashlib
import inspect
from pathlib import Path
import types
import review_matrix_c016_nt_archive as prior


def main():
    source=inspect.getsource(prior.main)
    for before,after in (('driver.configured(BASE,16,','driver.configured(BASE,32,'),
                         ('driver.source_root(BASE,16)','driver.source_root(BASE,32)'),
                         ('driver.scope(16)','driver.scope(32)'),
                         ("ledger['charged_seconds']==35262","ledger['charged_seconds']==35762")):
        if before not in source:raise RuntimeError('Accepted C16 review adaptation anchor changed')
        source=source.replace(before,after)
    anchor="'review_script_sha256':sha(Path(__file__)),"
    if source.count(anchor)!=1:raise RuntimeError('Review source binding anchor changed')
    source=source.replace(anchor,anchor+"'template_review_source_sha256':_TEMPLATE_SHA,'adapted_review_sha256':_ADAPTED_SHA,")
    module=types.ModuleType('_independent_exact_c032_NT_review')
    module.__dict__.update(vars(prior));module.__file__=str(Path(__file__).resolve())
    module.__dict__.update(WORK=prior.BASE/'owned-matrix-nt-db-archive-v1/c032',
        PLAN_SHA='3af21223521f183fc2333457fb057e7d60f9d2d3d0cbb60ab05ee5a6b5ab22c8',
        _TEMPLATE_SHA=prior.sha(Path(prior.__file__)),_ADAPTED_SHA=hashlib.sha256(source.encode()).hexdigest())
    exec(compile(source,module.__file__+'::same-exact-archive-review','exec'),module.__dict__)
    module.main()


if __name__=='__main__':main()
