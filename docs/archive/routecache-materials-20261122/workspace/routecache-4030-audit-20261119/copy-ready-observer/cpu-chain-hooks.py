"""Private, bounded CPU trace hooks for the native vLLM request path."""

from functools import wraps
from importlib.machinery import PathFinder
import json
import sys
from weakref import WeakKeyDictionary


def _active(emit):
    try:
        return emit.active()
    except Exception:
        return False


def _record(emit, event, **fields):
    try:
        emit(event, **fields)
    except Exception:
        pass


def _batch_rows(scheduler, result):
    cached = result.scheduled_cached_reqs
    offsets = dict(zip(cached.req_ids, cached.num_computed_tokens, strict=True))
    offsets.update({r.req_id: r.num_computed_tokens for r in result.scheduled_new_reqs})
    prompt_rows = 0
    for request_id, width in result.num_scheduled_tokens.items():
        prompt = scheduler.requests[request_id].num_prompt_tokens
        prompt_rows += min(width, max(0, prompt - offsets[request_id]))
    return dict(prefill_rows=prompt_rows, decode_rows=result.total_num_scheduled_tokens - prompt_rows)


def _scheduler(cls, emit, stamp):
    add, schedule, finish = cls.add_request, cls.schedule, cls.finish_requests
    waiting = WeakKeyDictionary()

    @wraps(add)
    def add_observed(self, *args, **kwargs):
        result = add(self, *args, **kwargs)
        if _active(emit):
            try:
                request = args[0] if args else kwargs["request"]
                internal = request.request_id
                if isinstance(internal, str) and internal:
                    pending = waiting.setdefault(self, set())
                    if internal not in pending:
                        pending.add(internal)
                        _record(emit, "enqueue", internal=internal, at=stamp())
            except Exception:
                pass
        return result

    @wraps(schedule)
    def schedule_observed(self, *args, **kwargs):
        begin = stamp() if _active(emit) else None
        result = schedule(self, *args, **kwargs)
        try:
            pending = waiting.get(self)
            if pending:
                if not _active(emit):
                    pending.clear()
                else:
                    widths = result.num_scheduled_tokens
                    at = stamp()
                    admitted = [(internal, width) for internal, width in widths.items()
                                if internal in pending and width > 0]
                    if admitted:
                        timing = dict(batch=at, batch_end_at=at)
                        if begin is not None:
                            timing["batch_begin_at"] = begin
                        try:
                            timing.update(_batch_rows(self, result))
                        except (AttributeError, KeyError, TypeError, ValueError):
                            pass
                        for internal, width in admitted:
                            pending.remove(internal)
                            _record(emit, "schedule", internal=internal, at=at,
                                    request_tokens=width, batch_requests=len(widths),
                                    batch_tokens=result.total_num_scheduled_tokens, **timing)
        except Exception:
            pass
        return result

    @wraps(finish)
    def finish_observed(self, *args, **kwargs):
        result = finish(self, *args, **kwargs)
        try:
            pending = waiting.get(self)
            if pending:
                ids = args[0] if args else kwargs.get("request_ids")
                if isinstance(ids, str):
                    pending.discard(ids)
                elif isinstance(ids, (list, tuple, set, frozenset)):
                    pending.difference_update(ids)
                pending.intersection_update(self.requests)
        except Exception:
            pass
        return result

    cls.add_request = add_observed
    cls.schedule = schedule_observed
    cls.finish_requests = finish_observed


def _processor(cls, emit, stamp):
    update = cls._update_stats_from_output
    seen = WeakKeyDictionary()

    def first(state):
        if getattr(state, "_routecache_cpu_chain_first", False):
            return False
        try:
            state._routecache_cpu_chain_first = True
        except AttributeError:
            if seen.get(state):
                return False
            seen[state] = True
        return True

    @wraps(update)
    def update_observed(self, *args, **kwargs):
        observation = None
        if _active(emit):
            try:
                state = args[0] if args else kwargs["req_state"]
                output = args[1] if len(args) > 1 else kwargs.get("output", kwargs.get("engine_core_output"))
                if output.new_token_ids:
                    internal, external = output.request_id, state.external_req_id
                    if (isinstance(internal, str) and internal and isinstance(external, str) and external
                            and first(state)):
                        observation = dict(internal=internal, external=external, at=stamp())
            except Exception:
                pass
        result = update(self, *args, **kwargs)
        if observation is not None:
            _record(emit, "core_first", **observation)
        return result

    cls._update_stats_from_output = update_observed


def _sse_external(frame):
    payload = b"\n".join(line[5:].lstrip() for line in frame.split(b"\n") if line.startswith(b"data:"))
    if not payload or payload == b"[DONE]":
        return None
    try:
        event = json.loads(payload)
        external = event.get("id")
        for choice in event.get("choices", ()):
            content = choice.get("delta", {}).get("content")
            if isinstance(content, str) and content and isinstance(external, str) and external:
                return external
    except (AttributeError, ValueError, TypeError):
        pass
    return None


def _stream(cls, emit, stamp):
    stream = cls.stream_response

    @wraps(stream)
    async def stream_observed(self, send):
        if not _active(emit) or self.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "text/event-stream":
            return await stream(self, send)
        pending = b""
        complete = False

        async def send_observed(message):
            nonlocal pending, complete
            body = message.get("body") if message.get("type") == "http.response.body" else None
            at = None
            if not complete and body and _active(emit):
                try:
                    at = stamp()
                except Exception:
                    pass
            await send(message)
            if at is None:
                return
            try:
                if len(pending) + len(body) > 256 * 1024:
                    pending, complete = b"", True
                    return
                pending = (pending + bytes(body)).replace(b"\r\n", b"\n")
                while b"\n\n" in pending:
                    frame, _, pending = pending.partition(b"\n\n")
                    external = _sse_external(frame)
                    if external is not None:
                        pending, complete = b"", True
                        _record(emit, "sse_first", external=external, at=at)
                        break
            except Exception:
                pending, complete = b"", True

        return await stream(self, send_observed)

    cls.stream_response = stream_observed


class _Loader:
    def __init__(self, delegate, patch):
        self.delegate = delegate
        self.patch = patch

    def __getattr__(self, name):
        return getattr(self.delegate, name)

    def create_module(self, spec):
        return self.delegate.create_module(spec)

    def exec_module(self, module):
        self.delegate.exec_module(module)
        self.patch(module)


class _Finder:
    def __init__(self, patches):
        self.patches = patches

    def find_spec(self, fullname, path=None, target=None):
        if fullname not in self.patches:
            return None
        spec = PathFinder.find_spec(fullname, path, target)
        if spec is not None and spec.loader is not None:
            spec.loader = _Loader(spec.loader, self.patches.pop(fullname))
            if not self.patches:
                sys.meta_path.remove(self)
        return spec


def install(emit, stamp, extensions=None):
    """Install only in the private process bootstrap, before native imports."""
    patches = {
        "vllm.v1.core.sched.scheduler": lambda module: _scheduler(module.Scheduler, emit, stamp),
        "vllm.v1.engine.output_processor": lambda module: _processor(module.OutputProcessor, emit, stamp),
        "starlette.responses": lambda module: _stream(module.StreamingResponse, emit, stamp),
    }
    if extensions:
        for name, extension in extensions.items():
            original = patches.get(name)
            if original is None:
                patches[name] = extension
            else:
                def combined(module, original=original, extension=extension):
                    original(module)
                    extension(module)
                patches[name] = combined
    for name in tuple(patches):
        module = sys.modules.get(name)
        if module is not None:
            patches.pop(name)(module)
    if patches:
        sys.meta_path.insert(0, _Finder(patches))
