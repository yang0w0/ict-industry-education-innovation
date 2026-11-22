"""Record the two known Dockerfile edits omitted by initial extension filtering.

This reconstructed preimage is explicitly not a contemporaneous byte capture.
The original source-before.zip and its original inventory remain unchanged.
"""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
root = HERE.parent / 'routecache-final-engineering-20261106'
name = 'deploy/Dockerfile'
data = (root / name).read_bytes()
edits = [(b'FROM golang:1.27.4-alpine AS builder', b'FROM golang:1.27-alpine AS builder'),
         (b'docker run --rm -p 127.0.0.1:8080:8080', b'docker run --rm -p 8080:8080')]
for after, before in edits:
    if data.count(after) != 1:
        raise SystemExit('unexpected Dockerfile content; refusing to reconstruct')
    data = data.replace(after, before, 1)
target = HERE / 'source-before-supplemental' / name
target.parent.mkdir(parents=True, exist_ok=True)
with target.open('xb') as out:
    out.write(data)
record = dict(initial_capture=False, provenance='Reconstructed from the two exact edits confirmed by the owning agent; original byte-level identity was not captured.',
              original_snapshot_modified=False, files={name:dict(sha256=hashlib.sha256(data).hexdigest(), bytes=len(data))})
(HERE / 'source-before-supplemental.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
