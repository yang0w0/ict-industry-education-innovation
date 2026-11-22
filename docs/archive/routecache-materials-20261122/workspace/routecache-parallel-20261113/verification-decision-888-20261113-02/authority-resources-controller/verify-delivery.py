"""Read-only byte verification; never a resource, authority, or performance gate."""
from pathlib import Path
import hashlib
import json
import zipfile

ROOT=Path(__file__).resolve().parent


def digest(stream):
    return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    manifest=json.loads((ROOT/'DELIVERY-SHA256.json').read_text('utf-8'))
    for name,expected in manifest['files'].items():
        path=(ROOT/name).resolve()
        if not path.is_relative_to(ROOT):raise ValueError('Path escape')
        with path.open('rb') as stream:actual={'bytes':path.stat().st_size,'sha256':digest(stream)}
        if actual!=expected:raise ValueError('Delivery drift: '+name)
    with zipfile.ZipFile(ROOT/'authority-resources-controller.zip') as archive:
        table=json.loads(archive.read('ARCHIVE-SHA256.json'))
        if len(set(archive.namelist()))!=len(archive.namelist()) or set(archive.namelist())!=set(table)|{'ARCHIVE-SHA256.json'}:
            raise ValueError('Unexpected/duplicate ZIP entry')
        for name,expected in table.items():
            with archive.open(name) as stream:actual={'bytes':archive.getinfo(name).file_size,'sha256':digest(stream)}
            if actual!=expected:raise ValueError('ZIP drift: '+name)
    print(json.dumps(dict(status='PASS_BYTES_ONLY_NOT_AUTHORITY_OR_RESOURCE_ADMISSION',
                         files=len(manifest['files']),archive_members=len(table),HTTP=0)))


if __name__=='__main__':main()
