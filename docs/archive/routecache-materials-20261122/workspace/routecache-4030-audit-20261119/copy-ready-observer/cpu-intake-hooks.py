"""Record the native HTTP body receive and engine-client submission boundaries."""

from contextlib import aclosing
from functools import wraps

from cpu_chain_hooks import _active, _record


def _request(cls, emit, stamp):
    stream = cls.stream

    @wraps(stream)
    async def observed(self):
        external = None
        if (_active(emit) and self.scope.get("path") == "/v1/chat/completions"
                and not hasattr(self, "_body") and not self._stream_consumed):
            header = self.headers.get("x-request-id")
            if isinstance(header, str) and header:
                external = "chatcmpl-" + header
        async with aclosing(stream(self)) as incoming:
            async for chunk in incoming:
                if external and self._stream_consumed:
                    _record(emit, "http_body", external=external, at=stamp())
                    external = None
                yield chunk

    cls.stream = observed


def _handoff(cls, emit, stamp):
    send = cls.add_request_async

    @wraps(send)
    async def observed(self, request):
        at = stamp() if _active(emit) else None
        result = await send(self, request)
        if at is not None:
            internal = getattr(request, "request_id", None)
            external = getattr(request, "external_req_id", None)
            if isinstance(internal, str) and internal and isinstance(external, str) and external:
                _record(emit, "engine_handoff", internal=internal, external=external, at=at)
        return result

    cls.add_request_async = observed


def _terminal(cls, emit, stamp):
    update = cls._update_stats_from_output

    @wraps(update)
    def observed(self, req_state, engine_core_output, *args, **kwargs):
        event = None
        if _active(emit):
            try:
                output = engine_core_output
                at = stamp()
                if output.new_token_ids:
                    req_state._routecache_last_accepted_at = at
                if output.finish_reason is not None:
                    event = dict(internal=output.request_id, external=req_state.external_req_id,
                                 at=at, last_core_at=getattr(req_state, "_routecache_last_accepted_at", None))
            except (AttributeError, TypeError):
                pass
        result = update(self, req_state, engine_core_output, *args, **kwargs)
        if event is not None:
            _record(emit, "engine_terminal", **event)
        return result

    cls._update_stats_from_output = observed


def patches(emit, stamp):
    return {
        "starlette.requests": lambda module: _request(module.Request, emit, stamp),
        "vllm.v1.engine.core_client": lambda module: _handoff(module.AsyncMPClient, emit, stamp),
        "vllm.v1.engine.output_processor": lambda module: _terminal(module.OutputProcessor, emit, stamp),
    }
