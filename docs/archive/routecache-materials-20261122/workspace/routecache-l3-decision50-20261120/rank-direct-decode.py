"""Generate a rank-only scheduling change from the pinned oldest-first source."""

from argparse import ArgumentParser
from difflib import unified_diff
from pathlib import Path
import tarfile


OLD = """        // yield to the queue, so we can still handle metrics tasks while decoding
        // note: the sync is done here too, so that the wait is also covered by the yield
        int ret = 0;
        queue_tasks.yield_to_queue([&]() {
            ret = llama_decode(ctx_tgt, batch_view);
            if (ret == 0 && has_output) {
                llama_synchronize(ctx_tgt);
            }
        });"""

NEW = """        int ret = 0;
        auto run_batch = [&]() {
            ret = llama_decode(ctx_tgt, batch_view);
            if (ret == 0 && has_output) {
                llama_synchronize(ctx_tgt);
            }
        };
        if (llama_pooling_type(ctx_tgt) == LLAMA_POOLING_TYPE_RANK && !spec) {
            // Rank tasks and cancellations cannot run during decode anyway.
            // Account for /metrics and /slots at the next queue iteration.
            static bool announced = false;
            if (!announced) {
                SRV_INF("%s", "rerank direct decode active\\n");
                announced = true;
            }
            run_batch();
        } else {
            queue_tasks.yield_to_queue(std::move(run_batch));
        }"""


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('source', type=Path)
    parser.add_argument('patch', type=Path)
    args = parser.parse_args()
    name = 'server-context-fair.cpp'
    with tarfile.open(args.archive) as archive:
        original = archive.extractfile(name).read().decode('utf-8')
    assert original.count(OLD) == 1, 'pinned rank decode anchor mismatch'
    candidate = original.replace(OLD, NEW)
    patch = ''.join(unified_diff(original.splitlines(True), candidate.splitlines(True),
                                 fromfile=f'a/{name}', tofile=f'b/{name}'))
    for path, content in ((args.source,candidate), (args.patch,patch)):
        with path.open('x', encoding='utf-8', newline='\n') as stream:
            stream.write(content)


if __name__ == '__main__':
    main()
