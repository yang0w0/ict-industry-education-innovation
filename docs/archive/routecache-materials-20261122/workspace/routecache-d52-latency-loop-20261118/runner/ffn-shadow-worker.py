"""Private eager-only C64 mixed-batch FFN observation and bitwise shadow."""
import hashlib
from collections import defaultdict
import json
import math
import os
from pathlib import Path
import time

import torch
from vllm.v1.worker.gpu_worker import Worker

PREFIX_TOKENS = 118
MARLIN_ROW_TILE = 16
FRAMES_PER_ROLE = 2
LAYER_TYPES = ("linear_attention", "full_attention")


def read(path):
    return json.loads(path.read_bytes())


def emit(path, **record):
    try:
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, allow_nan=False) + "\n")
    except OSError:
        pass  # A private observer journal must not interrupt model output.


def bind_rows(runner, scheduler, widths):
    """Bind the post-reorder InputBatch rows to the prepared native layout."""
    rows = []
    ids = runner.input_batch.req_ids[:runner.input_batch.num_reqs]
    for index, (key, width) in enumerate(zip(ids, widths, strict=True)):
        width = int(width)
        assert scheduler.num_scheduled_tokens[key] == width
        assert int(runner.query_start_loc.np[index]) == len(rows)
        state = runner.requests[key]
        start = int(runner.input_batch.num_computed_tokens_cpu[index])
        prompt = state.prompt_token_ids
        plain = (prompt is not None and len(prompt) >= PREFIX_TOKENS and
                 not state.mm_features and state.prompt_embeds is None and state.lora_request is None)
        prefix = tuple(prompt[:PREFIX_TOKENS]) if plain else None
        draft = len(scheduler.scheduled_spec_decode_tokens.get(key, ()))
        assert 0 <= draft <= width
        for local in range(width):
            pos = start + local
            kind = "draft" if local >= width - draft else "prefill" if pos < state.num_prompt_tokens else "decode"
            possible = prefix if kind == "prefill" and 0 <= pos < PREFIX_TOKENS else None
            rows.append((key, pos, kind, possible))
    assert len(rows) == scheduler.total_num_scheduled_tokens
    assert int(runner.query_start_loc.np[len(ids)]) == len(rows)
    return rows


def proposal(x, rows, native_ids, native_positions):
    """Keep each independent row, and fold only exact matches with a proven leader."""
    first = {}
    compare = []
    for index, (request, pos, _, prefix) in enumerate(rows):
        if prefix is None:
            continue
        key = (prefix, pos)
        leader, owner = first.setdefault(key, (index, request))
        if owner != request:
            compare.append((index, leader, pos, prefix[pos]))
    if not compare:
        return None, dict(compared=0, byte_equal=0, metadata_mismatch=0)
    device = x.device
    candidates, leaders, expected_pos, expected_ids = [
        torch.tensor(v, dtype=torch.long, device=device) for v in zip(*compare, strict=True)
    ]
    pos = native_positions.reshape(-1, native_positions.shape[-1])
    good = ((pos.index_select(-1, candidates) == expected_pos).all(dim=0) &
            (pos.index_select(-1, leaders) == expected_pos).all(dim=0) &
            (native_ids.index_select(0, candidates) == expected_ids) &
            (native_ids.index_select(0, leaders) == expected_ids))
    dst = x.index_select(0, candidates).contiguous().view(torch.uint8)
    src = x.index_select(0, leaders).contiguous().view(torch.uint8)
    matches = (good & (dst == src).all(dim=1)).tolist()
    stats = dict(compared=len(compare), byte_equal=sum(matches), metadata_mismatch=int((~good).sum().item()))
    by_row = {row[0]: row[1] for row, match in zip(compare, matches, strict=True) if match}
    if not by_row:
        return None, stats
    representative = [i for i in range(x.shape[0]) if i not in by_row]
    index = {source: rank for rank, source in enumerate(representative)}
    order = [index[by_row.get(i, i)] for i in range(x.shape[0])]
    return (representative, order), stats


