"""Offline lossless gzip forecast; historical inputs are opened read-only."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path


class CountSink(io.RawIOBase):
    def __init__(self):
        self.bytes = 0

    def write(self, data):
        self.bytes += len(data)
        return len(data)


def project(path):
    sink = CountSink()
    digest = hashlib.sha256()
    decoded_bytes = 0
    with path.open('rb') as source, gzip.GzipFile(filename='', fileobj=sink, mode='wb', compresslevel=1, mtime=0) as compressed:
        while chunk := source.read(65536):
            decoded_bytes += len(chunk)
            digest.update(chunk)
            compressed.write(chunk)
    return {'source': str(path.resolve()), 'decoded_bytes': decoded_bytes,
            'decoded_sha256': digest.hexdigest(), 'projected_gzip_bytes': sink.bytes,
            'saving_bytes': decoded_bytes - sink.bytes, 'source_mutated': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('inputs', type=Path, nargs='+')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    rows = [project(path) for path in args.inputs]
    args.output.write_text(json.dumps({'offline_only': True, 'files': rows}, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'files': len(rows), 'saved_bytes': sum(row['saving_bytes'] for row in rows)}))
