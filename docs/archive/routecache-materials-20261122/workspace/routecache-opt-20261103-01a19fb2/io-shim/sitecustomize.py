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
