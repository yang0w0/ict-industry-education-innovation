"""Apply the isolated R3 writeback and Stage1 provenance overlay."""


def replace(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"Frozen r2 source anchor changed: {before!r}")
    return source.replace(before, after, 1)


def patch_profile(source):
    source = replace(source, """	generation, revision := s.index.refreshEpoch()
	var entries []semanticEntry
""", """	if planningPointLookup && s.opts.SourceCorroboration {
		finish := s.index.beginPlanningRefresh()
		defer finish()
	}
	generation, revision := s.index.refreshEpoch()
	var entries []semanticEntry
""")
    source = replace(source, """		store, scoped := s.immediateRefreshStore()
		var err error
""", """		store, scoped := s.immediateRefreshStore()
		var err error
		planningIndexPublished := false
""")
    source = replace(source, """			err = store.put(writeCtx, e, ack)
			var insertion stage1RefreshInsertion
			if err == nil {
				insertion = s.index.add(e)
			}
""", """			err = store.put(writeCtx, e, ack)
			hint := s.planningSourceAfterPut(writeCtx, task.in, e, ack, err)
			var insertion stage1RefreshInsertion
			if err == nil {
				insertion = s.index.addPlanning(e, hint)
			}
""")
    source = replace(source, """			s.searchFlights.refreshProfileEntry(false, e, insertion)
		} else {
			err = s.store.Put(writeCtx, e)
""", """			s.searchFlights.refreshProfileEntry(false, e, insertion)
		} else if points, ok := s.store.(*qdrantSemanticStore); ok && planningPointLookup &&
			s.opts.SourceCorroboration && s.opts.Stage1.stage1Enabled() {
			ack := &qdrantProfileAcknowledgment{}
			err = points.put(writeCtx, e, ack)
			hint := s.planningSourceAfterPut(writeCtx, task.in, e, ack, err)
			if err == nil {
				// Publish the acknowledged local metadata under the profile
				// gate so that Reset cannot split the proof and insertion.
				s.index.addPlanning(e, hint)
				planningIndexPublished = true
			}
		} else {
			err = s.store.Put(writeCtx, e)
""")
    return replace(source, """			if !scoped {
				s.index.add(e)
			}
			s.cacheVectors.add""", """			if !scoped && !planningIndexPublished {
				s.index.add(e)
			}
			s.cacheVectors.add""")


def patch_stage1(source):
    source = replace(source, "type stage1Plan struct {\n",
                     "type stage1Plan struct {\n\tplanningRevision uint64\n")
    source = replace(source, "type indexedEntry struct {\n",
                     "type indexedEntry struct {\n\tplanningSource *planningSourceHint\n")
    source = replace(source, "type semanticIndex struct {\n",
                     "type semanticIndex struct {\n\tplanningEpoch uint64\n\tplanningRefreshes int\n")
    source = replace(source, """func (x *semanticIndex) add(e semanticEntry) stage1RefreshInsertion {
	if x == nil""", """func (x *semanticIndex) add(e semanticEntry) stage1RefreshInsertion {
	return x.addPlanning(e, nil)
}

func (x *semanticIndex) addPlanning(e semanticEntry, hint *planningSourceHint) stage1RefreshInsertion {
	if x == nil""")
    source = replace(source, """	_, existed := x.entries[entry.id]
	x.addIndexedLocked(entry)
""", """	_, existed := x.entries[entry.id]
	if hint != nil && x.planningRefreshes == 0 {
		hint.epoch = x.planningEpoch
		entry.planningSource = hint
	}
	x.addIndexedLocked(entry)
""")
    source = replace(source, """			next.addIndexedLocked(entry)
""", """			// Reusable postings do not establish the origin and answer
			// identity of a point observed by a scroll.
			entry.planningSource = nil
			next.addIndexedLocked(entry)
""")
    return replace(source, """	return x.planLocked(q, refreshScope, start)
""", """	plan := x.planLocked(q, refreshScope, start)
	plan.planningRevision = x.revision
	return plan
""")
