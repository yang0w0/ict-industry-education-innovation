"""Read-only binding checks, before a native window or services can be claimed."""
import hashlib
import json
from pathlib import Path

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def qualified_inputs(directory):
    directory=Path(directory)
    q=read(directory/'QUALIFIED.json')
    gateway=Path(q.get('gateway_path',directory/'gateway.exe'))
    archive=Path(q.get('source_archive_path',directory/'tested-source.zip'))
    assert sha(gateway)==q['binary_sha256'], 'qualified gateway drift'
    assert sha(archive)==q['source_zip_sha256'], 'qualified source drift'
    mock=None
    if q.get('mock_binary_sha256'):
        mock=Path(q.get('mock_binary_path',directory/'mock-backend.exe'))
        assert sha(mock)==q['mock_binary_sha256'], 'qualified Mock drift'
        gate=read(directory/'FUNCTIONAL-GATE.json')
        receipt_path=Path(gate['receipt'])
        assert sha(receipt_path)==gate['receipt_sha256'], 'functional receipt drift'
        result=read(receipt_path)
        assert result['functional_gate_passed'] and result['all_expected_suites_passed'] and result['SDK_13_passed'], 'final functional gate not passed'
        assert result['exit_code']==0 and result['all_resource_handles_terminal'], 'functional run/cleanup failed'
        assert result['source_zip_sha256']==q['source_zip_sha256'], 'functional source mismatch'
        assert result['binaries']['gateway.exe']==q['binary_sha256'], 'functional gateway mismatch'
        assert result['binaries']['mock-backend.exe']==q['mock_binary_sha256'], 'functional Mock mismatch'
    return q,gateway,archive,mock
