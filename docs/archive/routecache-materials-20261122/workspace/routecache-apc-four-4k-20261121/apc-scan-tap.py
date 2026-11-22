"""Local vLLM experiment counters and a drained prefix-cache reset."""

import os
import time

from vllm.v1.core.sched.async_scheduler import AsyncScheduler


class ScanScheduler(AsyncScheduler):
    def __init__(self, vllm_config, kv_cache_config, **kwargs):
        super().__init__(vllm_config=vllm_config, kv_cache_config=kv_cache_config, **kwargs)
        self.poll_at = 0
        self.port_label = os.environ["APC_SCAN_ENGINE_PORT"]
        config = vllm_config.cache_config
        print(
            "APC4K_CONFIG",
            f"port={self.port_label} apc={config.enable_prefix_caching} "
            f"async={vllm_config.scheduler_config.async_scheduling} "
            f"mamba={config.mamba_cache_mode} block_size={config.block_size} "
            f"pool_blocks={kv_cache_config.num_blocks} groups={len(kv_cache_config.kv_cache_groups)}",
            flush=True,
        )

    def add_request(self, request):
        if "apc4k-prefix-reset-" in request.request_id:
            print("APC4K_RESET", request.request_id, self.reset_prefix_cache(), flush=True)
        return super().add_request(request)

    def update_from_output(self, scheduler_output, model_runner_output):
        result = super().update_from_output(scheduler_output, model_runner_output)
        now = time.monotonic()
        if now >= self.poll_at:
            self.poll_at = now + .5
            cached = self.kv_cache_manager.block_pool.cached_block_hash_to_block._cache
            blocks = sum(1 if hasattr(entry, "block_id") else len(entry) for entry in cached.values())
            print("APC4K_SAMPLE", f"{now:.6f}", blocks, len(self.running), len(self.waiting), flush=True)
        return result
