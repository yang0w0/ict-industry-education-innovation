"""No inference requests: verify the Mock runtime configuration interface."""
import run
proc = run.launch([run.ROOT / 'bin/mock-backend.exe', '-addr', '127.0.0.1:19201'], run.OUT / 'admin-probe.log')
try:
    run.ready(19201, '/health', proc)
    actual = run.http(19201, '/admin/config?baseLatencyMs=240&tpotMs=12', method='POST')
    assert actual['base_latency_ms'] == 240 and actual['tpot_ms'] == 12, actual
    print('Mock admin query POST verified; zero inference requests', flush=True)
    run.save(run.OUT / 'admin-probe.json', actual)
finally:
    run.stop(proc)
    for handle in run.HANDLES:
        handle.close()
