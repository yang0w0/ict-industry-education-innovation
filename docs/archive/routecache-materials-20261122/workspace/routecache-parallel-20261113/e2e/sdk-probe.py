"""Check the frozen SDK ABI, all versions, and actual imported module ownership."""
import importlib
import importlib.metadata
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parent
SDK = ROOT / 'runtime/sdk'
sys.path.insert(0, str(SDK))
assert sys.version_info[:2] == (3, 12) and struct.calcsize('P') == 8
assert sys.platform == 'win32'
frozen = json.loads((ROOT / 'evidence/sdk/FROZEN.json').read_text('utf-8-sig'))
versions = frozen['versions']['versions']
modules = {'annotated-types': 'annotated_types', 'pydantic_core': 'pydantic_core',
           'typing-extensions': 'typing_extensions', 'typing-inspection': 'typing_inspection'}
origins = {}
for name, expected in versions.items():
    dist = importlib.metadata.distribution(name)
    assert dist.version == expected, (name, dist.version, expected)
    assert Path(dist.locate_file('')).resolve() == SDK.resolve(), name
    module = importlib.import_module(modules.get(name, name.replace('-', '_')))
    location = Path(module.__file__).resolve()
    assert location.is_relative_to(SDK.resolve()), (name, str(location))
    origins[name] = {'version': dist.version, 'module': location.relative_to(SDK).as_posix()}
print(json.dumps({'python': sys.version, 'python_executable': sys.executable,
                  'abi': 'CPython3.12 win_amd64', 'packages': origins}, indent=2))
