"""Separate observer-enabled 60s runs; never substitute for isolated measurements."""
import copy, json, subprocess, time
from prepare import R, save
from run import Arm, PORTS, free_ports

def main():
    closed=json.loads((R/'closed.json').read_text('utf-8'))
    assert closed['all_ports_free'] and free_ports()==PORTS
    manifest=json.loads((R/'manifest.json').read_text('utf-8'))
    for a in manifest['arms']:
        receipt=json.loads((R/'runs'/a['name']/'receipt.json').read_text('utf-8'))
        assert receipt['state']=='complete'
    arms=[]
    for original in ['B0','M7','M8_serial']:
        base=next(x for x in manifest['arms'] if x['name']==original)
        arm=copy.deepcopy(base);arm.update(name='P_'+original,title=base['title']+'（独立分段诊断）',
            diagnostic_phases=True,semantic=original in ['M8_semantic','M8_serial'],primary_arm=original,
            enabled=base['enabled']+['phase_observer','access_log_for_diagnostics'])
        cfg=json.loads((R/'configs'/(original+'.json')).read_text('utf-8'))
        cfg['metrics']['latency_phases']=dict(enabled=True,capacity=8192,slow_fraction=.01)
        cfg['logging']=dict(level='info',access_log=True)
        if original=='M7':cfg['routing']['log_decisions']=True
        save('configs/'+arm['name']+'.json',cfg);arms.append(arm)
    save('diagnostic-manifest.json',dict(arms=arms,concurrency=32,dispatch_seconds=60,
        purpose='Gateway monotonic phase attribution only; metrics excluded from the primary improvement table.',
        instruments='Existing phase observer, access logs, Mock stage timing response header; P_M7 includes routing decision logs; no production source edits.'))
    for arm in arms:
        p=R/'runs'/arm['name']/'receipt.json'
        if p.exists():
            assert json.loads(p.read_text('utf-8'))['state']=='complete';continue
        check=subprocess.run([str(R/'bin/gateway.exe'),'-config',str(R/'configs'/(arm['name']+'.json')),'-routing',arm['mode'],'-check-config'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        (R/'configs'/(arm['name']+'-check.log')).write_bytes(check.stdout)
        assert check.returncode==0
        if not Arm(arm).execute():raise SystemExit(1)
    save('diagnostics-closed.json',dict(all_ports_free=free_ports()==PORTS))

if __name__=='__main__':main()
