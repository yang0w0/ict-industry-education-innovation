"""Apply the startup opt-out to both speculative starts in the frozen parent."""


def gate_speculation(source):
    changes = (
        ('var deferPlanningRerank = os.Getenv("ROUTECACHE_PLANNING_DEFER_RERANK") == "1"\n',
         'var deferPlanningRerank = os.Getenv("ROUTECACHE_PLANNING_DEFER_RERANK") == "1"\n'
         'var rerankNoSpeculation = os.Getenv("ROUTECACHE_RERANK_NO_SPECULATION") == "1"\n'),
        ('\tallowSpeculation := (s.sem == nil || cap(s.sem) > 1) && (!planningOK || !deferPlanningRerank)\n',
         '\tallowSpeculation := !rerankNoSpeculation && (s.sem == nil || cap(s.sem) > 1) && (!planningOK || !deferPlanningRerank)\n'),
    )
    for before, after in changes:
        if source.count(before) != 1:
            raise ValueError(f"Frozen speculation anchor differs: {before.strip()}")
        source = source.replace(before, after, 1)
    return source


PATCHES = {"semantic.go": gate_speculation}
