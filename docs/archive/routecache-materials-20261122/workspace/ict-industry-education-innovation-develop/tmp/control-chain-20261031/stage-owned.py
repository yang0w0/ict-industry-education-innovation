"""Review/stage this run's delta without touching pre-existing working changes."""
from pathlib import Path
import base64
import difflib
import hashlib
import json
import re
import subprocess
import sys
import zlib

root = Path(__file__).resolve().parents[2]
if '--stage' in sys.argv:
    staged = subprocess.run(['git','diff','--cached','--name-only'],cwd=root,capture_output=True,check=True).stdout
    if staged.strip():raise RuntimeError('index is no longer empty; stop before staging')
patch = zlib.decompress(base64.b64decode(sys.argv[1])).decode('utf-8')
sections = re.split(r'(?=^diff --git )', patch, flags=re.M)
targets = {}
for section in sections:
    if not section:
        continue
    path = re.match(r'diff --git a/(.*?) b/', section).group(1)
    head = subprocess.run(['git', 'show', 'HEAD:'+path], cwd=root, capture_output=True, check=True).stdout.decode('utf-8')
    source = head.splitlines(True)
    lines = section.splitlines(True)
    baseline, cursor, i = [], 0, 0
    while i < len(lines):
        hunk = re.match(r'@@ -(\d+)(?:,\d+)? \+\d+(?:,\d+)? @@', lines[i])
        if not hunk:
            i += 1
            continue
        start = int(hunk.group(1))-1
        baseline.extend(source[cursor:start])
        cursor, i = start, i+1
        while i < len(lines) and not lines[i].startswith('@@ '):
            line = lines[i]
            if line.startswith((' ', '-')):
                if source[cursor] != line[1:]:
                    raise RuntimeError(f'initial patch mismatch: {path}:{cursor+1}')
                cursor += 1
            if line.startswith((' ', '+')):
                baseline.append(line[1:])
            i += 1
    baseline.extend(source[cursor:])
    final = (root/path).read_text(encoding='utf-8')
    # The old uncommitted stop/drain gate in run_load was replaced by our new
    # storage gate; the remaining old arm gate is left in the working tree only.
    if path.endswith('semantic_perf.py'):
        final = final.replace('    require_controlled_client()\n', '')
    initial = difflib.SequenceMatcher(None, source, baseline, autojunk=False)
    for tag, a, b, c, d in reversed(initial.get_opcodes()):
        if tag == 'equal':
            continue
        before, after = ''.join(baseline[c:d]), ''.join(source[a:b])
        if path.endswith('semantic_perf.py') and before == '    require_controlled_client()\n':
            continue
        if not before or final.count(before) != 1:
            raise RuntimeError(f'cannot safely separate existing changes: {path} {tag} {a}:{b} count={final.count(before)}')
        final = final.replace(before, after, 1)
    if path.endswith('semantic_perf.py'):
        compile(final, path, 'exec')
        assert 'def old_abort_audit' not in final and 'def storage_preflight' not in final
        assert 'def require_storage_clearance' in final
        assert 'budget_abort.request(' in final and 'controlled=True,abort=budget_abort' in final
        assert '):require_storage_clearance()' in final
    targets[path] = final

owned = ['CHANGELOG.md', 'tests/l3-acceptance/README.md',
         'tests/l3-acceptance/client_control.py', 'tests/l3-acceptance/test_client_control.py',
         'tools/loadgen/control.go', 'tools/loadgen/control_test.go', 'tools/loadgen/diagnostic_events.go',
         'tools/loadgen/live.go', 'tools/loadgen/main.go', 'tools/loadgen/trace.go']
for path in owned:
    targets[path] = (root/path).read_text(encoding='utf-8')

for path, final in targets.items():
    old = subprocess.run(['git', 'show', 'HEAD:'+path], cwd=root, capture_output=True)
    head = old.stdout.decode('utf-8') if old.returncode == 0 else ''
    print(json.dumps(dict(path=path, sha256=hashlib.sha256(final.encode()).hexdigest(),
                         added=sum(x.startswith('+') and not x.startswith('+++') for x in difflib.unified_diff(head.splitlines(), final.splitlines())),
                         removed=sum(x.startswith('-') and not x.startswith('---') for x in difflib.unified_diff(head.splitlines(), final.splitlines())))))
    if '--stage' in sys.argv or '--refresh' in sys.argv:
        blob = subprocess.run(['git', 'hash-object', '-w', '--stdin'], cwd=root,
                              input=final.encode('utf-8'), capture_output=True, check=True).stdout.decode().strip()
        subprocess.run(['git', 'update-index', '--add', '--cacheinfo', '100644', blob, path], cwd=root, check=True)
