"""Grant the already-sealed old-version diagnostic without opening blind data."""
import json
import socket
import time
import psutil
import benchlib as b

r=b.ROOT;h=r.parent/'routecache-parallel-20261113/holdout'
b.require_no_parallel_jobs()
assert b.a.read(r/'performance-window.json')['state']=='RELEASED'
assert b.a.read(r.parent/'routecache-origin-routing-goal-20261113-01/performance-window.json')['state']=='RELEASED'
busy=[]
for p in psutil.process_iter():
    try:
        if p.name().lower() in {'go.exe','compile.exe','link.exe','gateway.exe','qdrant.exe','llama-server.exe','cache.test.exe','mock-backend.exe'}:
            busy.append(dict(pid=p.pid,name=p.name(),cwd=p.cwd()))
    except psutil.NoSuchProcess:pass
assert not busy,json.dumps(busy,ensure_ascii=True)
seal=h/'native/NATIVE-SEAL.json'
s=b.a.read(seal)
assert s['request']=='holdout-native-v1' and s['sealed_before_native_requests']
source='3abed1fb949873c15c65d8723bb68ab4a32b4589538a53fee2d79bfc4706f8f3'
binary='a5fe0bc09ae6a2456d6fb9dba8425e332b7c4288ae23e7ad925d154e80c5673b'
assert b.a.sha(h/'candidates/native-v7-G0-v1/source.zip')==source
assert b.a.sha(h/'candidates/native-v7-G0-v1/gateway.exe')==binary
ports=[48090,48111,48115,48181,48182,48333,48334]
for port in ports:
    with socket.socket() as sock:sock.bind(('127.0.0.1',port))
prior=r.parent/'routecache-parallel-20261113/e2e/versions/final-minimal-v11-05/WINDOW-RETURN.json'
assert b.a.read(prior)['state']=='RELEASED'
now=time.time()
g=dict(state='GRANTED',request='holdout-native-v1',granted_by_thread='01a1d1f8-f6c1-7b43-888b-d54d3aba4a66',
    recipient='01a1d356-92d1-73a1-8ba1-1f6913b38eda',run='native-v7-01',single_use=True,
    not_before_unix=now,expires_unix=now+1800,request_initiation_budget_seconds=900,max_seconds=1050,expected_seconds=900,
    native_seal_sha256=b.a.sha(seal),request_sha256=b.a.sha(h/'WINDOW-REQUEST-native-01.md'),ports=ports,
    source_zip_sha256=source,binary_sha256=binary,prior_actual_return=dict(path=str(prior),sha256=b.a.sha(prior)),
    scope='One frozen v7 G0/guard C1 correctness diagnostic,60seeds+576readonly each; no retuning/product writes/performance. Root never reads private questions/GT/generator.',
    return_rule='Keep owned until actual native/ports terminal, seed+readonly DB and zero writes/8second drain audited. Record external overlaps and all errors/timeouts, no self-extension/retest. Publish only public method/count/receipt.')
ticket=r/'analysis/window-holdout-native-v7-01.json'
b.save(ticket,g)
(r/'delegated-window.json').write_text(json.dumps(dict(state='GRANTED',owner='holdout-native-v7',grant=str(ticket),grant_sha256=b.a.sha(ticket),timestamp_unix=now,
    rule='Root no Go/native/heavy until actual holdout return; only light preparation, never open private blind questions/GT/generator.'),indent=2),encoding='utf-8')
print(json.dumps(dict(grant=str(ticket),sha256=b.a.sha(ticket)),ensure_ascii=True))
