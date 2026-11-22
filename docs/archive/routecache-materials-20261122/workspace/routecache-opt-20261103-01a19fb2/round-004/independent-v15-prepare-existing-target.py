"""Map one existing test source to an external merged copy; never edits checkout."""
import json
from pathlib import Path
import re

here=Path(__file__).resolve().parent
candidate=json.loads((here/'candidate-v15.json').read_text(encoding='utf-8'))
target=Path(candidate['source_root'])/'internal/cache/semantic_observation_test.go'
parts=[target.read_text(encoding='utf-8'),(here/'independent-v15-combined_test.go').read_text(encoding='utf-8')]
imports,bodies=set(),[]
for part in parts:
    match=re.fullmatch(r'package cache\s+import\s*\((.*?)\)\s*(.*)',part,re.S)
    assert match
    imports.update(line.strip() for line in match.group(1).splitlines() if line.strip())
    bodies.append(match.group(2))
merged=here/'independent-v15-existing-target_test.go'
with merged.open('x',encoding='utf-8') as stream:
    stream.write('package cache\n\nimport (\n'+'\n'.join(' '+name for name in sorted(imports))+'\n)\n\n'+'\n'.join(bodies))
with (here/'independent-v15-existing-target-overlay.json').open('x',encoding='utf-8') as stream:
    json.dump({'Replace':{str(target):str(merged)}},stream,indent=2)
print('external existing-target overlay prepared')
