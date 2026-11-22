"""Generate the independent TS1 collector from the reviewed 192 MiB source."""

import argparse
from hashlib import sha256
from pathlib import Path


HERE = Path(__file__).resolve().parent
BASE_SHA256 = {
    "cupti_trace.cpp": "c0ad64be7726e0f14e4501f92fa99efd61cc0ab4c5a187386ced000904003cb1",
    "cupti_llama_cpu.inc": "5ca8734d5592ba24f5eb6bb111c852e2287a8735ce954e12f9e208b8fe37104e",
    "build.sh": "7358ac1e114b0f69e48b4361dfda05e4e402da579d8eadb36f3c0042bfa426b5",
}
HOST_ABI_SHA256 = {
    "src/llama-model.h": "351ed7b8dec041f2dba39a964ad7fda420e65eff11b0e78884361501f7930d2f",
    "src/llama-graph.h": "3550e4b3c5e4c25ec1098e9b4f764db8e95f4044c0e1544886869ba67134257c",
    "include/llama.h": "f899b22227ac56c53fc4b0fadd16e54356d3faa034a7219aabaca2166ee5a465",
    "ggml/include/ggml-backend.h": "3774c77515070f40f7dfb0aefdcb36f940537730e5891431dfeea338723923d5",
    "ggml/include/ggml.h": "af1167867c448d27814d437718f9046970e852f5d6cde7652a792bf07e8e769c",
}


def replace(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"TS1 source anchor changed: {before}")
    return source.replace(before, after, 1)


