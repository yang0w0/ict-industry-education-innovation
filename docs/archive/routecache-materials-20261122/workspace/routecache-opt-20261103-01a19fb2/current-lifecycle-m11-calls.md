# Current M11 lifecycle calls

Pointers below: frozen internal/api/server.go. Read-only; no M3/M4/M7 implementation reads or new fields.

1. Start/handoff: guard.start(inst):1176 -> OnRequestStart:2040; BeginWork(Decision.RequiredTokens):1187-1191; lease.Commit:1204. Actual order: Start -> BeginWork -> Commit. Deferred lease.Cancel:1114 is idempotent after Commit (routing.md:304-308); reservation is not held until EOF. routing.md example:318-320 reverses Start/BeginWork while its :324 prose agrees with M11.

2. Generation: first complete visible SSE content:2734-2743 calls StartDecode, not Finish. Data lines:2762-2765 increment absolute progressChunks; reportProgress:2260-2276 calls Advance:2274 when configured chunk/time interval is due. Role/finish data frames may count as blocks, not exact tokens. registry.md:92-95 contracts idempotent StartDecode/Finish and absolute Advance.

3. Normal DONE: after w.Write(line):2774, recognition:2790-2791 calls MarkStreamComplete, before separator/Flush. CloseWithReader(reader):2887 drains through the same reader before releaseSchedulerSlot:2888. Closure:2297-2308 does guard.doneMark -> finishRequest -> releaseCurrentWork. finishRequest calls OnRequestEnd(alpha,0,true)+MarkFailure:1575-1576, or OnRequestEnd(alpha,ttft,false)+MarkSuccess:1584-1585. releaseCurrentWork:1135-1141 clears work after releaseWork; releaseWork:1831-1844 calls sched.FinishWork (or work.Finish without scheduler). routing.md:238 contracts Finish then publish capacity release. Cache/metrics follow:2891-2892; finish:2908 cannot release the slot twice.

4. Defers: pipeStream ReleaseSSEReader:2215; outer handler resp.Close:1424, releaseCurrentWork:1141, lease.Cancel:1114. Normal DONE already ran CloseWithReader and work release. Error/cancel/EOF:2774-2784,2926-2968 calls finish then returns WITHOUT explicit CloseWithReader. Thus pipeStream ReleaseSSEReader precedes outer resp.Close, then work-release/lease-cancel defers. Static order only; M3 effect is unverified. backend.md:118 requires CloseWithReader before reader release; retain this branch-specific discrepancy.

5. Cancellation/retry/panic: send cancellation:1269/1379 uses guard.release -> OnRequestEndCanceled:2061. Stream write failure:2718-2726 and context cancellation:2926-2934 instead call finish(ttft,false), hence success-form OnRequestEnd above; not every cancellation is neutral. Retry failure:1304-1319 ends/cancels old inflight and closes old response; next loop:1168-1170 releases prior work before new work starts. Panic unwinds registered reader/response/work/lease defers, then recover:622-638 calls guard.release if not already done.

cache_handler.go:21-151 live subscribers only deliver journal frames; no upstream work-ticket lifecycle. Stored hits return before upstream dispatch.

Scalar events lack Start/BeginWork/Commit/Close/Finish/reader-release epochs. Static order does not establish durations or a tail cause. No first-body FinishWork change is proposed.
