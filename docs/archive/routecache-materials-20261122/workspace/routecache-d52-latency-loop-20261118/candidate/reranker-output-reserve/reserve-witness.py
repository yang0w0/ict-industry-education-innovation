"""Validate the native RANK output reserve and its actual pinned buffer type."""

from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import re


MIB = 1024**2
STARTUP_BYTES = 1024**2
MAX_GROWTH_SLICE = 16 * MIB
NATIVE_BATCH = 512
SLOTS = 16
NATIVE_INTS = {"n_batch": NATIVE_BATCH, "n_ubatch": NATIVE_BATCH, "n_seq_max": SLOTS,
               "n_ctx_seq": 512, "n_ctx": 8192, "causal_attn": 0}
VOCAB = 250_002
EMBEDDING = 768
BYTES_PER_ROW = (VOCAB + EMBEDDING) * 4
STARTED = re.compile(rb"\bmain: server is listening on http://127\.0\.0\.1:18193[ \t]*\r?\n")
MARKER = re.compile(
    rb"\bllama_context: routecache_rerank_output_prealloc: requested=(\d+) rank=(\d+) enabled=(\d+) "
    rb"n_batch=(\d+) initial_rows=(\d+) requested_rows=(\d+) reserved_rows=(\d+) bytes=(\d+) "
    rb"buffer=([A-Za-z0-9_-]+)[ \t]*\r?$", re.MULTILINE)
INFO = re.compile(rb"\bllama_context:[ \t]+(\S+)[ \t]+output buffer size = +([0-9]+\.[0-9]{2}) MiB[ \t]*\r?$",
                  re.MULTILINE)
SLOT = re.compile(rb"\bslot +load_model: id +(\d+) \| task -1 \| new slot, n_ctx = (\d+)\b")
GROWTH = re.compile(rb"\boutput_reserve: reallocating output buffer from size (\d+\.\d{2}) MiB to (\d+\.\d{2}) MiB\b")
ALLOCATION_FAILURE = re.compile(rb"\boutput_reserve: failed to allocate output buffer of size (\d+\.\d{2}) MiB\b")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def only(pattern, data, label):
    rows = list(re.finditer(pattern, data))
    require(len(rows) == 1, f"Missing or ambiguous reranker startup witness: {label}")
    return rows[0]


def native_values(startup):
    native = {}
    for key, expected in NATIVE_INTS.items():
        pattern = rb"\bllama_context:[ \t]+" + key.encode() + rb"[ \t]*=[ \t]*(\d+)\b"
        value = int(only(pattern, startup, key)[1])
        require(value == expected, f"Reranker startup differs: {key}")
        native[key] = value
    require(only(rb"\bn_slots\s*=\s*(\d+)\b", startup, "n_slots")[1] == b"16"
            and sorted((int(slot), int(context)) for slot, context in SLOT.findall(startup)) ==
            [(slot, native["n_ctx_seq"]) for slot in range(SLOTS)],
            "Reranker must expose all sixteen original 512-token slots")
    offload = only(rb"\boffloaded\s+(\d+/\d+)\s+layers to GPU\b", startup, "offload")[1]
    pooling = only(rb"\bllama_init_from_model: model default pooling_type is \[-?\d+\], but \[(\d+)\] was specified\b",
                   startup, "pooling")[1]
    require(offload == b"13/13" and pooling == b"4", "Reranker must use the original GPU offload and RANK pooling")
    for key, expected in (("n_vocab", VOCAB), ("n_embd", EMBEDDING)):
        pattern = rb"\bprint_info:[ \t]+" + key.encode() + rb"[ \t]*=[ \t]*(\d+)\b"
        require(int(only(pattern, startup, key)[1]) == expected, f"Reranker model shape differs: {key}")
    return dict(native, n_slots=SLOTS, offload=offload.decode("ascii"), pooling="RANK", n_vocab=VOCAB, n_embd=EMBEDDING)


def check_startup(path, *, preallocate):
    """Prove the selected mode and measured native output allocation before pressure."""
    require(type(preallocate) is bool, "Output reserve arm requires explicit boolean mode")
    with Path(path).open("rb") as stream:
        data = stream.read(STARTUP_BYTES)
    ready = only(STARTED, data, "loopback listening")
    startup = data[:ready.end()]
    native = native_values(startup)
    marker = only(MARKER, startup, "reserve marker")
    info = only(INFO, startup, "output buffer")
    mode = int(preallocate)
    rows = NATIVE_BATCH if preallocate else SLOTS
    exact_bytes = BYTES_PER_ROW * rows
    numbers = tuple(map(int, marker.groups()[:-1]))
    require(numbers == (mode, 1, mode, NATIVE_BATCH, SLOTS, rows, rows, exact_bytes),
            "Output reserve mode or exact buffer capacity differs")
    require(marker[9] == info[1] == b"CUDA_Host" and marker.end() < info.start(),
            "Reranker output buffer must be the actual pinned CUDA_Host allocation")
    displayed = info[2].decode("ascii")
    require(abs(Decimal(displayed) - Decimal(exact_bytes) / MIB) <= Decimal("0.005"),
            "Rounded native output buffer size disagrees with exact byte capacity")
    require(not ALLOCATION_FAILURE.search(startup), "Output allocator reported a startup failure")
    return dict(**native, preallocate=preallocate, initial_rows=SLOTS, requested_rows=rows, reserved_rows=rows,
                output_buffer_type="CUDA_Host", output_buffer_bytes=exact_bytes, output_buffer_mib_reported=displayed,
                startup_bytes=len(startup), startup_sha256=sha256(startup).hexdigest())


def observe_growth(path, start, end):
    """Return allocator diagnostics actually present in a log window."""
    require(type(start) is int and type(end) is int and 0 <= start <= end and end - start <= MAX_GROWTH_SLICE,
            "Invalid allocator log cut")
    with Path(path).open("rb") as stream:
        if start:
            stream.seek(start - 1)
            require(stream.read(1) == b"\n", "Allocator log starts in a partial line")
        written = stream.read(end - start)
        require(len(written) == end - start and (not written or written.endswith(b"\n")),
                "Allocator log ends in a partial line")
    transitions = [(left.decode("ascii"), right.decode("ascii")) for left, right in GROWTH.findall(written)]
    require(all(Decimal(left) < Decimal(right) for left, right in transitions), "Invalid logged output buffer growth")
    return dict(start_offset=start, end_offset=end, sha256=sha256(written).hexdigest(),
                observed_growth_count=len(transitions),
                observed_growth_mib=[dict(before=left, after=right) for left, right in transitions],
                observed_allocation_failures_mib=[value.decode("ascii") for value in ALLOCATION_FAILURE.findall(written)],
                growth_telemetry_seen=bool(transitions))
