"""Reuse the frozen C16 read-only readiness audit for the two prepared later tiers."""
import hashlib
from pathlib import Path
import types
import review_matrix_c016_v4_readiness as template


def review(concurrency):
    if type(concurrency) is not int or concurrency not in (32,64):
        raise ValueError('Only the prepared C32/C64 protocols are owned here')
    raw=Path(template.__file__).read_text(encoding='utf-8')
    source=raw.replace('C=16;',f'C={concurrency};').replace("'C':16,",f"'C':{concurrency},")
    source=source.replace('==(6000,16,60,120)',f'==(6000,{concurrency},60,120)')
    source=source.replace('C16',f'C{concurrency}').replace('c016',f'c{concurrency:03d}')
    anchor="'review_script_sha256':c.sha(Path(__file__)),"
    if raw.count('C=16;')!=1 or source.count(anchor)!=1:
        raise RuntimeError('Frozen C16 audit adaptation anchor changed')
    source=source.replace(anchor,anchor+"'reused_C16_review_template_sha256':_TEMPLATE_SHA,'adapted_review_sha256':_ADAPTED_SHA,")
    module=types.ModuleType(f'_owned_c{concurrency:03d}_prospective_review');module.__file__=str(Path(__file__).resolve())
    module.__dict__.update(_TEMPLATE_SHA=hashlib.sha256(raw.encode()).hexdigest(),_ADAPTED_SHA=hashlib.sha256(source.encode()).hexdigest())
    exec(compile(source,module.__file__+f'::C{concurrency}-same-audit','exec'),module.__dict__)
    module.main()


if __name__=='__main__':
    for concurrency in (32,64):review(concurrency)
