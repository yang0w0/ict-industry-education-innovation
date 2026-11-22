"""Generate a llama.cpp b11175 scheduler that keeps ready rerank pairs together."""

from argparse import ArgumentParser
from difflib import unified_diff
from pathlib import Path
import tarfile


REGISTRATION = r'''
// The model slots remain ABI-compatible with the b11175 shared library.
// Only rerank requests with exactly two candidates register a batch hint.
static std::mutex rank_pairs_mutex;
static std::unordered_map<int, int> rank_pair_peers;

class rank_pair_registration {
    int first = -1;
    int second = -1;

public:
    rank_pair_registration() = default;
    rank_pair_registration(const rank_pair_registration &) = delete;
    rank_pair_registration & operator=(const rank_pair_registration &) = delete;

    void add(const std::vector<server_task> & tasks) {
        if (tasks.size() != 2) {
            return;
        }
        first = tasks[0].id;
        second = tasks[1].id;
        std::lock_guard<std::mutex> guard(rank_pairs_mutex);
        rank_pair_peers.emplace(first, second);
        rank_pair_peers.emplace(second, first);
    }

    ~rank_pair_registration() {
        if (first >= 0) {
            std::lock_guard<std::mutex> guard(rank_pairs_mutex);
            rank_pair_peers.erase(first);
            rank_pair_peers.erase(second);
        }
    }
};
'''

BATCHING = r'''                // Start with the oldest ready task. If both candidates of that
                // request fit together, keep the response out of the next batch.
                // An incomplete pair or a pair larger than the whole batch
                // still uses the ordinary oldest-first candidate path.
                std::unordered_map<int, server_slot *> ready;
                std::unordered_map<int, int> peers;
                {
                    std::lock_guard<std::mutex> guard(rank_pairs_mutex);
                    for (auto * slot : ordered) {
                        ready.emplace(slot->task->id, slot);
                        auto partner = rank_pair_peers.find(slot->task->id);
                        if (partner != rank_pair_peers.end()) {
                            peers.emplace(slot->task->id, partner->second);
                        }
                    }
                }
                for (auto * slot : ordered) {
                    if (batch.size() >= n_batch) {
                        break;
                    }
                    if (!slot->task || !ready.erase(slot->task->id)) {
                        continue;
                    }
                    const auto tag = peers.find(slot->task->id);
                    const auto partner = tag == peers.end() ? ready.end() : ready.find(tag->second);
                    if (partner == ready.end() || !slot->can_batch_with(*partner->second)) {
                        add_prompt(*slot);
                        continue;
                    }
                    auto * other = partner->second;
                    const int pair_tokens = slot->task->n_tokens() + other->task->n_tokens();
                    if (pair_tokens > n_batch) {
                        add_prompt(*slot);
                        continue;
                    }
                    ready.erase(partner);
                    if (pair_tokens > n_batch - batch.size()) {
                        // The pair keeps its existing age and leads the next
                        // batch when it is the oldest task left.
                        continue;
                    }
                    add_prompt(*slot);
                    add_prompt(*other);
                }'''


def once(src, old, new):
    if src.count(old) != 1:
        raise ValueError(f'expected one pinned source anchor: {old[:100]!r}')
    return src.replace(old, new, 1)


def overlay(source):
    source = once(source, '#include <memory>\n', '#include <memory>\n#include <mutex>\n#include <unordered_map>\n')
    source = once(source, 'constexpr int HTTP_POLLING_SECONDS = 1;\n',
                  'constexpr int HTTP_POLLING_SECONDS = 1;\n'+REGISTRATION)
    source = once(source, '                iterate(ordered, add_prompt);', BATCHING)
    source = once(source, 'rerank oldest-first prompt scheduling active', 'rerank oldest-first prompt scheduling active (paired)')
    start = source.index('    this->post_rerank = ')
    route = source[start:]
    route = once(route, '        auto & rd = res->rd;\n        {\n            std::vector<server_task> tasks;\n',
                 '        auto & rd = res->rd;\n        rank_pair_registration rank_pair;\n'
                 '        {\n            std::vector<server_task> tasks;\n')
    route = once(route, '            rd.post_tasks(std::move(tasks));\n',
                 '            rank_pair.add(tasks);\n            rd.post_tasks(std::move(tasks));\n')
    return source[:start]+route


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='archived bge-fair-source.tar.gz')
    parser.add_argument('output', type=Path)
    parser.add_argument('--patch', action='store_true')
    args = parser.parse_args()
    with tarfile.open(args.source) as archive:
        original = archive.extractfile('server-context-fair.cpp').read().decode('utf-8')
    new = overlay(original)
    if args.patch:
        new = ''.join(unified_diff(original.splitlines(True), new.splitlines(True),
                                   fromfile='a/server-context-fair.cpp', tofile='b/server-context-fair.cpp'))
    with args.output.open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(new)


if __name__ == '__main__':
    main()
