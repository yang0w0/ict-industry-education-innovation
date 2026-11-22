"""Stage three existing files with surgical instrumentation in the private overlay."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
JOINT = HERE.parent / "cohort-vector-joint/source"
BASE = HERE.parent / "steady-pack/src"


def stage(root, name, changes):
    content = (root / name).read_text(encoding="utf-8")
    for old, new in changes:
        if content.count(old) != 1:
            raise ValueError(f"{name}: expected one match for {old!r}")
        content = content.replace(old, new)
    target = HERE / "source" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(content)


stage(JOINT, "internal/api/server.go", [
    ("\t\tsemanticLookup        cache.SemanticLookupResult",
     "\t\tsemanticLookup        cache.SemanticLookupResult\n\t\tqueueShadowSampled    bool"),
    ("\t\t\t\tcacheState = cacheStatusMiss\n",
     "\t\t\t\tcacheState = cacheStatusMiss\n"
     "\t\t\t\tqueueShadowSampled = cache.QueueShadowEnabled() && queueShadowSample(requestID)\n"
     "\t\t\t\tsemanticIn.QueueShadowSample = queueShadowSampled\n"),
    ("s.awaitRedispatch(ctx, req.Model, body, dec, fields)",
     "s.awaitRedispatch(ctx, req.Model, body, dec, fields,\n"
     "\t\t\t\t\tcache.QueueShadowEnabled() && cacheState == cacheStatusMiss, queueShadowSampled, cacheKey, semanticLookup)"),
    ("\tfields map[string]any,\n) (registry.InstanceView, *routing.Decision, *routing.Lease, error) {",
     "\tfields map[string]any,\n\tobserve, sampled bool,\n\tkey cache.Key,\n"
     "\tsemantic cache.SemanticLookupResult,\n) (registry.InstanceView, *routing.Decision, *routing.Lease, error) {"),
    ("out := queue.Enqueue(qctx, class, func()", "out := queue.EnqueueObserved(qctx, class, observe, sampled, func()"),
    ("\twaited := time.Since(start)\n\t// 排队段",
     "\twaited := time.Since(start)\n"
     "\tif !out.AdmittedAt.IsZero() {\n"
     "\t\tfields[queueShadowField] = s.queueShadowDiagnostic(ctx, sampled, key, semantic, out)\n"
     "\t}\n\t// 排队段"),
    ("\tcloseRequestExecution(fields, start)\n", "\tcloseRequestExecution(fields, start)\n"
     "\tif fields[\"cache_outcome\"] != cacheStatusMiss {\n"
     "\t\tdelete(fields, queueShadowField)\n\t}\n"),
])

stage(JOINT, "internal/cache/semantic.go", [
    ("\tObserver *SemanticObserver\n", "\tObserver *SemanticObserver\n\tQueueShadowSample bool\n"),
    ("\tambiguousWriteback *semanticAmbiguousWriteback\n",
     "\tambiguousWriteback *semanticAmbiguousWriteback\n\tqueueShadow queueShadowQuery\n"),
    ("type semanticCache struct {\n", "type semanticCache struct {\n\tqueueShadow queueShadowHistory\n"),
    ("\t\tstore, scoped := s.immediateRefreshStore()\n",
     "\t\tstore, scoped := s.immediateRefreshStore()\n\t\tvar shadowInsertion stage1RefreshInsertion\n"),
    ("\t\t\ts.searchFlights.refreshProfileEntry(false, e, insertion)\n",
     "\t\t\ts.searchFlights.refreshProfileEntry(false, e, insertion)\n"
     "\t\t\tshadowInsertion = insertion\n"),
    ("\t\ts.clearRepeatMiss()\n\t\t// The profile worker",
     "\t\ts.clearRepeatMiss()\n"
     "\t\tif QueueShadowEnabled() && shadowInsertion.index != nil && parent.Err() == nil {\n"
     "\t\t\texpires := e.ExpiresAt.Add(-time.Duration(e.ExpiresAt.Nanosecond()))\n"
     "\t\t\ts.queueShadow.publish(shadowInsertion.entry, task.generation, expires)\n"
     "\t\t}\n\t\t// The profile worker"),
    ("\t// ---- 第一阶段：纯本地候选规划",
     "\tif in.QueueShadowSample && QueueShadowEnabled() && !shadow {\n"
     "\t\tif _, supported := s.immediateRefreshStore(); supported {\n"
     "\t\t\tquery := s.queueShadow.capture(s.profileGeneration.Load(), q)\n"
     "\t\t\tdefer func() { result.queueShadow = query }()\n"
     "\t\t}\n\t}\n\n\t// ---- 第一阶段：纯本地候选规划"),
])

stage(BASE, "internal/routing/queue.go", [
    ("type queueWaiter struct {\n",
     "type queueWaiter struct {\n\tadmittedAt time.Time\n\tgrantCutoff time.Time\n\tobserveGrant bool\n"),
    ("type EnqueueOutcome struct {\n",
     "type EnqueueOutcome struct {\n\tAdmittedAt time.Time\n\tGrantCutoff time.Time\n"),
    ("func (q *Queue) Enqueue(ctx context.Context, class OutputClass, dispatch DispatchFunc) EnqueueOutcome {\n",
     "func (q *Queue) Enqueue(ctx context.Context, class OutputClass, dispatch DispatchFunc) EnqueueOutcome {\n"
     "\treturn q.EnqueueObserved(ctx, class, false, false, dispatch)\n}\n\n"
     "// EnqueueObserved stamps admitted misses and, for samples, the start of the successful Pick.\n"
     "func (q *Queue) EnqueueObserved(ctx context.Context, class OutputClass, observe, sample bool, dispatch DispatchFunc) EnqueueOutcome {\n"),
    ("\t\tdispatch:   dispatch,\n", "\t\tdispatch:   dispatch,\n\t\tobserveGrant: sample,\n"),
    ("\tq.mu.Unlock()\n\n\t// 唤醒调度循环。注意",
     "\tif observe {\n\t\tw.admittedAt = time.Now()\n\t}\n"
     "\tq.mu.Unlock()\n\n\t// 唤醒调度循环。注意"),
    ("\t\tGrant:              w.grant,\n",
     "\t\tGrant:              w.grant,\n\t\tAdmittedAt: w.admittedAt,\n\t\tGrantCutoff: w.grantCutoff,\n"),
    ("\t\tErr:                ctx.Err(),\n",
     "\t\tErr:                ctx.Err(),\n\t\tAdmittedAt: w.admittedAt,\n"),
    ("\tview, dec, lease, err := w.dispatch()\n",
     "\tvar cutoff time.Time\n\tif w.observeGrant {\n\t\tcutoff = time.Now()\n\t}\n"
     "\tview, dec, lease, err := w.dispatch()\n"),
    ("\t\tq.redispatchSucceeded++\n", "\t\tq.redispatchSucceeded++\n\t\tw.grantCutoff = cutoff\n"),
])
