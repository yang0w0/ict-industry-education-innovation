"""Activated only in owned AIPerf child environments, never in Gateway/backend."""
import os

if _root := os.environ.get('AIPERF_ARTIFACT_GZIP_ROOT'):
    try:
        from artifact_gzip_io import install
        install(_root)
    except BaseException:
        import traceback
        traceback.print_exc()
        os._exit(93)

# Optional passive native phase-log evidence. Missing/failed tap must fail the parent postgate.
if os.environ.get('ROUTECACHE_NATIVE_PHASE_LOG_V1') == '1':
    try:
        from native_phase_log_tap import install as _install_native_phase_log
        _install_native_phase_log(os.environ.get('AIPERF_ARTIFACT_GZIP_ROOT'))
    except BaseException:
        pass  # Keep original native record/output behavior; absent evidence is invalid.