def mlp(module, raw):
    activated, _ = module.gate_up_proj(raw)
    result, _ = module.down_proj(module.act_fn(activated))
    return result


def cuda_time(thunk):
    start = torch.cuda.Event(enable_timing=True)
    end = torch.cuda.Event(enable_timing=True)
    wall = time.perf_counter_ns()
    start.record()
    result = thunk()
    end.record()
    end.synchronize()
    return result, start.elapsed_time(end), (time.perf_counter_ns() - wall) / 1e6


def shadow(module, x, output, rows, native_ids, positions):
    m = int(x.shape[0])
    assert x.ndim == 2 and x.is_cuda and x.dtype in (torch.float16, torch.bfloat16)
    assert len(rows) <= m <= 8192 and native_ids.ndim == 1 and len(native_ids) == m
    assert positions.ndim in (1, 2) and positions.shape[-1] == m
    assert isinstance(output, torch.Tensor) and output.shape == x.shape
    def compact():
        selected, stat = proposal(x, rows, native_ids, positions)
        rep = len(selected[0]) if selected else m
        padded = math.ceil(rep / MARLIN_ROW_TILE) * MARLIN_ROW_TILE
        stat.update(M_original=m, live_rows=len(rows), native_padding_rows=m-len(rows),
                    M_distinct=rep, M_padded_16=padded)
        if selected is None or padded >= m:
            return None, stat
        rep_indices, order = selected
        gathered = x.index_select(0, torch.tensor(rep_indices, device=x.device))
        if pad := padded - rep:
            gathered = torch.cat((gathered, x.new_zeros((pad, x.shape[1]))), dim=0)
        projected = mlp(module, gathered)
        restored = projected.index_select(0, torch.tensor(order, device=x.device))
        return restored, stat
    (restored, report), reduced_ms, reduced_wall = cuda_time(compact)
    if restored is None:
        return dict(status="SIZE_NOT_REDUCED", **report)
    original, baseline_ms, baseline_wall = cuda_time(lambda: mlp(module, x))
    same_native = torch.equal(original.contiguous().view(torch.uint8), output.contiguous().view(torch.uint8))
    same_compact = torch.equal(restored.contiguous().view(torch.uint8), output.contiguous().view(torch.uint8))
    quicker = reduced_ms < baseline_ms and reduced_wall < baseline_wall
    return dict(status="OBSERVED_EAGER_ONLY" if same_native and same_compact and quicker else "REJECTED",
                same_native_bytes=same_native, same_compact_bytes=same_compact, baseline_cuda_ms=baseline_ms,
                full_shadow_cuda_ms=reduced_ms, baseline_wall_ms=baseline_wall, full_shadow_wall_ms=reduced_wall, **report)


def native_input_ids(runner, kwargs, rows):
    ids = kwargs.get("input_ids")
    if ids is not None:
        return ids, "forward_input_ids"
    embeds = kwargs.get("inputs_embeds")
    # The pinned multimodal preprocessing derives text-only embeddings from this exact prepared token slice.
    if (not runner.supports_mm_inputs or embeds is None or
            runner.inputs_embeds.gpu.data_ptr() != embeds.data_ptr()):
        return None, None
    active = {r[0] for r in rows}
    if any(runner.requests[key].mm_features or runner.requests[key].prompt_embeds is not None for key in active):
        return None, None
    return runner.input_ids.gpu[:embeds.shape[0]], "prepared_text_embedding_input_ids"


