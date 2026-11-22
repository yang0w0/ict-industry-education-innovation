from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "src" / "internal" / "cache"
replace = {}
originals = json.loads((HERE / "source-sha256.json").read_text(encoding="utf-8"))


def edit(name, edits):
    path = SOURCE / name
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != originals[name]:
        raise ValueError(f"{name}: source SHA-256 does not match this overlay")
    source = raw.decode("utf-8").replace("\r\n", "\n")
    for old, new in edits:
        if source.count(old) != 1:
            raise ValueError(f"{name}: missing or ambiguous anchor {old!r}")
        source = source.replace(old, new)
    target = HERE / name
    target.write_text(source, encoding="utf-8", newline="\n")
    replace[str(path)] = str(target)


edit("semantic_stage1.go", [
    ("type indexedEntry struct {", """// Only a narrowed, completed Stage1 plan supplies this scope.
type stage1RefreshScope struct {
	index    *semanticIndex
	revision uint64
	slots    map[string]string
}

type stage1RefreshInsertion struct {
	index    *semanticIndex
	revision uint64
	entry    indexedEntry
}

// A final slot mismatch alone is insufficient: PostingFanout is checked before
// the final slot gate. Require exclusion from the earlier hard intersection.
func stage1RefreshExcludes(query, entry map[string]string) bool {
	for _, kind := range stage1RestrictKindOrder {
		if want, restricted := query[kind]; restricted {
			if got, present := entry[kind]; !present || want != got {
				return true
			}
		}
	}
	return false
}

type indexedEntry struct {"""),
    ("\tgeneration          uint64\n", "\tgeneration          uint64\n\trevision            uint64 // Changes on every published index mutation.\n"),
    ("\tx.order = order\n\tx.generation++", "\tx.order = order\n\tx.generation++\n\tx.revision++"),
    ("\tx.order, x.ready, x.refreshedAt = next.order, next.ready, next.refreshedAt", "\tx.order, x.ready, x.refreshedAt = next.order, next.ready, next.refreshedAt\n\tx.revision++"),
    ("\tx.generation++\n\tx.entries = make", "\tx.generation++\n\tx.revision++\n\tx.entries = make"),
    ("""func (x *semanticIndex) add(e semanticEntry) {
	if x == nil || e.ID == "" {
		return
	}
	e.guardedIntegerProof = x.guardedIntegerProof
	entry := semanticIndexedEntry(e)
	x.mu.Lock()
	defer x.mu.Unlock()
	x.addIndexedLocked(entry)
}""", """// Return publication evidence only for an insertion into a complete, fresh
// index that stayed complete. Replacements and index eviction are ambiguous.
func (x *semanticIndex) add(e semanticEntry) stage1RefreshInsertion {
	if x == nil || e.ID == "" {
		return stage1RefreshInsertion{}
	}
	e.guardedIntegerProof = x.guardedIntegerProof
	entry := semanticIndexedEntry(e)
	x.mu.Lock()
	defer x.mu.Unlock()
	_, existed := x.entries[entry.id]
	x.addIndexedLocked(entry)
	x.revision++
	if existed || !x.ready || time.Since(x.refreshedAt) > x.opts.IndexRefresh {
		return stage1RefreshInsertion{}
	}
	return stage1RefreshInsertion{index: x, revision: x.revision, entry: entry}
}"""),
    ("func (x *semanticIndex) plan(q semanticEntry) stage1Plan {", """func (x *semanticIndex) plan(q semanticEntry) stage1Plan {
	return x.planWithRefreshScope(q, nil)
}

func (x *semanticIndex) planWithRefreshScope(q semanticEntry, refreshScope *stage1RefreshScope) stage1Plan {"""),
    ("\tplan.Elapsed = time.Since(start)\n\treturn plan", """	plan.Elapsed = time.Since(start)
	if refreshScope != nil {
		*refreshScope = stage1RefreshScope{index: x, revision: x.revision, slots: q.Slots}
	}
	return plan"""),
])

