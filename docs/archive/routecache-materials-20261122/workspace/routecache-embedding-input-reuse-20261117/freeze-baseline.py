import hashlib
import json
from pathlib import Path
import tarfile

root = Path(__file__).resolve().parent
baseline = root.parent / 'routecache-retest-baseline-89594e7-20261117'
manifest = json.loads((baseline/'build-receipt.json').read_text(encoding='utf-8'))
archive = baseline/'core-source.tar.gz'
assert hashlib.sha256(archive.read_bytes()).hexdigest() == manifest['source_archive_sha256']
destination = (root/'baseline-source').resolve()
destination.mkdir(exist_ok=False)
with tarfile.open(archive, 'r:gz') as tar:
    for member in tar.getmembers():
        assert member.isfile() and (destination/member.name).resolve().is_relative_to(destination)
        assert member.name in manifest['source_files']
    tar.extractall(destination, filter='data')
assert all(hashlib.sha256((destination/name).read_bytes()).hexdigest()==digest for name,digest in manifest['source_files'].items())
print('Verified frozen baseline production source:',len(manifest['source_files']))
