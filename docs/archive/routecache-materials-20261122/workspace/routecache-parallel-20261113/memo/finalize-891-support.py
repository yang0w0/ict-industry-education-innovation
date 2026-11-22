"""Offline completion of private891 measurement hooks; no native imports."""
import ast,pathlib
R=pathlib.Path(__file__).resolve().parent/'native-plan-v13-891-01'
def once(s,a,b):
    assert s.count(a)==1,(a,s.count(a))
    return s.replace(a,b,1)
src=R.parent/'analyze_v11_native_plan.py';lines=src.read_text(encoding='utf-8').splitlines(keepends=True)
node=next(n for n in ast.parse(''.join(lines)).body if isinstance(n,ast.FunctionDef) and n.name=='cpu_interval_bounds')
s='"""Copied pure CPU interval bounds; no service imports or old-plan reads."""\n'+''.join(lines[node.lineno-1:node.end_lineno])+'\n'
s=s.replace("max((sum(p['rss_bytes'] for p in s['processes'] if p['role']==role) for s in samples),default=0)","max((sum(p['rss_bytes'] for p in s['processes'] if p['role']==role) for s in samples if any(p['role']==role for p in s['processes'])),default=None)")
(R/'support/cpu_bounds891.py').write_text(s,encoding='utf-8')
p=R/'support/driver.py';s=p.read_text(encoding='utf-8')
s=once(s,'initial_bank_hashes=bank_hashes(template)','initial_bank_hashes=bank_hashes(template)\nassert initial_bank_hashes==a.read(Path(__file__).resolve().parents[1]/"BANK-FILES-SHA256.json"),"frozen initial bank changed"')
s=once(s,"            summary=a.analyze_arm(arm,face,{row['session_id']:row for row in a.rows(arm/'labels.jsonl')})","            summary=a.analyze_arm(arm,face,{row['session_id']:row for row in a.rows(arm/'labels.jsonl')})\n            from analysis891 import analyze\n            analyze(arm)")
old="""                    try:
                        with httpx.Client(trust_env=False,timeout=.2) as client:
                            response=client.get(a.h.BASE+'/debug/cache',headers={'Authorization':'Bearer '+a.h.KEY})
                            if response.status_code==200:
                                value=response.json().get('semantic_l3',{})
                                observations.write(json.dumps(dict(unix=time.time(),monotonic_ns=time.monotonic_ns(),
                                    lifecycle=value.get('lifecycle'),rpc=value.get('rpc'),
                                    vectorwarm={k:v for k,v in value.items() if k.startswith('vectorwarm_')}))+'\\n')
                                observations.flush()
                    except httpx.HTTPError:pass
"""
new="""                    probe=dict(unix=time.time(),monotonic_ns=time.monotonic_ns(),ok=False)
                    try:
                        with httpx.Client(trust_env=False,timeout=.2) as client:
                            response=client.get(a.h.BASE+'/debug/cache',headers={'Authorization':'Bearer '+a.h.KEY})
                            probe['http_status']=response.status_code
                            if response.status_code==200:
                                value=response.json().get('semantic_l3',{})
                                probe.update(ok=True,lifecycle=value.get('lifecycle'),rpc=value.get('rpc'),
                                    vectorwarm={k:v for k,v in value.items() if k.startswith('vectorwarm_')})
                    except (httpx.HTTPError,ValueError) as error:probe['error']=repr(error)
                    probe['end_monotonic_ns']=time.monotonic_ns()
                    observations.write(json.dumps(probe)+'\\n');observations.flush()
"""
s=once(s,old,new);ast.parse(s);p.write_text(s,encoding='utf-8')
p=R/'support/local_compare.py';s=p.read_text(encoding='utf-8')
s=once(s,"receipt['initial_status']=cluster.status();cache_before=gateway.stats();save(folder/'cache-before.json',cache_before)","receipt['initial_status']=cluster.status();rpc_before_begin=time.monotonic_ns();cache_before=gateway.stats();rpc_before_end=time.monotonic_ns();save(folder/'cache-before.json',cache_before)")
s=once(s,"cache=gateway.stats();save(folder/'cache-after.json',cache)","rpc_after_begin=time.monotonic_ns();cache=gateway.stats();rpc_after_end=time.monotonic_ns();save(folder/'cache-after.json',cache)\n        save(folder/'RPC-SNAPSHOTS.json',dict(before_begin_ns=rpc_before_begin,before_end_ns=rpc_before_end,after_begin_ns=rpc_after_begin,after_end_ns=rpc_after_end,basis='Actual client-attempt envelope after warm and before shutdown; includes failed/canceled attempts. Shutdown work after this live snapshot remains UNKNOWN.'))")
s=once(s,"body_origin_node=node,output_units=units,content_events=events,","body_origin_node=node,output_units=units,content_events=events,\n        full_request_receive_tpot_ms=(last-first)/1e6/(units-1) if finite(first) and finite(last) and finite(units) and units>1 else None,")
ast.parse(s);p.write_text(s,encoding='utf-8')
print('Frozen-bank, probe success/failure, actual RPC envelope and full-request TPOT hooks prepared.')