edit("semantic.go", [
    ("""		if s.opts.Stage1.stage1Enabled() {
			s.index.add(e)
			s.cacheVectors.add(e, s.opts, vectorGeneration)
		}
		s.searchFlights.refreshProfileEntry(s.opts.GracefulProfileSearchRefresh, e)""", """		var insertion stage1RefreshInsertion
		if s.opts.Stage1.stage1Enabled() {
			insertion = s.index.add(e)
			s.cacheVectors.add(e, s.opts, vectorGeneration)
		}
		if s.opts.Eviction.Enabled || e.LifecycleOwner != "" || e.LifecycleGroup != "" {
			insertion = stage1RefreshInsertion{}
		}
		s.searchFlights.refreshProfileEntry(s.opts.GracefulProfileSearchRefresh, e, insertion)"""),
    ("\tplan := s.index.plan(q)\n\tif trace != nil", "\tvar refreshScope stage1RefreshScope\n\tplan := s.index.planWithRefreshScope(q, &refreshScope)\n\tif trace != nil"),
    ("maxInt(s.opts.DenseCandidates, s.opts.SparseCandidates), plan.CandidateIDs, vector)", "maxInt(s.opts.DenseCandidates, s.opts.SparseCandidates), plan.CandidateIDs, vector, refreshScope)"),
    ("observation *SemanticDependencyObservation) (found semanticSearchOutcome, resultErr error) {", "observation *SemanticDependencyObservation, plannedScope ...stage1RefreshScope) (found semanticSearchOutcome, resultErr error) {"),
    ("""		retrying := false
		reset := s.searchFlights.resetEpoch()""", """		retrying := false
		var scope stage1RefreshScope
		if len(plannedScope) == 1 {
			scope = plannedScope[0]
		}
		reset := s.searchFlights.resetEpoch()"""),
    ("s.searchFlights.runObserved(ctx, s.opts, store, q, vector, limit, ids, observation, s.vectorSearchAdmission())", "s.searchFlights.runObservedScoped(ctx, s.opts, store, q, vector, limit, ids, observation, scope, s.vectorSearchAdmission())"),
    ("""			if !retrying && s.opts.lookupQueryBudget() > 0 {""", """			scope = stage1RefreshScope{} // Only the original Stage1 plan can avoid a restart.
			if !retrying && s.opts.lookupQueryBudget() > 0 {"""),
])

