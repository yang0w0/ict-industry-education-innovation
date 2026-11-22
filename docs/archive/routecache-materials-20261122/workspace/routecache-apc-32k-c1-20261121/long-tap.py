"""Record physical KV allocations for the measured long request."""
import json

from vllm.v1.core.sched.async_scheduler import AsyncScheduler


class LongScheduler(AsyncScheduler):
    def __init__(self, vllm_config, kv_cache_config, **kwargs):
        super().__init__(vllm_config=vllm_config, kv_cache_config=kv_cache_config, **kwargs)
        cache = vllm_config.cache_config
        configuration = {
            "pool_blocks": kv_cache_config.num_blocks,
            "kv_groups": [type(group.kv_cache_spec).__name__
                          for group in kv_cache_config.kv_cache_groups],
            "block_size": cache.block_size,
            "mamba_cache_mode": cache.mamba_cache_mode,
            "apc": cache.enable_prefix_caching,
            "async_scheduling": vllm_config.scheduler_config.async_scheduling,
            "max_model_len": vllm_config.model_config.max_model_len,
        }
        print("LONG_KV_CONFIG", json.dumps(configuration), flush=True)

    def schedule(self):
        output = super().schedule()
        for request_id, token_count in output.num_scheduled_tokens.items():
            if "routecache-32kc1-measured-" not in request_id:
                continue
            manager = self.kv_cache_manager
            pool = manager.block_pool
            by_group = [
                {block.block_id for block in group if block.block_id != pool.null_block.block_id}
                for group in manager.get_blocks(request_id).blocks
            ]
            row = {
                "id": request_id,
                "scheduled_tokens": token_count,
                "in_use": pool.num_gpu_blocks - 1 - pool.get_num_free_blocks(),
                "request_blocks": len(set().union(*by_group)),
                "group_blocks": [len(group) for group in by_group],
            }
            print("LONG_KV_STEP", json.dumps(row), flush=True)
        return output
