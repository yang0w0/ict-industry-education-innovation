"""Measure active KV allocations for the isolated C32 scan."""
import json
import os
import time

from vllm.v1.core.sched.async_scheduler import AsyncScheduler


class ScanScheduler(AsyncScheduler):
    def __init__(self, vllm_config, kv_cache_config, **kwargs):
        super().__init__(vllm_config=vllm_config, kv_cache_config=kv_cache_config, **kwargs)
        cache = vllm_config.cache_config
        print("C32_CONFIG", json.dumps({
            "port": int(os.environ["C32_TEST_PORT"]),
            "num_gpu_blocks": kv_cache_config.num_blocks,
            "kv_groups": [type(g.kv_cache_spec).__name__ for g in kv_cache_config.kv_cache_groups],
            "block_size": cache.block_size,
            "mamba_mode": cache.mamba_cache_mode,
            "apc": cache.enable_prefix_caching,
            "async_scheduling": vllm_config.scheduler_config.async_scheduling,
            "max_scheduled_tokens": self.max_num_scheduled_tokens,
            "max_num_seqs": self.max_num_running_reqs,
            "max_model_len": vllm_config.model_config.max_model_len,
        }), flush=True)

    def add_request(self, request):
        if "c32-prefix-reset-" in request.request_id:
            print("C32_PREFIX_RESET", request.request_id, self.reset_prefix_cache(), flush=True)
        return super().add_request(request)

    def schedule(self):
        output = super().schedule()
        if self.running or self.waiting:
            pool = self.kv_cache_manager.block_pool
            active = pool.num_gpu_blocks - 1 - pool.get_num_free_blocks()
            print("C32_ALLOC", time.monotonic_ns(), active,
                  len(self.running), len(self.waiting), output.total_num_scheduled_tokens, flush=True)
        return output