edit("semantic_search_flight.go", [
    ('\t"math"\n', '\t"math"\n\t"slices"\n'),
    ("\trefreshed       bool\n", """	refreshed       bool
	ids             []string
	refreshSlots    []map[string]string
	scopeIndex      *semanticIndex
	scopeRevision   uint64
	scopedWrite     bool
"""),
    ("\nvar errSemanticSearchRefresh", "\nconst maxSemanticSearchRefreshCallers = 32\n\nvar errSemanticSearchRefresh"),
    ("""func (f *semanticSearchFlights) runObserved(ctx context.Context, opts SemanticOptions, store *qdrantSemanticStore, q semanticEntry, vector []float64, limit int, ids []string, observation *SemanticDependencyObservation, admission ...semanticDependencyAdmission) (result""",
     """func (f *semanticSearchFlights) runObserved(ctx context.Context, opts SemanticOptions, store *qdrantSemanticStore, q semanticEntry, vector []float64, limit int, ids []string, observation *SemanticDependencyObservation, admission ...semanticDependencyAdmission) (semanticSearchOutcome, error) {
	return f.runObservedScoped(ctx, opts, store, q, vector, limit, ids, observation, stage1RefreshScope{}, admission...)
}

func (f *semanticSearchFlights) runObservedScoped(ctx context.Context, opts SemanticOptions, store *qdrantSemanticStore, q semanticEntry, vector []float64, limit int, ids []string, observation *SemanticDependencyObservation, scope stage1RefreshScope, admission ...semanticDependencyAdmission) (result"""),
    ("fence: semanticFenceKey(q)}", """fence: semanticFenceKey(q), ids: slices.Clone(ids)}
		if opts.GracefulProfileSearchRefresh && len(ids) != 0 {
			call.refreshSlots = make([]map[string]string, 0, 1)
			call.scopeIndex, call.scopeRevision = scope.index, scope.revision
		}"""),
    ("\tcall.waiters++", """	// Retain proof for every admitted caller until delivery ends. A missing
	// proof or an oversized cohort permanently disables the exception.
	if call.refreshSlots != nil {
		if scope.index == nil || scope.index != call.scopeIndex || scope.revision != call.scopeRevision ||
			len(scope.slots) == 0 || len(call.refreshSlots) >= maxSemanticSearchRefreshCallers {
			call.refreshSlots = nil
		} else {
			call.refreshSlots = append(call.refreshSlots, cloneStringMap(scope.slots))
		}
	}
	call.waiters++"""),
    ("""		ids = append([]string(nil), ids...)
		go f.work(workCtx, store, q, vector, limit, ids,""", """		go f.work(workCtx, store, q, vector, limit, call.ids,"""),
    ("""		reset := call.resetGeneration != f.resetGeneration
		f.mu.Unlock()
		if !current {""", """		reset := call.resetGeneration != f.resetGeneration
		scopedWrite, revision := call.scopedWrite, call.scopeRevision
		f.mu.Unlock()
		if current && scopedWrite {
			current = false
			if call.err == nil {
				// Honor the real planner's current freshness, fanout and budget
				// gates even when the inserted point itself was hard-excluded.
				plan := scope.index.plan(q)
				if err := ctx.Err(); err != nil {
					return semanticSearchOutcome{}, err
				}
				f.mu.Lock()
				scope.index.mu.RLock()
				reset = call.resetGeneration != f.resetGeneration
				current = key.generation == f.generation && !call.refreshed &&
					revision == call.scopeRevision && revision == scope.index.revision &&
					plan.Verdict == stage1Candidates && slices.Equal(call.ids, plan.CandidateIDs)
				scope.index.mu.RUnlock()
				f.mu.Unlock()
			}
		}
		if !current {"""),
    ("func (f *semanticSearchFlights) refreshProfileEntry(graceful bool, entry semanticEntry) {", "func (f *semanticSearchFlights) refreshProfileEntry(graceful bool, entry semanticEntry, insertion ...stage1RefreshInsertion) {"),
    ("""		if call.fence == fence {
			call.refreshed = true
			if !graceful {
				call.cancel()
			}
		}""", """		if call.fence != fence {
			continue
		}
		if graceful && !call.refreshed && len(insertion) == 1 && insertion[0].entry.id == entry.ID &&
			call.excludesRefreshInsertion(insertion[0]) {
			call.scopeRevision = insertion[0].revision
			call.scopedWrite = true
			continue
		}
		call.refreshed = true
		if !graceful {
			call.cancel()
		}"""),
    ("""		delete(f.flights, key)
		if graceful {""", """		// Seal at each publication as before. A later caller must never join
		// an RPC whose skipped writes were assessed without that caller.
		delete(f.flights, key)
		if graceful {"""),
    ("func (f *semanticSearchFlights) invalidate(reset bool) {", """func (call *semanticSearchFlight) excludesRefreshInsertion(insertion stage1RefreshInsertion) bool {
	// A gap can hide an index replacement or a write whose notification has
	// not arrived. Only a contiguous sequence of proved mutations can survive.
	if insertion.entry.id == "" || insertion.index != call.scopeIndex ||
		insertion.revision != call.scopeRevision+1 || len(call.refreshSlots) == 0 ||
		slices.Contains(call.ids, insertion.entry.id) {
		return false
	}
	for _, slots := range call.refreshSlots {
		if !stage1RefreshExcludes(slots, insertion.entry.slots) {
			return false
		}
	}
	return true
}

func (f *semanticSearchFlights) invalidate(reset bool) {"""),
])

test_name = "semantic_vector_refresh_scope_test.go"
replace[str(SOURCE / test_name)] = str(HERE / test_name)
(HERE / "overlay.json").write_text(json.dumps({"Replace": replace}, indent=2) + "\n", encoding="utf-8")
