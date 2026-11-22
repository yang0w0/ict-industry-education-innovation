import json
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import harness as h
receipt=json.loads((h.OUT/'epoch-v5/dependencies-current.json').read_text(encoding='utf-8'))
resolved=Path(receipt['folder']).resolve()
print(json.dumps(dict(cwd=os.getcwd(),self_file=__file__,harness_file=h.__file__,out=str(h.OUT),out_exists=h.OUT.exists(),resolved=str(resolved),parent_resolved=str((h.OUT/'epoch-v5').resolve()),inside=resolved.is_relative_to((h.OUT/'epoch-v5').resolve()),characters=[hex(ord(x)) for x in str(h.OUT)[3:5]]),ensure_ascii=True))
frozen=json.loads((h.OUT/'epoch-v5/SOURCE-FROZEN.json').read_text(encoding='utf-8'))
print(json.dumps({key:dict(value=frozen[key],exists=Path(frozen[key]).exists()) for key in ('binary','source_inventory')},ensure_ascii=True))
