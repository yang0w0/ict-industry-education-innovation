"""Reconstruct the first setup-only controller exactly from its frozen hash."""
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
archive = root / 'attempts/setup-cache-permission'
source = (root / 'openloop_runner.py').read_text(encoding='utf-8')
source = source.replace(
    "               AIPERF_DATASET_MMAP_CACHE_DIR=str(ROOT / 'dataset-mmap-cache'),\n"
    "               AIPERF_DATASET_MMAP_BASE_PATH=str(out / 'mmap'), AIPERF_DATASET_MMAP_CACHE_ENABLED='false',\n", '')
source = source.replace(
    "                if result['state'] != 'complete' and not (ROOT / 'batches' / result['case'] / 'artifacts/profile_export_aiperf.json').exists():\n"
    "                    raise RuntimeError('client/setup/export failure without native statistics; stop dispatch for diagnosis')\n", '')
previous = json.loads((archive / 'protocol.json').read_text(encoding='utf-8'))
digest = hashlib.sha256(source.encode()).hexdigest()
assert digest == previous['script_sha256']['openloop_runner.py'], digest
(archive / 'openloop_runner.py').write_text(source, encoding='utf-8')
(archive / 'setup-failure-audit.json').write_text(json.dumps({
    'attempts': 5, 'profiling_started': False, 'formal_mock_requests': 0,
    'mock_completed_each_before_after': [4, 4], 'reconstructed_source_sha256': digest,
}, indent=2), encoding='utf-8')
print('setup-only source reconstructed and verified against frozen SHA-256')
