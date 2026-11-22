from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve(strict=True)
path = root / 'internal/api/server.go'
source = path.read_text('utf-8')


def once(old, new):
    global source
    if source.count(old) != 1:
        raise RuntimeError('Expected unique anchor: ' + old[:90])
    source = source.replace(old, new)


once('\t\tsemanticLookup cache.SemanticLookupResult\n', '''\t\tsemanticLookup cache.SemanticLookupResult
        overlap *semanticOverlap
        finishPendingSemantic func() bool
        releaseOverlapWork func()
        actualDoFailure bool
        actualDoStatus int
        actualDoError error
        resp *backend.Response
        sendErr error
        endpointID string
        endpointURL string
        decision *routing.Decision
        inst *registry.Instance
        lease *routing.Lease
''')
once('\t\t\t\tsemanticStarted := time.Now()', '''                overlapEligible := req.Stream && s.cache.SemanticEnabled() && cfg.Cache.L3 != nil &&
                    cfg.Cache.L3.OverlapUpstream && cfg.Cache.SingleflightSettings().DeliveryMode != "live_fanout"
                if overlapEligible {
                    var handled bool
                    joinHandle, handled = s.overlapJoin(ctx, lookup, fields, w, requestID, start)
                    if handled { return }
                    if joinHandle != nil { defer func() { joinHandle.Fail(errJoinAborted) }() }
                }
\t\t\t\tsemanticStarted := time.Now()''')
begin = source.index('\t\t\t\tsemantic := s.cache.LookupSemantic(l3ctx, semanticIn, lookup)')
end = source.index('\t\t\t\t// 未命中且可缓存：尝试并入已有调用。', begin)
source = source[:begin] + '''                if overlapEligible && joinHandle != nil {
                    overlap = newSemanticOverlap(ctx, func() cache.SemanticLookupResult {
                        return s.cache.LookupSemantic(l3ctx, semanticIn, lookup)
                    }, l3cancel)
                    defer overlap.close()
                    ctx = overlap.ctx
                    if timeline := phaseTimelineOf(fields); timeline != nil { timeline.semanticParallel = true }
                    fields["semantic_overlap_enabled"] = true
                    fields["semantic_overlap_do_calls"] = 0
                    fields["semantic_overlap_lookup_start_elapsed_ns"] = semanticStarted.Sub(start).Nanoseconds()
                    fields["semantic_overlap_remote_end_elapsed_ns"] = nil
                    fields["semantic_overlap_canceled_output_work_units"] = nil
                    applied := false
                    finishPendingSemantic = func() bool {
                        if applied { return false }
                        result := overlap.wait()
                        applied = true
                        semanticLookup = result.lookup
                        s.observeSemanticResult(fields, w, requestID, result.lookup, semanticStarted, result.finished, l3Trace)
                        fields["semantic_overlap_lookup_done_elapsed_ns"] = result.finished.Sub(start).Nanoseconds()
                        if !result.canceled.IsZero() {
                            fields["semantic_overlap_cancel_requested_elapsed_ns"] = result.canceled.Sub(start).Nanoseconds()
                        }
                        if !result.lookup.Hit || r.Context().Err() != nil {
                            if s.metrics != nil { s.recordCacheLookupMetric(cacheStatusMiss, "") }
                            return false
                        }
                        // Do has returned (or was never called). Close the actual
                        // response before releasing either real-work account.
                        if resp != nil {
                            resp.Close()
                            resp = nil
                            fields["semantic_overlap_response_close_elapsed_ns"] = time.Since(start).Nanoseconds()
                        }
                        if actualDoFailure && !backend.IsLocalResourceError(actualDoError) {
                            s.finishRequestWithElapsed(inst, 0, time.Since(start), true)
                            guard.doneMark()
                            if s.metrics != nil && inst != nil {
                                s.metrics.RecordUpstreamFailure(inst.ID, upstreamFailureKind(actualDoStatus, actualDoError))
                            }
                            fields["semantic_overlap_upstream_failed_before_cache_selection"] = true
                        } else {
                            guard.release()
                            if backend.IsLocalResourceError(actualDoError) { fields["upstream_failure_scope"] = "gateway_local" }
                        }
                        if releaseOverlapWork != nil { releaseOverlapWork() }
                        fields["semantic_overlap_work_released_elapsed_ns"] = time.Since(start).Nanoseconds()
                        joinHandle.Complete(result.lookup.Entry.Value, result.lookup.Entry.ContentType, bypassOnly)
                        // These headers describe response provenance, not the
                        // separate canceled attempt retained in the access row.
                        w.Header().Del("X-Backend-Id")
                        w.Header().Del("X-Route-Strategy")
                        cacheState = cacheStatusHit
                        s.recordCacheHit(fields, cache.LookupResult{Hit: true, Entry: result.lookup.Entry,
                            Layer: result.lookup.Layer, Key: cacheKey, Decision: lookup.Decision},
                            start, w, requestID, req.Stream, "STORED_HIT")
                        return true
                    }
                } else {
                    semantic := s.cache.LookupSemantic(l3ctx, semanticIn, lookup)
                    semanticLookup = semantic
                    l3cancel()
                    s.observeSemanticResult(fields, w, requestID, semantic, semanticStarted, time.Now(), l3Trace)
                    if semantic.Hit {
                        s.recordCacheHit(fields, cache.LookupResult{Hit: true, Entry: semantic.Entry, Layer: semantic.Layer,
                            Key: cacheKey, Decision: lookup.Decision}, start, w, requestID, req.Stream, "STORED_HIT")
                        return
                    }
                }
''' + source[end:]
once('\t\t\t\tjoinEnteredAt := time.Now()', '\t\t\t\tif joinHandle == nil {\n\t\t\t\tjoinEnteredAt := time.Now()')
once('\n\t\t\t}\n\t\t} else {\n\t\t\t// 键构造失败', '\n\t\t\t\t}\n\t\t\t}\n\t\t} else {\n\t\t\t// 键构造失败')
once('''\tif s.metrics != nil {
\t\ts.recordCacheLookupMetric(cacheState, "")
\t}''', '''\tif s.metrics != nil && overlap == nil {
\t\ts.recordCacheLookupMetric(cacheState, "")
\t}''')
once('''\tvar (
\t\tendpointID  string
\t\tendpointURL string
\t\tdecision    *routing.Decision
\t\tinst        *registry.Instance
\t\tlease       *routing.Lease
\t)
''', '')
once('\t\tif err != nil {\n\t\t\tswitch {\n\t\t\tcase errors.Is(err, routing.ErrQueueFull):', '''\t\tif err != nil {
            if finishPendingSemantic != nil && finishPendingSemantic() { return }
\t\t\tswitch {
\t\t\tcase errors.Is(err, routing.ErrQueueFull):''')
once('\t\tif len(candidates) == 0 {\n\t\t\tfields["status"] = http.StatusBadGateway', '''\t\tif len(candidates) == 0 {
            if finishPendingSemantic != nil && finishPendingSemantic() { return }
\t\t\tfields["status"] = http.StatusBadGateway''')
once('\t\tpicked, reason, err := s.selector.Pick(req.Model, candidates)\n\t\tif err != nil {', '''\t\tpicked, reason, err := s.selector.Pick(req.Model, candidates)
\t\tif err != nil {
            if finishPendingSemantic != nil && finishPendingSemantic() { return }''')
