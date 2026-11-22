"""Read only Qdrant context metadata/counts, never questions or vectors."""
from pathlib import Path
import datetime
import json
import urllib.request

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
config = json.loads((ROOT / 'final-v3-c64' / 'config.json').read_text(encoding='utf-8-sig'))
options = config['cache']['l3']['vector_store']
base = options['address'].rstrip('/') + '/collections/' + options['collection']
must = [{'key': 'entry_kind', 'match': {'value': 'routecache_semantic'}}]
def read(path, body):
    request = urllib.request.Request(base + path, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'}, method='POST')
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.load(response)['result']

total = read('/points/count', {'exact': True, 'filter': {'must': must}})['count']
empty = read('/points/count', {'exact': True, 'filter': {'must': must + [
    {'key': 'session', 'match': {'value': ''}}, {'key': 'evidence', 'match': {'value': ''}}]}})['count']
sample = read('/points/scroll', {'limit': 1, 'filter': {'must': must}, 'with_vector': False,
                              'with_payload': {'include': ['session', 'evidence', 'profile_identity_version']}})['points']
fields = {}
if sample:
    for key in ('session', 'evidence'):
        value = sample[0]['payload'].get(key)
        fields[key] = {'present': key in sample[0]['payload'], 'type': type(value).__name__,
                       'empty_string': isinstance(value, str) and value == '',
                       'length': len(value) if isinstance(value, str) else None}
record = {'at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
          'collection': options['collection'], 'native_entries': total,
          'entries_with_session_and_evidence_both_empty_strings': empty,
          'sample_field_types': fields, 'all_native_contexts_proven_empty': total > 0 and total == empty,
          'scope': '3 read-only local Qdrant metadata/count requests; no vectors/questions/model/gateway requests; no writes'}
(OUT / 'bank-context-proof.json').write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps(record, ensure_ascii=False))
