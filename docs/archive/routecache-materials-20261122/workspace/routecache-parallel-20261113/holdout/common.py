import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')

def digest(value):
    return hashlib.sha256(value if isinstance(value, bytes) else encode(value)).hexdigest()

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def rows(path):
    with Path(path).open(encoding='utf-8-sig') as stream:
        return [json.loads(line) for line in stream if line.strip()]

def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as stream:
        stream.write(encode(value) + b'\n')

def jsonl(path, records):
    with Path(path).open('xb') as stream:
        for row in records:
            stream.write(encode(row) + b'\n')

def verify_seal():
    seal = read(ROOT/'public/SEAL.json')
    for relative, expected in seal['files'].items():
        if digest((ROOT/relative).read_bytes()) != expected:
            raise ValueError('sealed file drift: '+relative)
    return seal
