"""Checkpoint fixture code, never promote syntax checks to native evidence."""
import hashlib
import json
from pathlib import Path

root=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
scripts=['run_partitioned_lifecycle.py','rectangle_oracle.py','qdrant_fault_proxy.py','seal_functional_gate.py']
receipt=dict(status='PREPARED_NOT_EXECUTED',script_sha256={name:sha(root/name) for name in scripts},
    validation='Python AST syntax only; no native Qdrant, gateway or oracle execution yet',
    code_version='v7-waterline/native Go; do not read unsealed activity into old tested artifacts',
    intended_checks=['two live gateway instances with separate Qdrant collections and owners',
        'real origin to profile to L3 hit, mixed HTTP/SSE, hit protection',
        'real H=.8 activation followed across maintenance cycles to L=.5 at capacity12',
        'foreign-owner and untagged markers unchanged; original cloned33000 collection count preserved',
        'deleted cold entry reaccess through a fresh process and complete source/learning path',
        'one process restarts while the other continues; owner metadata recovery and exact8s shutdown/queue0',
        'optional committed Qdrant PUT masked as503, actual metadata recovery failure, unready HIT publication prevented, then recovery'],
    limits=['shared-collection leader/lease/heat merge/crash takeover is NOT implemented or tested',
        'small native functional fixture with closed rectangle oracle; NOT performance, generalization or final independent workload evidence',
        'physical disk reclamation remains unproven'],
    next_commands=['python seal_functional_gate.py functional-test-fix-validation-02 v7-functional-probe',
        'python run_repository_e2e.py repository-e2e-04 v7-functional-probe',
        'python run_partitioned_lifecycle.py partitioned-native-01 --qualified v7-functional-probe',
        'python run_partitioned_lifecycle.py partitioned-fault-native-01 --qualified v7-functional-probe --inject-fault'],
    admission='Only after peer explicit release and no existing owned services; private clone, no original bank writes')
with (root/'NATIVE-FUNCTIONAL-PREPARED.json').open('x',encoding='utf-8') as stream:json.dump(receipt,stream,indent=2,ensure_ascii=False)
p=root/'search-state.json'
state=json.loads(p.read_text(encoding='utf-8'))
state['prepared_native_fixtures']='NATIVE-FUNCTIONAL-PREPARED.json; syntax only, not executed'
state['next_action']='Peer live combination-target-01 driver PID612 owns current window. After explicit return: seal/test adaptive P1 and full run-all; run native partitioned lifecycle first without faults, then controlled persistence-failure case. Continue real parameter candidates thereafter.'
p.write_text(json.dumps(state,indent=2,ensure_ascii=False),encoding='utf-8')
print('prepared functional cases checkpointed; native evidence remains NOT_RUN')