once('\tupstreamBody, err := rewriteModel(body, modelCfg.BackendModel)\n\tif err != nil {', '''\tupstreamBody, err := rewriteModel(body, modelCfg.BackendModel)
\tif err != nil {
        if finishPendingSemantic != nil && finishPendingSemantic() { return }''')
once('\treleaseCurrentWork := func() {\n\t\tif work != nil {', '''\treleaseCurrentWork := func() {
        if overlap != nil { overlap.cancel(context.Canceled) }
\t\tif work != nil {''')
once('\tdefer releaseCurrentWork()', '\treleaseOverlapWork = releaseCurrentWork\n\tdefer releaseCurrentWork()')
once('\t\tresp         *backend.Response\n\t\tsendErr      error\n', '')
once('\t\tdispatchElapsedMS := float64(time.Since(start).Microseconds()) / 1000', '''        if overlap != nil && overlap.ready() && finishPendingSemantic() { return }
\t\tdispatchElapsedMS := float64(time.Since(start).Microseconds()) / 1000''')
once('\t\tresp, sendErr = s.adapter.Do(sendCtx, endpointID, endpointURL, upstreamBody, req.Stream)', '''        if overlap != nil {
            calls, _ := fields["semantic_overlap_do_calls"].(int)
            fields["semantic_overlap_do_calls"] = calls + 1
            fields["semantic_overlap_attempt_backend_id"] = endpointID
        }
\t\tresp, sendErr = s.adapter.Do(sendCtx, endpointID, endpointURL, upstreamBody, req.Stream)
        if overlap != nil {
            actualDoStatus = 0
            if resp != nil { actualDoStatus = resp.StatusCode }
            actualDoError = sendErr
            actualDoFailure = (sendErr != nil && context.Cause(sendCtx) != errSemanticCacheWon && r.Context().Err() == nil) || actualDoStatus >= 500
            fields["semantic_overlap_do_return_elapsed_ns"] = time.Since(start).Nanoseconds()
            fields["semantic_overlap_returned_status"] = actualDoStatus
            if sendErr != nil { fields["semantic_overlap_do_error"] = sendErr.Error() }
        }''')
once('\n\t\t// 成功且状态码不需要重试：跳出。', '''
        // Decide cache provenance before writing any body or considering a retry.
        if finishPendingSemantic != nil && finishPendingSemantic() { return }
\t\t// 成功且状态码不需要重试：跳出。''')
path.write_text(source, encoding='utf-8', newline='\n')
