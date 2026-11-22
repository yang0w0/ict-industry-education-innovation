"""Preserve diagnostic 01 and correct its Qdrant config extension in a new attempt."""
from pathlib import Path
import types

path = Path(__file__).with_name('diagnose_qdrant_path.py')
source = path.read_text(encoding='utf-8')
replacements = {
    "cfg = OUT / (name+'.json')": "cfg = OUT / (name+'.yaml')",
    'qdrant-path01': 'qdrant-path02',
    'pathdiag01': 'pathdiag02',
    'rc4030-path01': 'rc4030-path02',
}
for old, new in replacements.items():
    assert source.count(old) == 1, old
    source = source.replace(old, new)
module = types.ModuleType('path_diagnostic_v2')
module.__file__ = str(path)
exec(compile(source, str(path), 'exec'), module.__dict__)
module.main()
