"""Opt-in startup for the isolated EngineCore wrapper."""

import os
from pathlib import Path


if root := os.environ.get("ROUTECACHE_CORE_QUEUE_OVERLAY"):
    try:
        from routecache_core_queue_loader import install

        install(Path(root))
    except Exception as error:
        # Python normally continues after sitecustomize raises Exception.
        raise SystemExit(f"Core queue overlay rejected startup: {error}") from error
elif os.environ.get("ROUTECACHE_CPU_CHAIN_ENGINE") or os.environ.get("ROUTECACHE_CPU_CHAIN_CLIENT"):
    from cpu_chain import bootstrap

    bootstrap()
