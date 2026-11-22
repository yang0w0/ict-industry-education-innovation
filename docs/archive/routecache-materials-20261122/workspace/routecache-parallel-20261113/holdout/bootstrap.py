"""Read-only provenance copy and pure-function extraction; never imports old drivers."""
import ast
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parents[1]
CACHE = BASE / 'l3-lifecycle-goal-20261113-01'
OLD = BASE / 'l3-retrieval-opt-20261111-01'

def main():
    dest = ROOT / 'private' / 'inherited'
    dest.mkdir(parents=True, exist_ok=False)
    paths = [OLD/'fresh-v7/generator.py', OLD/'fresh-v7/semantic-proof.json',
             OLD/'fresh-v7/positive-equivalence-proof.json',
             OLD/'epoch-v7/independent-safety-review/receipt.json',
             CACHE/'canonical-split-audit-01.json', CACHE/'dataset-split.json',
             CACHE/'handoff/v7-functional-gate-repro-02/EXPORT.json',
             BASE/'routecache-origin-routing-goal-20261113-01/INTEGRATION-v7.json']
    provenance = []
    for p in paths:
        name = p.name if p.name != 'generator.py' else 'v7_generator.original.py'
        raw = p.read_bytes()
        (dest/name).write_bytes(raw)
        provenance.append(dict(source=str(p), copy=name, sha256=hashlib.sha256(raw).hexdigest()))
    tree = ast.parse(paths[0].read_text(encoding='utf-8-sig'))
    wanted = {'taskkey', 'clock', 'timeanswer', 'answer', 'newcontract', 'newinputs', 'negative', 'body'}
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in wanted]
    assert {n.name for n in nodes} == wanted
    header = 'import json\nfrom fractions import Fraction\ndef js(o):\n return json.dumps(o,ensure_ascii=False,sort_keys=True,separators=(",",":"))\n'
    pure = header + '\n\n'.join(ast.unparse(n) for n in nodes) + '\n'
    (dest/'oracle.py').write_text(pure, encoding='utf-8', newline='\n')
    provenance.append(dict(copy='oracle.py', sha256=hashlib.sha256(pure.encode()).hexdigest(),
                           extraction='AST-only exact function bodies; no old top-level driver executed', functions=sorted(wanted)))
    (dest/'PROVENANCE.json').write_text(json.dumps(provenance, indent=2), encoding='utf-8')
    print(json.dumps(dict(copied=len(paths), extracted=len(nodes))))

if __name__ == '__main__':
    main()
