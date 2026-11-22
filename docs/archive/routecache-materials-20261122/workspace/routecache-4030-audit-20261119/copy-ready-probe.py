"""Observe the old UniProc output without changing the batch queue or waiting on CUDA."""

from dataclasses import dataclass, field
from functools import wraps
from hashlib import file_digest
from pathlib import Path
from threading import local


EVENT = "step_copy_ready"
PHASES = ("entry", "execute_in", "execute_out", "sample_in", "sample_out", "result_in")
NUMERIC = {f"{phase}_{suffix}" for phase in PHASES for suffix in ("begin", "end", "ready")} | {
    "next_tokens", "result_call_at", "result_return_at", "result_succeeded", "eligible_requests", "probe_budget",
}


@dataclass(slots=True)
class Episode:
    future: object
    executor: object
    phase: tuple
    fields: dict = field(default_factory=dict)


class CopyReadyProbe:
    def __init__(self, trace, budget, pins):
        self.trace = trace
        self.budget = budget
        self.pins = pins
        self.context = local()
        self.phase = None
        self.used = 0

    def verify(self, module):
        key = module.__name__.replace(".", "/") + ".py"
        with Path(module.__file__).open("rb") as f:
            actual = file_digest(f, "sha256").hexdigest()
        if self.pins.get(key) != actual:
            raise ValueError(f"Copy readiness probe source pin mismatch: {key}")

    def snapshot(self, episode, phase):
        begin = self.trace.stamp()
        ready = -1
        try:
            event = episode.future.async_output.async_copy_ready_event
            result = event.query()
            if type(result) is bool:
                ready = int(result)
        except Exception:
            pass
        episode.fields.update({f"{phase}_begin": begin, f"{phase}_end": self.trace.stamp(), f"{phase}_ready": ready})

    def begin(self, core, running):
        cfg = core.vllm_config
        parallel = cfg.parallel_config
        if (not core.async_scheduling or core.batch_queue_size != 2 or len(core.batch_queue) != 1
                or parallel.distributed_executor_backend != "uni" or parallel.data_parallel_size != 1
                or cfg.ec_transfer_config is not None or core.scheduler.get_kv_connector() is not None
                or core.is_pooling_model or not self.trace.active()):
            return None
        future, output, _ = core.batch_queue[-1]
        if output.has_structured_output_requests:
            return None
        phase = self.trace.emit.role, self.trace.emit.until
        with self.trace.lock:
            step = self.trace.submitted.get(id(output))
            if step is None or step.output is not output or step.owner is not core.scheduler:
                return None
            if phase != self.phase:
                self.phase, self.used = phase, 0
            if self.used >= self.budget:
                return None
            eligible = sum(1 for key in step.tracked if (r := core.scheduler.requests.get(key)) is not None
                           and r.status == running and r.num_output_tokens == 0 and r.num_output_placeholders > 0
                           and not r.is_prefill_chunk and r.async_tokens_to_discard == 0)
            if not eligible:
                return None
            self.used += 1
        episode = Episode(future, core.model_executor, phase,
                          dict(step=step.number, eligible_requests=eligible, probe_budget=self.budget))
        self.snapshot(episode, "entry")
        return episode

    def install_core(self, module):
        self.verify(module)
        cls = module.EngineCore
        step = cls.step_with_batch_queue

        @wraps(step)
        def observed(core, *args, **kwargs):
            outer = getattr(self.context, "episode", None)
            try:
                current = self.begin(core, module.RequestStatus.RUNNING)
            except Exception:
                current = None
            self.context.episode = current
            try:
                return step(core, *args, **kwargs)
            finally:
                self.context.episode = outer
                if current is not None and current.phase == (self.trace.emit.role, self.trace.emit.until):
                    try:
                        self.trace.record(EVENT, at=self.trace.stamp(), **current.fields)
                    except Exception:
                        pass

        cls.step_with_batch_queue = observed

    def bracket(self, original, phase):
        @wraps(original)
        def observed(executor, *args, **kwargs):
            episode = getattr(self.context, "episode", None)
            if episode is None or episode.executor is not executor or "result_call_at" in episode.fields:
                return original(executor, *args, **kwargs)
            if phase == "execute":
                output = args[0] if args else kwargs.get("scheduler_output")
                tokens = getattr(output, "total_num_scheduled_tokens", None)
                if type(tokens) is int:
                    episode.fields["next_tokens"] = tokens
            self.snapshot(episode, f"{phase}_in")
            try:
                return original(executor, *args, **kwargs)
            finally:
                self.snapshot(episode, f"{phase}_out")

        return observed

    def install_executor(self, module):
        self.verify(module)
        cls = module.UniProcExecutor
        cls.execute_model = self.bracket(cls.execute_model, "execute")
        cls.sample_tokens = self.bracket(cls.sample_tokens, "sample")
        future = module.AsyncOutputFuture
        result = future.result

        @wraps(result)
        def observed(instance, *args, **kwargs):
            episode = getattr(self.context, "episode", None)
            if episode is None or episode.future is not instance or "result_call_at" in episode.fields:
                return result(instance, *args, **kwargs)
            self.snapshot(episode, "result_in")
            episode.fields["result_call_at"] = self.trace.stamp()
            try:
                value = result(instance, *args, **kwargs)
            except BaseException:
                episode.fields["result_succeeded"] = 0
                raise
            else:
                episode.fields["result_succeeded"] = 1
                return value
            finally:
                episode.fields["result_return_at"] = self.trace.stamp()

        future.result = observed
