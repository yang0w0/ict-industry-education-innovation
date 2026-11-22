"""Passive batch markers for the isolated vLLM 0.19.1 single-GPU probe."""

import json
import os
import time

import torch
from vllm.v1.core.sched.async_scheduler import AsyncScheduler
from vllm.v1.core.sched.scheduler import Scheduler
from vllm.v1.engine import EngineCoreEventType
from vllm.v1.worker.gpu_worker import Worker


PREFIX = "chatcmpl-routecache-deadline-probe-"
MEASURED_PREFIX = PREFIX + "sample_"
IN_FLIGHT = {}
STATIC_ANCHOR = None
TRACE = None


def emit(row):
    global TRACE
    if TRACE is None:
        TRACE = open(os.environ["ROUTECACHE_BATCH_CLOCK"], "x", buffering=1)
    TRACE.write(json.dumps(row, separators=(",", ":")) + "\n")


def is_prompt_batch(output):
    return any(req.req_id.startswith(MEASURED_PREFIX) for req in output.scheduled_new_reqs)


class ClockSchedulerMixin:
    def update_from_output(self, scheduler_output, model_runner_output):
        outputs = super().update_from_output(scheduler_output, model_runner_output)
        marker = IN_FLIGHT.pop(id(scheduler_output), None)
        if marker is None:
            return outputs

        enqueued, forward_start, forward_end = marker.events
        if not marker.forward_seen or not forward_end.query() or STATIC_ANCHOR is None:
            raise RuntimeError("Incomplete asynchronous GPU batch markers")
        new = {req.req_id for req in scheduler_output.scheduled_new_reqs}
        requests = []
        for packet in outputs.values():
            for result in packet.outputs:
                if result.request_id not in new or not result.new_token_ids:
                    continue
                scheduled = next(
                    event.timestamp for event in result.events
                    if event.type == EngineCoreEventType.SCHEDULED
                )
                requests.append({
                    "internal_id": result.request_id,
                    "scheduled_ns": round(scheduled * 1e9),
                    "engine_token_ns": round(packet.timestamp * 1e9),
                })
        tokens = scheduler_output.num_scheduled_tokens
        emit({
            "batch": marker.worker_entry_ns,
            "worker_entry_ns": marker.worker_entry_ns,
            "entry_gpu_ms": STATIC_ANCHOR.elapsed_time(enqueued),
            "forward_start_gpu_ms": STATIC_ANCHOR.elapsed_time(forward_start),
            "forward_end_gpu_ms": STATIC_ANCHOR.elapsed_time(forward_end),
            "forward_elapsed_gpu_ms": forward_start.elapsed_time(forward_end),
            "prefill_requests": len(new),
            "prefill_tokens": sum(tokens[request] for request in new),
            "decode_requests": len(tokens) - len(new),
            "batch_tokens": scheduler_output.total_num_scheduled_tokens,
            "requests": requests,
        })
        return outputs


class ClockAsyncScheduler(ClockSchedulerMixin, AsyncScheduler):
    pass


class ClockSyncScheduler(ClockSchedulerMixin, Scheduler):
    pass


def clock_scheduler(vllm_config, **kwargs):
    cls = ClockAsyncScheduler if vllm_config.scheduler_config.async_scheduling else ClockSyncScheduler
    return cls(vllm_config=vllm_config, **kwargs)


class BatchMarker:
    def __init__(self, events):
        self.worker_entry_ns = time.monotonic_ns()
        self.events = events
        self.forward_seen = False


class ClockWorker(Worker):
    def init_device(self):
        super().init_device()
        self.clock_marker = None
        self.clock_slots = []
        forward = self.model_runner._model_forward

        def measured_forward(*args, **kwargs):
            marker = self.clock_marker
            if marker is None:
                return forward(*args, **kwargs)
            _, start, end = marker.events
            start.record()
            output = forward(*args, **kwargs)
            end.record()
            marker.forward_seen = True
            return output

        self.model_runner._model_forward = measured_forward

    def calibrate(self, phase):
        global STATIC_ANCHOR
        points = []
        for _ in range(5):
            event = torch.cuda.Event(enable_timing=True)
            lo = time.monotonic_ns()
            event.record()
            event.synchronize()
            hi = time.monotonic_ns()
            points.append((hi - lo, lo, hi, event))
        _, lo, hi, event = min(points, key=lambda point: point[0])
        if phase == "anchor_start":
            STATIC_ANCHOR = event
            self.clock_slots = [
                tuple(torch.cuda.Event(enable_timing=True) for _ in range(3))
                for _ in range(3)
            ]
            for slot in self.clock_slots:
                for marker in slot:
                    marker.record()
            self.clock_slots[-1][-1].synchronize()
        emit({
            "anchor": phase,
            "cpu_lo_ns": lo,
            "cpu_hi_ns": hi,
            "gpu_ms": 0.0 if phase == "anchor_start" else STATIC_ANCHOR.elapsed_time(event),
        })

    def execute_model(self, scheduler_output):
        for req in scheduler_output.scheduled_new_reqs:
            if req.req_id.startswith(PREFIX + "anchor_"):
                self.calibrate(req.req_id[len(PREFIX):].split("-", 1)[0])

        if not is_prompt_batch(scheduler_output):
            return super().execute_model(scheduler_output)

        used_slots = {id(marker.events) for marker in IN_FLIGHT.values()}
        slot = next(events for events in self.clock_slots if id(events) not in used_slots)
        marker = BatchMarker(slot)
        slot[0].record()
        self.clock_marker = marker
        IN_FLIGHT[id(scheduler_output)] = marker
        try:
            return super().execute_model(scheduler_output)
        finally:
            self.clock_marker = None
