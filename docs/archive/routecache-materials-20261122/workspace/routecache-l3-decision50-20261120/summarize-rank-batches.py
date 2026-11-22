"""Summarize batch fill and GPU dispatch gaps from the completed C64 trace."""

from bisect import bisect_right
from collections import Counter
import json
from math import ceil
from pathlib import Path
import re
import sys


SLOT = re.compile(r'^slot\s+[^:]+: id\s+(\d+) \| task (\d+) \| (processing task|stop processing)')


def stats(values):
    values = sorted(values)
    return {'n':len(values), **{f'p{p}':values[ceil(len(values)*p/100)-1]
                                for p in (50,95,99,100) if values}}


def summarize(path, first, last):
    batches, enqueued, allocated, released = [], {}, {}, {}
    synchronized = {}
    with path.open('rb') as source:
        for line in source:
            if line[:2] not in (b'D\t',b'S\t',b'Q\t',b'L\t'):
                continue
            kind, *parts = line.decode('ascii').rstrip('\n').split('\t')
            if kind == 'D':
                batch, start, stop, tokens = map(int,parts[:4])
                if first <= start < last:
                    assert parts[5] == parts[7] == '0'
                    batches.append((start,batch,stop,tokens,int(parts[4],16).bit_count()))
            elif kind == 'S':
                synchronized[int(parts[0])] = int(parts[2])
            elif kind == 'Q':
                _, task, begin, _ = map(int,parts)
                enqueued[task] = begin
            elif match := SLOT.match(parts[1]):
                _,task,verb = match.groups()
                target = allocated if verb == 'processing task' else released
                target[int(task)] = int(parts[0])

    assert batches
    queue_begin = sorted(enqueued.values())
    queue_end = sorted(allocated[k] for k in enqueued if k in allocated)
    slot_end = sorted(released[k] for k in enqueued if k in allocated and k in released)

    def gap(previous, current):
        start, _, _, _, _ = current
        _, batch, stop, _, _ = previous
        finished = max(stop,synchronized.get(batch,stop))
        width = start - finished
        check_at = min(start,finished+1_000_000)
        arrivals = bisect_right(queue_begin,check_at)
        acquired = bisect_right(queue_end,check_at)
        return width,arrivals-acquired,acquired-bisect_right(slot_end,check_at)

    results = {}
    for i in range(3):
        begin,end = first+i*60_000_000_000,min(last,first+(i+1)*60_000_000_000)
        portion = [b for b in batches if begin <= b[0] < end]
        gaps = [gap(a,b) for a,b in zip(portion,portion[1:])]
        ready = [(a,c,d) for a,c,d in gaps if a >= 1_000_000 and c+d > 0]
        results[str(i+1)] = {
            'batches':len(portion), 'tokens_each':stats(b[3] for b in portion),
            'slots_each':dict(Counter(b[4] for b in portion)), 'slot_samples':len(ready),
            'gaps_ms':stats(a/1e6 for a,_,_ in gaps),
            'gaps_with_waiting_after_1ms_ms':stats(a/1e6 for a,_,_ in ready),
            'ready_slots':stats(d for _,_,d in ready),'waiting_for_slot':stats(c for _,c,_ in ready),
        }
    return results


def main(out):
    assert out == Path('/dev/shm/routecache-decision50-6edb-native-rank')
    native = json.loads((out/'native-rank.safe.json').read_text())['coverage']
    traces = list((out/'work').glob('**/bge-trace.tsv'))
    assert len(traces) == 1
    rows = summarize(traces[0],*native['cut_ns'])
    with (out/'rank-batches.safe.json').open('x',encoding='utf-8') as destination:
        json.dump(rows,destination,indent=2)


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve(strict=True))