def patch_activity(source):
    source = replace(source, "#include <mutex>", "#include <mutex>\n#include <condition_variable>")
    source = replace(source, "struct Trace {", '#include "cupti_ts1_activity.inc"\n\nstruct Trace {')
    source = replace(source, "    bool ts1_requested = false;", "    bool ts1_requested = false;\n    Ts1Activity ts1_activity;")
    source = replace(source, "    const size_t limit = footer ? trace->file_limit : trace->file_limit - kRowSize;",
                     "    const size_t headroom = trace->ts1_requested ? kTs1FooterReserve : kRowSize;\n"
                     "    const size_t limit = footer ? trace->file_limit : trace->file_limit - headroom;")
    source = replace(source, "        if (n <= 0) {\n            trace->error = true;",
                     "        if (n <= 0) {\n            if (trace->ts1_requested) ++trace->ts1_activity.write_errors;\n"
                     "            trace->error = true;")
    source = replace(source, "    char row[kRowSize];\n    va_list args;",
                     "    char row[kTs1FooterReserve];\n    const size_t limit = footer && trace->ts1_requested ? sizeof(row) : kRowSize;\n"
                     "    va_list args;")
    source = replace(source, "vsnprintf(row, sizeof(row), format, args)", "vsnprintf(row, limit, format, args)")
    source = replace(source, "    if (length < 0 || static_cast<size_t>(length) >= sizeof(row)) {",
                     "    if (length < 0 || static_cast<size_t>(length) >= limit) {\n"
                     "        if (trace->ts1_requested) ++trace->ts1_activity.format_errors;")
    source = replace(source, "    } else if (n >= 0 || errno != EAGAIN) {\n        trace->error = true;",
                     "    } else if (n >= 0 || errno != EAGAIN) {\n"
                     "        if (trace->ts1_requested) ++trace->ts1_activity.clock_guard_errors;\n        trace->error = true;")
    source = replace(source, "    if (status != CUPTI_SUCCESS || !before || !wall || cupti < before || cupti > after) {",
                     "    if (status != CUPTI_SUCCESS || !before || !wall || cupti < before || cupti > after) {\n"
                     "        if (trace->ts1_requested) ++trace->ts1_activity.clock_sample_errors;")
    source = replace(source, "    *max_records = 0;\n    if (trace->buffers.fetch_add(1)",
                     """    *max_records = 0;
    if (trace->ts1_requested) {
        const auto& pool = trace->ts1_activity.pool;
        if (pool) *buffer = pool->request();
        if (*buffer) *size = kBufferSize;
        else trace->error = true;
        return;
    }
    if (trace->buffers.fetch_add(1)""")
    source = replace(source, "        trace->dropped += dropped;\n    } else {\n        trace->error = true;",
                     "        trace->dropped += dropped;\n    } else {\n"
                     "        if (trace->ts1_requested) ++trace->ts1_activity.drop_query_errors;\n        trace->error = true;")
    source = replace(source, "uint8_t* buffer, size_t, size_t valid) {\n    const CpuTime cpu{trace->callback_cpu};",
                     """uint8_t* buffer, size_t size, size_t valid) {
    const CpuTime cpu{trace->callback_cpu};
    unsigned slot = 0;
    if (trace->ts1_requested) {
        const auto& pool = trace->ts1_activity.pool;
        if (!pool || !pool->begin_completion(buffer, slot)) {
            ++trace->ts1_activity.host_bad_complete;
            trace->error = true;
            return;
        }
        if (size != kBufferSize || valid > size) {
            ++trace->ts1_activity.host_bad_complete;
            trace->error = true;
            valid = 0;
        }
    }""")
    source = replace(source, "        if (status != CUPTI_SUCCESS || !activity) {",
                     "        if (status != CUPTI_SUCCESS || !activity) {\n"
                     "            if (trace->ts1_requested) ++trace->ts1_activity.record_read_errors;")
    source = replace(source, "        if (activity->kind != CUPTI_ACTIVITY_KIND_CONCURRENT_KERNEL) {",
                     "        if (activity->kind != CUPTI_ACTIVITY_KIND_CONCURRENT_KERNEL) {\n"
                     "            if (trace->ts1_requested) ++trace->ts1_activity.unexpected_activity;")
    source = replace(source, "        if (kernel.start == CUPTI_TIMESTAMP_UNKNOWN || kernel.end <= kernel.start) {",
                     "        if (kernel.start == CUPTI_TIMESTAMP_UNKNOWN || kernel.end <= kernel.start) {\n"
                     "            if (trace->ts1_requested) ++trace->ts1_activity.kernel_bad_timestamp;")
    source = replace(source, "    sample_dropped();\n    if (buffer) {",
                     "    sample_dropped();\n    if (trace->ts1_requested) {\n"
                     "        trace->ts1_activity.pool->finish_completion(slot);\n    } else if (buffer) {")
    source = replace(source, "    stop_ts1();\n#ifdef ROUTECACHE_LLAMA_CPU",
                     "    if (trace->ts1_requested) trace->ts1_activity.join_flusher();\n"
                     "    stop_ts1();\n#ifdef ROUTECACHE_LLAMA_CPU")
    source = replace(source, "        if (trace->enabled && cuptiActivityDisable(CUPTI_ACTIVITY_KIND_CONCURRENT_KERNEL) != CUPTI_SUCCESS) {",
                     "        if (trace->enabled && cuptiActivityDisable(CUPTI_ACTIVITY_KIND_CONCURRENT_KERNEL) != CUPTI_SUCCESS) {\n"
                     "            if (trace->ts1_requested) ++trace->ts1_activity.lifecycle_errors;")
    source = replace(source, "    const bool callbacks_ready = timestamp_ready &&",
                     "    if (trace->ts1_requested && timestamp_ready) trace->ts1_activity.prepare();\n"
                     "    const bool callbacks_ready = timestamp_ready && (!trace->ts1_requested || trace->ts1_activity.pool) &&")
    source = replace(source, "        cuptiActivityEnable(CUPTI_ACTIVITY_KIND_CONCURRENT_KERNEL) != CUPTI_SUCCESS) {",
                     "        cuptiActivityEnable(CUPTI_ACTIVITY_KIND_CONCURRENT_KERNEL) != CUPTI_SUCCESS) {\n"
                     "        if (trace->ts1_requested) ++trace->ts1_activity.lifecycle_errors;")
    source = replace(source, "    if (atexit(finish) != 0) {", "    if (atexit(finish) != 0) {\n"
                     "        if (trace->ts1_requested) ++trace->ts1_activity.lifecycle_errors;")
    source = replace(source, "    try {\n        trace->sampler = std::thread",
                     "    try {\n        if (trace->ts1_enabled) trace->ts1_activity.start_flusher(now);\n"
                     "        trace->sampler = std::thread")
    return replace(source, "    } catch (...) {\n        trace->error = true;",
                   "    } catch (...) {\n        if (trace->ts1_requested) ++trace->ts1_activity.lifecycle_errors;\n"
                   "        trace->error = true;")


def patch_build(source):
    allowlist = "".join(
        f'    test "$(sha256sum < "$host_source/{name}" | cut -d \' \' -f1)" = {digest}\n'
        for name, digest in HOST_ABI_SHA256.items()
    )
    witness = " ".join(f'"$host_source/{name}"' for name in HOST_ABI_SHA256)
    block = ('if [[ -n ${ROUTECACHE_CUPTI_TS1_LLAMA_SOURCE:-} ]]; then\n'
             '    host_source="$(cd -- "$ROUTECACHE_CUPTI_TS1_LLAMA_SOURCE" && pwd -P)"\n'
             + allowlist
             + '    compile_extra+=(-DROUTECACHE_TS1_HOST_PHASE -I"$host_source/src" '
             '-I"$host_source/include" -I"$host_source/ggml/include")\n'
             '    link_extra+=(-ldl)\n'
             f'    receipt_extra+=({witness})\n'
             'fi\n\n')
    source = replace(source, "\ng++ -std=c++17", "\n" + block + "g++ -std=c++17")
    return replace(source, '"$here/cupti_trace.cpp" "${receipt_extra[@]}"',
                   '"$here/cupti_trace.cpp" "$here/cupti_ts1.inc" "$here/cupti_ts1_activity.inc" '
                   '"$here/cupti_ts1_host_phase.inc" "${receipt_extra[@]}"')


