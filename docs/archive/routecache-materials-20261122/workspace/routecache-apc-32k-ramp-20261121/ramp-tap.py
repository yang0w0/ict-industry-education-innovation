"""Read-only scheduler observations for the GPU4 capacity ramp."""
import json
from math import ceil

from vllm.v1.core.sched.async_scheduler import AsyncScheduler


PREFIX = "routecache-32kramp-"


def emit(event, data):
    print(event, json.dumps(data, separators=(",", ":")), flush=True)


def stage(request_id):
    marker = request_id.find(PREFIX)
    return request_id[marker + len(PREFIX):].split("-", 1)[0] if marker >= 0 else None


class RampScheduler(AsyncScheduler):
    def __init__(self, vllm_config, kv_cache_config, **kwargs):
        super().__init__(vllm_config=vllm_config, kv_cache_config=kv_cache_config, **kwargs)
        self.group_sizes = [g.kv_cache_spec.block_size for g in kv_cache_config.kv_cache_groups]
        self.group_types = [type(g.kv_cache_spec).__name__ for g in kv_cache_config.kv_cache_groups]
        self.attention_groups = [i for i, name in enumerate(self.group_types)
                                 if name == "FullAttentionSpec"]
        cache = vllm_config.cache_config
        assert len(self.attention_groups) == 1 and self.group_types.count("MambaSpec") == 3
        budget = vllm_config.scheduler_config
        emit("RAMP_CONFIG", {
            "num_gpu_blocks": kv_cache_config.num_blocks,
            "groups": self.group_types,
            "group_block_sizes": self.group_sizes,
            "block_size": cache.block_size,
            "mamba_mode": cache.mamba_cache_mode,
            "apc": cache.enable_prefix_caching,
            "async": budget.async_scheduling,
            "max_num_batched_tokens": budget.max_num_batched_tokens,
            "max_num_scheduled_tokens_effective": self.max_num_scheduled_tokens,
            "max_num_seqs": self.max_num_running_reqs,
            "max_model_len": vllm_config.model_config.max_model_len,
        })

    def _preempt_request(self, request, timestamp):
        super()._preempt_request(request, timestamp)
        label = stage(request.request_id)
        if label:
            emit("RAMP_PREEMPT", {"stage": label, "id": request.request_id,
                                  "count": request.num_preemptions})

    def schedule(self):
        output = super().schedule()
        active = [request for request in self.running if stage(request.request_id)]
        if not active:
            return output
        manager = self.kv_cache_manager
        pool = manager.block_pool
        null = pool.null_block.block_id
        groups = [set() for _ in self.group_types]
        full_prompt = 0
        attention = self.attention_groups[0]
        for request in active:
            blocks = [
                {b.block_id for b in group if b.block_id != null}
                for group in manager.get_blocks(request.request_id).blocks
            ]
            for tracked, allocated in zip(groups, blocks, strict=True):
                tracked.update(allocated)
            threshold = ceil(request.num_prompt_tokens / self.group_sizes[attention])
            full_prompt += len(blocks[attention]) >= threshold
        total = pool.num_gpu_blocks - 1 - pool.get_num_free_blocks()
        emit("RAMP_STEP", {
            "stage": stage(active[0].request_id),
            "physical_live": total, "attention_live": len(groups[attention]),
            "mamba_live": len(set().union(*(blocks for i, blocks in enumerate(groups)
                                           if i != attention))),
            "tracked_union": len(set().union(*groups)),
            "running": len(active), "waiting": len(self.waiting),
            "full_prompt_allocated": full_prompt,
            "scheduled_tokens": output.total_num_scheduled_tokens,
        })
        return output