def attach(runner, root, journal):
    assert runner.model_config.enforce_eager and not runner.parallel_config.enable_dbo
    layers = {}
    for name, module in runner.get_model().named_modules():
        cls = module.__class__
        if cls.__name__ == "Qwen3_5DecoderLayer" and cls.__module__.endswith(".qwen3_5"):
            kind = module.layer_type
            mlp_cls = module.mlp.__class__
            if kind in LAYER_TYPES and mlp_cls.__name__ == "Qwen2MoeMLP" and mlp_cls.__module__.endswith(".qwen2_moe"):
                layers.setdefault(kind, (name, module.mlp))
    assert set(layers) == set(LAYER_TYPES)
    prepare, forward = runner._prepare_inputs, runner._model_forward
    frame = None
    pending = None
    counted = {"D": 0, "G": 0}

    def prepare_observed(scheduler_output, num_scheduled_tokens):
        nonlocal pending
        result = prepare(scheduler_output, num_scheduled_tokens)
        pending = None
        try:
            phase = read(root / "campaign-status.json")
            role = phase.get("role")
            if role in counted and phase["stage"] == "MEASURING" and phase.get("concurrency") == 64 and counted[role] < FRAMES_PER_ROLE:
                rows = bind_rows(runner, scheduler_output, num_scheduled_tokens)
                kinds = {r[2] for r in rows}
                if "prefill" in kinds and kinds & {"decode", "draft"}:
                    pending = (role, phase["folder"], rows)
        except FileNotFoundError:
            pass
        except Exception as error:
            emit(journal, event="BIND_REJECTED", error=type(error).__name__, pid=os.getpid())
        return result

    def forward_observed(**kwargs):
        nonlocal frame, pending
        if pending is None:
            return forward(**kwargs)
        role, label, rows = pending
        pending = None
        try:
            if (kwargs.get("positions") is not None and kwargs.get("intermediate_tensors") is None and
                    not torch.cuda.is_current_stream_capturing()):
                ids, source = native_input_ids(runner, kwargs, rows)
                if ids is not None:
                    counted[role] += 1
                    frame = (role, label, counted[role], rows, ids, kwargs["positions"], source)
        except Exception as error:
            emit(journal, event="FORWARD_BINDING_REJECTED", error=type(error).__name__, pid=os.getpid())
        try:
            return forward(**kwargs)
        finally:
            frame = None

    def hook(kind, name):
        def observe(module, args, output):
            if frame is None:
                return
            role, label, number, rows, ids, positions, source = frame
            try:
                assert len(args) == 1
                report = shadow(module, args[0], output, rows, ids, positions)
            except Exception as error:
                report = dict(status="SHADOW_REJECTED", error=type(error).__name__)
            positions_by_request = defaultdict(list)
            for request, pos, _, prefix in rows:
                if prefix is not None:
                    positions_by_request[request].append(pos)
            ranges = [{"request_sha256": hashlib.sha256(r.encode()).hexdigest(),
                       "first": min(pos), "last": max(pos), "count": len(pos)}
                      for r, pos in positions_by_request.items()]
            emit(journal, event="FRAME", pid=os.getpid(), role=role, window=label, frame=number,
                 layer_kind=kind, layer=name, input_binding=source, eligible_prefill_position_ranges=ranges,
                 prefill_rows=sum(r[2] == "prefill" for r in rows),
                 decode_rows=sum(r[2] == "decode" for r in rows), draft_rows=sum(r[2] == "draft" for r in rows), **report)
        return observe

    for kind, (name, module) in layers.items():
        module.register_forward_hook(hook(kind, name))
    runner._prepare_inputs = prepare_observed
    runner._model_forward = forward_observed
    emit(journal, event="ATTACHED_EAGER", pid=os.getpid(), layers={kind: name for kind,(name,_) in layers.items()},
         scope="Native target eager forward only. Original output continues. Candidate rows remain in D52 memory.")


class ProbeWorker(Worker):
    def load_model(self, *, load_dummy_weights=False):
        super().load_model(load_dummy_weights=load_dummy_weights)
        root = Path(os.environ["ROUTECACHE_FFN_SHADOW_ROOT"])
        port = os.environ["ROUTECACHE_FFN_SHADOW_PORT"]
        if not load_dummy_weights and port in {"19011", "19012", "19013", "19014"}:
            journal = root / f"ffn-shadow-{port}.jsonl"
            try:
                attach(self.model_runner, root, journal)
            except Exception as error:
                emit(journal, event="ATTACH_REJECTED", pid=os.getpid(), error=type(error).__name__)
