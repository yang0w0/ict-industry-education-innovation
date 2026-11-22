import hashlib,json,sys
from pathlib import Path
root=Path(sys.argv[1]).resolve()
rules=json.loads(Path(__file__).with_name('baseline-newline-preparation.json').read_text(encoding='utf-8'))
for name,rule in rules.items():
    target=(root/name).resolve()
    assert target.is_relative_to(root)
    data=target.read_bytes()
    assert hashlib.sha256(data).hexdigest()==rule['original_sha256'],name
    normalized=data.replace(b'\r\n',b'\n')
    assert hashlib.sha256(normalized).hexdigest()==rule['normalized_sha256'],name
    target.write_bytes(normalized)