def patch(source):
    source = replace(source, "#include <sys/timerfd.h>", "#include <sys/timerfd.h>\n#include <sys/syscall.h>")
    source = replace(source, "#include <mutex>", "#include <memory>\n#include <mutex>")
    source = replace(source, "    size_t written = 0;", """    size_t written = 0;
    bool ts1_requested = false;
    bool ts1_host_phase_enabled = false;
    bool ts1_host_phase_reset = false;
    std::atomic<bool> ts1_enabled{false};
    CUpti_SubscriberHandle ts1_subscriber = nullptr;
    std::atomic<uint64_t> ts1_invalid{0}, ts1_batch_count{0}, ts1_api_count{0};
    std::atomic<uint64_t> ts1_host_phase_count{0}, ts1_host_phase_invalid{0}, ts1_host_phase_cpu_missing{0};""")
    opening = source.index("__attribute__((format(printf, 2, 3)))")
    writer = source.index("    const std::lock_guard<std::mutex> lock(trace->output);", opening)
    closing = source.index("\nuint64_t CUPTIAPI monotonic_timestamp()", writer)
    body = replace(source[writer:closing], "    const size_t size = static_cast<size_t>(length);\n", "")
    source = (source[:opening] + "void emit_rows(bool footer, const char* row, size_t size) {\n" + body
              + source[opening:writer] + "    emit_rows(footer, row, static_cast<size_t>(length));\n}\n"
              + source[closing:])
    source = replace(source, "            emit_api(*reinterpret_cast<const CUpti_ActivityAPI*>(activity));",
                     "            if (!trace->ts1_enabled) emit_api(*reinterpret_cast<const CUpti_ActivityAPI*>(activity));")
    source = replace(source, "#ifdef ROUTECACHE_LLAMA_CPU\nvoid stop_llama_cpu();",
                     '#include "cupti_ts1.inc"\n\n#ifdef ROUTECACHE_LLAMA_CPU\nvoid stop_llama_cpu();')
    source = replace(source, "void finish() {", "void finish() {\n    stop_ts1();")
    source = replace(source, '    emit(true, "{\\\"event\\\":\\\"end\\\",', '''    char ts1_status[1550]{};
    if (trace->ts1_requested) {
        const int offset = snprintf(ts1_status, sizeof(ts1_status), ",\\"ts1_invalid\\":%" PRIu64
            ",\\"ts1_batch_count\\":%" PRIu64 ",\\"ts1_api_count\\":%" PRIu64
            ",\\"ts1_host_phase_count\\":%" PRIu64 ",\\"ts1_host_phase_invalid\\":%" PRIu64
            ",\\"ts1_host_phase_cpu_missing\\":%" PRIu64,
            trace->ts1_invalid.load(), trace->ts1_batch_count.load(), trace->ts1_api_count.load(),
            trace->ts1_host_phase_count.load(), trace->ts1_host_phase_invalid.load(), trace->ts1_host_phase_cpu_missing.load());
        if (offset < 0 || static_cast<size_t>(offset) >= sizeof(ts1_status) ||
            !trace->ts1_activity.append_status(ts1_status + offset, sizeof(ts1_status) - offset)) {
            trace->error = true;
        }
    }
    emit(true, "{\\"event\\":\\"end\\",''')
    source = replace(source, '%u%s%s%s}\\n",\n         trace->dropped', '%u%s%s%s%s}\\n",\n         trace->dropped')
    source = replace(source, "         trace->limit_fields);", "         trace->limit_fields, ts1_status);")
    source = replace(source, '#ifdef ROUTECACHE_LLAMA_CPU\n#include "cupti_llama_cpu.inc"', '''#ifdef ROUTECACHE_TS1_HOST_PHASE
#include "cupti_ts1_host_phase.inc"
#endif

extern "C" __attribute__((visibility("default"))) int routecache_ts1_batch_enter(uint64_t id) {
    return begin_ts1_batch(id);
}

extern "C" __attribute__((visibility("default"))) void routecache_ts1_batch_exit(uint64_t id) {
    end_ts1_batch(id);
}

#ifdef ROUTECACHE_LLAMA_CPU
#include "cupti_llama_cpu.inc"''')
    source = replace(source, '    const char* max_bytes = getenv("ROUTECACHE_CUPTI_MAX_BYTES");', '''    const char* max_bytes = getenv("ROUTECACHE_CUPTI_MAX_BYTES");
    const char* ts1 = getenv("ROUTECACHE_CUPTI_TS1");''')
    source = replace(source, '        (max_bytes && strcmp(max_bytes, "201326592"))) return 0;', '''        (max_bytes && strcmp(max_bytes, "201326592")) ||
        (ts1 && strcmp(ts1, "0") && strcmp(ts1, "1"))) return 0;''')
    source = replace(source, "    trace = state;", "    state->ts1_requested = ts1 && ts1[0] == '1';\n    trace = state;")
    source = replace(source, '    emit(false, "{\\\"event\\\":\\\"start\\\",', '''    char ts1_status[620]{};
    if (trace->ts1_requested) {
        const char* scope = getenv("ROUTECACHE_TS1_SCOPE");
        const char* preload = getenv("LD_PRELOAD");
        const char* injector = getenv("CUDA_INJECTION64_PATH");
        trace->ts1_enabled = trace->launch_api && trace->latency && scope && strcmp(scope, token) == 0 &&
            preload && injector && strcmp(preload, injector) == 0 && configure_ts1();
        if (!trace->ts1_enabled) ++trace->ts1_invalid;
        const bool phase_requested = getenv("ROUTECACHE_TS1_HOST_LLAMA_PROVIDER") ||
            getenv("ROUTECACHE_TS1_HOST_GGML_PROVIDER");
#ifdef ROUTECACHE_TS1_HOST_PHASE
        const bool phase_supported = true;
        if (trace->ts1_enabled && phase_requested) trace->ts1_host_phase_enabled = configure_ts1_host_phase();
#else
        const bool phase_supported = false;
#endif
        const auto& activity = trace->ts1_activity;
        snprintf(ts1_status, sizeof(ts1_status), ",\\"ts1_requested\\":true,\\"ts1_enabled\\":%s"
            ",\\"ts1_activity_version\\":2,\\"ts1_host_buffer_bytes\\":%zu,\\"ts1_host_buffer_slots\\":%u"
            ",\\"ts1_flush_period_ms\\":%u,\\"device_buffer_bytes\\":%" PRIu64
            ",\\"device_pool_limit\\":%" PRIu64 ",\\"device_preallocate\\":%" PRIu64
            ",\\"device_host_pinned\\":%" PRIu64 ",\\"device_attr_read_errors\\":%" PRIu64
            ",\\"ts1_host_phase_version\\":1,\\"ts1_host_phase_requested\\":%s,\\"ts1_host_phase_supported\\":%s"
            ",\\"ts1_host_phase_enabled\\":%s,\\"ts1_host_phase_reset\\":%s",
            boolean(trace->ts1_enabled), kBufferSize, kTs1HostSlots, kTs1FlushPeriodMs, activity.device_buffer_bytes,
            activity.device_pool_limit, activity.device_preallocate, activity.device_host_pinned,
            activity.device_attr_read_errors, boolean(phase_requested), boolean(phase_supported),
            boolean(trace->ts1_host_phase_enabled), boolean(trace->ts1_host_phase_reset));
    }
    emit(false, "{\\"event\\":\\"start\\",''')
    source = replace(source, 'time_ns\\\":\\\"%s\\\"%s%s%s}\\n", trace->pid',
                     'time_ns\\\":\\\"%s\\\"%s%s%s%s}\\n", trace->pid')
    source = replace(source, "boot, time_namespace, launch_status, cpu_status, trace->limit_fields);",
                     "boot, time_namespace, launch_status, cpu_status, trace->limit_fields, ts1_status);")
    source = replace(source, "    sample_clock();\n#ifdef ROUTECACHE_LLAMA_CPU",
                     "    sample_clock();\n    if (trace->ts1_enabled) ts1_trace = trace;\n#ifdef ROUTECACHE_LLAMA_CPU")
    return patch_activity(source)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=HERE.parent / "reranker-cupti")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    base = {name: (args.base / name).read_bytes() for name in BASE_SHA256}
    for name, digest in BASE_SHA256.items():
        if sha256(base[name]).hexdigest() != digest:
            raise ValueError(f"Unreviewed CUPTI base file: {name}")
    base["cupti_trace.cpp"] = patch(base["cupti_trace.cpp"].decode().replace("\r\n", "\n")).encode()
    base["build.sh"] = patch_build(base["build.sh"].decode()).encode()
    for name in ("cupti_ts1.inc", "cupti_ts1_activity.inc", "cupti_ts1_host_phase.inc"):
        base[name] = (HERE / name).read_bytes()
    args.out.mkdir(parents=True, exist_ok=False)
    for name, content in base.items():
        (args.out / name).write_bytes(content)
    (args.out / "native-source.sha256").write_text(
        "".join(f"{sha256(content).hexdigest()}  {name}\n" for name, content in base.items()), encoding="ascii")


if __name__ == "__main__":
    main()
