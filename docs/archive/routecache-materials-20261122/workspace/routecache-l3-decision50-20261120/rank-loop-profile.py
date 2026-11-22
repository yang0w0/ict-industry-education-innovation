"""Generate a low-overhead rank loop probe from the pinned scheduler."""

from pathlib import Path
import sys
import tarfile


MONITOR = r'''
struct rank_clock {
    int64_t wall, cpu;
    static rank_clock read() {
        timespec wall{}, cpu{};
        clock_gettime(CLOCK_MONOTONIC, &wall);
        clock_gettime(CLOCK_THREAD_CPUTIME_ID, &cpu);
        return {wall.tv_sec * INT64_C(1000000000) + wall.tv_nsec,
                cpu.tv_sec * INT64_C(1000000000) + cpu.tv_nsec};
    }
};

class rank_loop_monitor {
    static std::FILE * output() {
        static std::FILE * stream = []() -> std::FILE * {
            const char * path = std::getenv("RC_RANK_LOOP_FILE");
            if (!path) {
                return nullptr;
            }
            auto * file = std::fopen(path, "wx");
            if (!file) {
                throw std::runtime_error("cannot open rank loop trace");
            }
            std::setvbuf(file, nullptr, _IOFBF, 128 * 1024);
            return file;
        }();
        return stream;
    }

    std::FILE * stream;
    rank_clock start{}, runnable{}, planned{}, before_decode{}, after_decode{};
    int tokens = 0;
    int slot_count = 0;
    int remaining_slots = 0;

public:
    explicit rank_loop_monitor(bool rank) : stream(rank ? output() : nullptr) {
        if (stream) {
            start = rank_clock::read();
        }
    }

    void ready(int slots) {
        if (stream) {
            runnable = rank_clock::read();
            slot_count = slots;
        }
    }
    void batch_ready(int batch_tokens) {
        if (stream) {
            tokens = batch_tokens;
            planned = rank_clock::read();
        }
    }
    void decode_enter() {
        if (stream && before_decode.wall == 0) {
            before_decode = rank_clock::read();
        }
    }
    void decode_exit() {
        if (stream) {
            after_decode = rank_clock::read();
        }
    }
    void remaining(int slots) {
        remaining_slots = slots;
    }
    ~rank_loop_monitor() {
        if (!stream) {
            return;
        }
        const auto end = rank_clock::read();
        const rank_clock phases[] = {start, runnable, planned, before_decode, after_decode, end};
        std::fprintf(stream, "%d\t%d\t%d", slot_count, tokens, remaining_slots);
        for (const auto & clock : phases) {
            std::fprintf(stream, "\t%" PRId64 "\t%" PRId64, clock.wall, clock.cpu);
        }
        std::fputc('\n', stream);
    }
};
'''


def replace(source, old, new):
    assert source.count(old) == 1, old
    return source.replace(old,new,1)


def generate(original):
    source = replace(original,'#include <cinttypes>\n',
                     '#include <cinttypes>\n#include <cstdio>\n#include <cstdlib>\n#include <ctime>\n')
    source = replace(source,'constexpr int HTTP_POLLING_SECONDS = 1;\n',
                     'constexpr int HTTP_POLLING_SECONDS = 1;\n'+MONITOR)
    source = replace(source,'    void update_slots() {\n','''    void update_slots() {
        const bool observe_rank = ctx_tgt && llama_pooling_type(ctx_tgt) == LLAMA_POOLING_TYPE_RANK;
        rank_loop_monitor loop(observe_rank);
''')
    source = replace(source,'        try {\n            scoped_timer t(t_pre_decode, n_pre_decode);',
                     '''        if (observe_rank) {
            loop.ready(std::count_if(slots.begin(), slots.end(), [](const auto & slot) {
                return slot.is_processing();
            }));
        }
        try {
            scoped_timer t(t_pre_decode, n_pre_decode);''')
    source = replace(source,'            batch.render();\n        } catch',
                     '            batch.render();\n            loop.batch_ready(batch.size());\n        } catch')
    source = replace(source,'                bool ok = decode(n_batch, off, batch_view);',
                     '''                loop.decode_enter();
                bool ok = decode(n_batch, off, batch_view);
                loop.decode_exit();''')
    return replace(source,'    }\n\n    void pre_decode() {','''        if (observe_rank) {
            loop.remaining(std::count_if(slots.begin(), slots.end(), [](const auto & slot) {
                return slot.is_processing();
            }));
        }
    }

    void pre_decode() {''')


if __name__ == '__main__':
    with tarfile.open(sys.argv[1]) as archive:
        original = archive.extractfile('server-context-fair.cpp').read().decode('utf-8')
    with Path(sys.argv[2]).open('x',encoding='utf-8',newline='\n') as destination:
        destination.write(generate(original))
