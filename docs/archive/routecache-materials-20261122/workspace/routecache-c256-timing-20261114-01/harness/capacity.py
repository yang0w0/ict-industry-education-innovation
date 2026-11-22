"""Bounded direct simulator status observer and exact client interval sweep."""
import collections,json,threading,time
from pathlib import Path
import base as c
class Monitor:
    def __init__(self,root):
        self.root=root;self.stop_event=threading.Event();self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def run(self):
        with (self.root/'backend-capacity.jsonl').open('x',encoding='utf-8') as f:
            while not self.stop_event.is_set():
                began=time.perf_counter_ns();row=dict(start_perf_ns=began,replicas=[],errors=[])
                for port in c.PORTS[:4]:
                    try:row['replicas'].append(dict(port=port,status=c.h.get(port,'/admin/status'),at_perf_ns=time.perf_counter_ns()))
                    except BaseException as err:row['errors'].append(dict(port=port,error=repr(err)))
                row['end_perf_ns']=time.perf_counter_ns();f.write(json.dumps(row,separators=(',',':'))+'\n');f.flush()
                self.stop_event.wait(max(0,1-(time.perf_counter_ns()-began)/1e9))
    def close(self):
        self.stop_event.set();self.thread.join(timeout=15);assert not self.thread.is_alive(),'capacity observer not joined'
def analyze(root):
    path=root/'raw/requests.jsonl';rows=[json.loads(l) for l in path.read_text('utf-8').splitlines()] if path.exists() else []
    events=[]
    for r in rows:events.extend([(r['start_perf_ns'],1),(r['end_perf_ns'],-1)])
    events.sort(key=lambda v:(v[0],v[1]));hist=collections.Counter();running=peak=0;last=events[0][0] if events else None;curve=[]
    for stamp,delta in events:
        if last is not None:hist[running]+=(stamp-last)/1e9
        running+=delta;assert running>=0;peak=max(peak,running);curve.append(dict(perf_ns=stamp,inflight=running));last=stamp
    assert running==0
    samples=[json.loads(l) for l in (root/'backend-capacity.jsonl').read_text('utf-8').splitlines()] if (root/'backend-capacity.jsonl').exists() else []
    # Restrict reported load snapshots to the native client receive window; all raw kept.
    lo=min((r['start_perf_ns'] for r in rows),default=None);hi=max((r['end_perf_ns'] for r in rows),default=None)
    load=[s for s in samples if lo is not None and s['start_perf_ns']<=hi and s['end_perf_ns']>=lo]
    gpu={}
    for name in ('gpu-0','gpu-1'):
        summaries=[]
        for s in load:
            ss=[r['status'] for r in s['replicas'] if r['status']['gpu_id']==name]
            if len(ss)!=2:continue
            summaries.append(dict(running=sum(r['running'] for r in ss),waiting=sum(r['waiting'] for r in ss),inflight=sum(r['inflight'] for r in ss),cache_used_bytes=sum(r['cache_used_bytes'] for r in ss),pending_output_units=sum(r['pending_output_units'] for r in ss),busy_ratio=max(r['gpu_busy_ratio_last_second'] for r in ss)))
        gpu[name]={k:c.metrics(s[k] for s in summaries) for k in ('running','waiting','inflight','cache_used_bytes','pending_output_units','busy_ratio')}
    seconds=sum(hist.values());out=dict(client_requests_with_intervals=len(rows),client_peak_inflight=peak,client_mean_inflight_receive_window=sum(n*sec for n,sec in hist.items())/seconds if seconds else None,seconds_at_client_inflight={str(k):v for k,v in sorted(hist.items())},all_original_inflight_intervals_preserved=True,backend_status_samples_all=len(samples),backend_status_samples_in_client_window=len(load),backend_status_errors=sum(len(s['errors']) for s in samples),per_GPU=gpu,snapshot_span_ms=c.metrics((s['end_perf_ns']-s['start_perf_ns'])/1e6 for s in load),limitations='1Hz sequential backend observations, not globally atomic. Sibling busy signal uses max, never summed. New observer overhead unqualified; C32 is historical cross-batch only.',raw_error_or_incomplete_n=sum(not r.get('success',False) for r in rows),missing_first_content_n=sum(r.get('TTFT_ms') is None for r in rows))
    (root/'client-inflight-curve.json').write_text(json.dumps(curve),encoding='utf-8');(root/'capacity-summary.json').write_text(json.dumps(out,indent=2),encoding='utf-8');return out
