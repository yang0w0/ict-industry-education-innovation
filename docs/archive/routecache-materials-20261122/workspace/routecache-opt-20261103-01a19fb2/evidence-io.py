"""Read declared gzip storage and legacy plain native exports without guessing data."""
import gzip
from pathlib import Path


def open_text(path, encoding='utf-8-sig'):
    path = Path(path)
    if not path.is_file() and path.with_name(path.name + '.gz').is_file():
        path = path.with_name(path.name + '.gz')
    with path.open('rb') as source:
        compressed = source.read(2) == b'\x1f\x8b'
    return gzip.open(path, 'rt', encoding=encoding) if compressed else path.open(encoding=encoding)
