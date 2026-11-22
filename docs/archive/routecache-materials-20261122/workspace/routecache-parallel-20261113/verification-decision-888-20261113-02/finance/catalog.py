"""Read-only source snapshots. No owning code import, network or ledger writer."""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import hashlib
import json

ROOT = Path(__file__).resolve().parent
PROJECTS = ROOT.parents[2]
PARALLEL = ROOT.parents[1]
OWNER = PROJECTS / 'routecache-opt-20261103-01a19fb2'
ROUTING = PROJECTS / 'routecache-origin-routing-goal-20261113-01'
CACHE = PROJECTS / 'l3-lifecycle-goal-20261113-01'
BUNDLE = PARALLEL / 'acceptance/controller-review-888-20261113-07/review-1794571421138540600'

def stamp():
    return datetime.now(timezone(timedelta(hours=8))).isoformat()

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')

class Catalog:
    def __init__(self):
        self.started = stamp()
        self.rows = []
        self.by_path = {}
        self.missing = []
        self.drift = []

    def add(self, path, role='actual', required=False):
        path = Path(path).absolute()
        # Old/new private holdout rows, banks, generator and GT are out of scope.
        parts = {x.lower() for x in path.parts}
        if 'holdout' in parts:
            allowed = ('public' in parts or path.name.startswith(('WINDOW-RETURN', 'WINDOW-GRANT')) or path.name in {'BATCH.json', 'CLOSED.json', 'RUN.json', 'origin-final-status.json', 'DEPENDENCIES-RUNTIME.json', 'POST-PROCESS-AUDIT.json', 'POST-PORT-AUDIT.json', 'seed-final-stats.json', 'query-final-stats.json'} or path.name.endswith(('-started.json', '-closed.json')))
            if not allowed or 'private' in parts or 'terminal-blind-v1' in parts:
                raise ValueError('Private holdout source prohibited: ' + str(path))
        if 'raw' in parts or path.name in {'observations.jsonl', 'inputs.jsonl', 'seeds.jsonl', 'gt.jsonl', 'mapping.jsonl'}:
            raise ValueError('Per-question source prohibited: ' + str(path))
        key = str(path).casefold()
        if key in self.by_path:
            return self.by_path[key]
        if not path.is_file():
            self.missing.append({'path': str(path), 'role': role, 'required': required})
            if required:
                raise FileNotFoundError(path)
            return None
        raw = path.read_bytes()
        sha = digest(raw)
        target = ROOT / 'sources' / (sha + '-' + path.name)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            assert target.read_bytes() == raw
        else:
            target.write_bytes(raw)
        row = {'source_id': 'source-' + str(len(self.rows) + 1).zfill(4), 'path': str(path), 'sha256': sha, 'bytes': len(raw), 'snapshot': target.relative_to(ROOT).as_posix(), 'read_at_asia_shanghai': stamp(), 'role': role, 'private_per_question_data': False}
        self.rows.append(row)
        self.by_path[key] = row
        return row

    def json(self, path, role='actual', required=True):
        row = self.add(path, role, required)
        return json.loads((ROOT / row['snapshot']).read_text(encoding='utf-8-sig')) if row else None

    def finish(self):
        for row in self.rows:
            p = Path(row['path'])
            now = digest(p.read_bytes()) if p.is_file() else None
            if now != row['sha256']:
                self.drift.append({'path': row['path'], 'snapshot_sha256': row['sha256'], 'current_sha256': now, 'meaning': 'Snapshot remains original; later version excluded from this cut'})
        value = {'snapshot_started_asia_shanghai': self.started, 'snapshot_finished_asia_shanghai': stamp(), 'scope': 'Named owner ledger/rules and curated ticket/return/aggregate sources; not a filesystem-wide or private-question audit', 'sources': self.rows, 'missing': self.missing, 'source_drift_after_read': self.drift, 'owning_sources_written': 0, 'services_HTTP_Go_native_or_load_started': 0}
        write_json(ROOT / 'SOURCE-INDEX.json', value)
        return value
