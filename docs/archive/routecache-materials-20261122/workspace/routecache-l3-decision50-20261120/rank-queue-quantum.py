"""Keep a ready rerank batch from waiting for an unbounded queue drain."""

from pathlib import Path
import sys
import tarfile

from rank_loop_profile import replace


QUEUE_PROFILE = r'''
extern thread_local bool rc_rank_ready;

static bool rc_rank_yield_due(std::chrono::steady_clock::time_point start) {
    // Leave arrivals in the queue. All dispatch, cancellation and deferral
    // callbacks still run in their original order on later queue passes.
    return rc_rank_ready &&
        std::chrono::steady_clock::now() - start >= std::chrono::microseconds(250);
}

static void rc_rank_queue_banner() {
    static thread_local bool announced = false;
    if (!announced) {
        QUE_INF("%s", "rerank bounded queue active\n");
        announced = true;
    }
}
'''


def patch_context(source):
    source = replace(source,'constexpr int HTTP_POLLING_SECONDS = 1;\n',
                     'constexpr int HTTP_POLLING_SECONDS = 1;\nthread_local bool rc_rank_ready = false;\n')
    source = replace(source,'        rank_loop_monitor loop(observe_rank);',
                     '        rank_loop_monitor loop(observe_rank);\n        rc_rank_ready = false;')
    source = replace(source,'        if (observe_rank) {\n            loop.remaining(std::count_if(slots.begin(), slots.end(), [](const auto & slot) {\n                return slot.is_processing();\n            }));\n        }',
                     '''        if (observe_rank) {
            const auto remaining = std::count_if(slots.begin(), slots.end(), [](const auto & slot) {
                return slot.is_processing();
            });
            rc_rank_ready = remaining != 0;
            loop.remaining(remaining);
        }''')
    return replace(source,'''                    if (params_base.cache_idle_slots) {''',
                   '''                    if (slot->task && slot->task->type == SERVER_TASK_TYPE_RERANK) {
                        rc_rank_ready = true;
                    }
                    if (params_base.cache_idle_slots) {''')


def patch_queue(source):
    return replace(source,'''bool server_queue::process_new_tasks(bool is_yielding) {
    while (true) {
        std::unique_lock<std::mutex> lock(mutex_tasks);
        if (!running) {
            QUE_DBG("%s", "terminate\\n");
            return true;
        }
        if (queue_tasks.empty()) {
            return false;
        }
        server_task task = std::move(queue_tasks.front());''', QUEUE_PROFILE+'''
bool server_queue::process_new_tasks(bool is_yielding) {
    const auto pass_start = std::chrono::steady_clock::now();
    bool attempted = false;
    while (true) {
        std::unique_lock<std::mutex> lock(mutex_tasks);
        if (!running) {
            QUE_DBG("%s", "terminate\\n");
            return true;
        }
        if (queue_tasks.empty()) {
            return false;
        }
        // NEXT_RESPONSE marks the next GPU pass. When ranks are ready,
        // give that pass priority over work that arrived after the marker.
        if (!is_yielding && rc_rank_ready &&
            queue_tasks.front().type == SERVER_TASK_TYPE_NEXT_RESPONSE) {
            queue_tasks.pop_front();
            rc_rank_queue_banner();
            return false;
        }
        if (!is_yielding && attempted && rc_rank_yield_due(pass_start)) {
            rc_rank_queue_banner();
            return false;
        }
        attempted = true;
        server_task task = std::move(queue_tasks.front());''')


if __name__ == '__main__':
    with tarfile.open(sys.argv[1]) as archive:
        member, = (m for m in archive.getmembers() if m.name.endswith('/tools/server/server-queue.cpp'))
        queue = archive.extractfile(member).read().decode()
    context = Path(sys.argv[2]).read_text(encoding='utf-8')
    for out,payload in ((sys.argv[3],patch_context(context)), (sys.argv[4],patch_queue(queue))):
        with Path(out).open('x',encoding='utf-8',newline='\n') as dest:
            dest.write(payload)
