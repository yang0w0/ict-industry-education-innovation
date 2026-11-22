"""Prepare a private M13 timing observer; never start services or change old files."""
import hashlib,json,shutil
from pathlib import Path

ROOT=Path(__file__).resolve().parent
TEAM=ROOT.parent/'routecache-supervisor-20261114-01'
PARENT=TEAM/'member-validation/attempt-02/source/services/mock-backend/shared-gpu'
SOURCE=ROOT/'source'
SOURCE.mkdir(exist_ok=False)
manifest={}
for p in PARENT.glob('*.go'):
    shutil.copy2(p,SOURCE/p.name)
    manifest[p.name]=hashlib.sha256(p.read_bytes()).hexdigest()
engine=SOURCE/'engine.go';s=engine.read_text('utf-8')
old='\tdroppedLogs int64\n';assert s.count(old)==1;s=s.replace(old,old+'\ttimingTrace *iterationTrace\n')
old='\tworkStarted time.Time\n';assert s.count(old)==1;s=s.replace(old,old+'\ttraceRows []iterationRecord\n\ttraceDropped int\n')
old='\tif err != nil {\n\t\tstage["status"] = "cancelled_or_incomplete"\n\t}'
assert s.count(old)==1
s=s.replace(old,old+'\n\tif c.timingTrace != nil {\n\t\tstage["diag_submitted_ns"] = c.traceNS(request.submitted)\n\t\tstage["diag_admitted_ns"] = c.traceNS(request.admitted)\n\t\tstage["diag_first_content_ns"] = c.traceNS(request.firstToken)\n\t\tstage["diag_finished_ns"] = c.traceNS(request.finished)\n\t}')
start=s.index('func (c *Cluster) runGPU(');end=s.index('\nfunc (c *Cluster) busyRatioLocked',start)
original=s[start:end];(ROOT/'original-runGPU.txt').write_text(original,encoding='utf-8')
new='''func (c *Cluster) runGPU(gpu *gpuState) {
    defer c.wg.Done()
    for {
        observed := c.timingTrace != nil
        var begin, acquired, planned, waitBegin, waitEnd, relocked time.Time
        var record iterationRecord
        if observed { begin = c.clock.Now() }
        c.mu.Lock()
        if c.ctx.Err() != nil { c.mu.Unlock(); return }
        if observed { acquired = c.clock.Now() }
        a, _ := c.planGPULocked(gpu)
        if a == nil {
            c.mu.Unlock()
            select { case <-c.ctx.Done(): return; case <-gpu.wake: continue }
        }
        if observed {
            planned = c.clock.Now()
            record.Replica = a.replica.profile.ID
            record.PlannedNS = a.duration.Nanoseconds()
            record.DecodeSequences = len(a.decode)
            for _, work := range a.prefill { record.PrefillUnits += work.units }
            for _, replica := range gpu.replicas { record.Running += len(replica.active); record.Waiting += len(replica.pending) }
        }
        start := c.clock.Now()
        gpu.working = true
        gpu.workStarted = start
        c.mu.Unlock()
        if observed { waitBegin = c.clock.Now() }
        err := c.clock.Wait(c.ctx, a.duration)
        if observed { waitEnd = c.clock.Now() }
        c.mu.Lock()
        if observed { relocked = c.clock.Now() }
        end := c.clock.Now()
        gpu.working = false
        gpu.busy = append(gpu.busy, busyInterval{start, end})
        cutoff := end.Add(-time.Second)
        first := 0
        for first < len(gpu.busy) && gpu.busy[first].end.Before(cutoff) { first++ }
        gpu.busy = append(gpu.busy[:0], gpu.busy[first:]...)
        if err == nil { c.commitLocked(a) }
        c.mu.Unlock()
        if observed {
            finished := c.clock.Now()
            record.BeginNS = c.traceNS(begin)
            record.WaitBeginNS = c.traceNS(waitBegin)
            record.WaitEndNS = c.traceNS(waitEnd)
            record.EndNS = c.traceNS(finished)
            record.InitialLockNS = acquired.Sub(begin).Nanoseconds()
            record.PlanNS = planned.Sub(acquired).Nanoseconds()
            record.ActualWaitNS = waitEnd.Sub(waitBegin).Nanoseconds()
            record.RelockNS = relocked.Sub(waitEnd).Nanoseconds()
            record.CommitNS = finished.Sub(relocked).Nanoseconds()
            record.Canceled = err != nil
            if len(gpu.traceRows) < c.timingTrace.limit { gpu.traceRows = append(gpu.traceRows, record) } else { gpu.traceDropped++ }
        }
        if err != nil { return }
    }
}
'''
s=s[:start]+new+s[end:];engine.write_text(s,encoding='utf-8')
p=SOURCE/'main.go';s=p.read_text('utf-8');s=s.replace('func run() error {','func run() (runErr error) {',1)
needle='\tflag.Parse()';assert s.count(needle)==1
s=s.replace(needle,'\ttracePath := flag.String("iteration-trace", "", "private diagnostic JSONL, written after shutdown; empty disables")\n\ttraceLimit := flag.Int("iteration-trace-cap", 50000, "maximum in-memory records per GPU")\n'+needle)
needle='\tdefer c.Close()';assert s.count(needle)==1
s=s.replace(needle,'\tif *tracePath != "" { if err := c.configureIterationTrace(*tracePath, *traceLimit); err != nil { c.Close(); return err } }\n\tdefer func() { c.Close(); if err := c.writeIterationTrace(); runErr == nil { runErr = err } }()')
p.write_text(s,encoding='utf-8')
(ROOT/'parent-manifest.json').write_text(json.dumps(dict(parent=str(PARENT),files=manifest),indent=2)+'\n',encoding='utf-8')
print(json.dumps(dict(source=str(SOURCE),parent_files=len(manifest),old_sources_untouched=True)))
