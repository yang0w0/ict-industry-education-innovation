"""Explicit serialized L3 control for the observed staged-core dependency."""
import copy,json,subprocess,time
from prepare import R,save
from run import Arm,PORTS,free_ports

def main():
    manifest=json.loads((R/'manifest.json').read_text('utf-8'))
    assert json.loads((R/'closed.json').read_text('utf-8'))['all_ports_free'] and free_ports()==PORTS
    for a in manifest['arms']:
        if a['name'] in ['M8_serial','B2']:continue
        assert json.loads((R/'runs'/a['name']/'receipt.json').read_text('utf-8'))['state']=='complete'
    seed=next(x for x in manifest['arms'] if x['name']=='M8_semantic')
    serial=copy.deepcopy(seed);serial.update(name='M8_serial',title='M8 语义缓存显式串行（legacy）',semantic=True,
        reference='B0',supplement=True,enabled=['cache','cache.l3'])
    end=copy.deepcopy(next(x for x in manifest['arms'] if x['name']=='B1'));end.update(name='B2',title='串行补测后的结束基线',supplement=True)
    cfg=json.loads((R/'configs/M8_semantic.json').read_text('utf-8'));cfg['cache']['l3']['execution_core']='legacy';cfg['cache']['l3']['overlap_upstream']=False
    save('configs/M8_serial.json',cfg);save('configs/B2.json',json.loads((R/'configs/B0.json').read_text('utf-8')))
    save('supplement-manifest.json',dict(reason='The staged coordinator can start and cancel origin work even with overlap_upstream=false; explicit serialized control is necessary.',
        observed_staged_cached_origin_requests=20,changed_field='cache.l3.execution_core: staged -> legacy',
        unchanged=['workload','four Mock curves','C128','60s','score .92/margin .08','query budget','dependencies','seed'],
        arms=[serial,end],prepared_unix=time.time()))
    for arm in [serial,end]:
        if not any(x['name']==arm['name'] for x in manifest['arms']):manifest['arms'].append(arm)
    save('manifest.json',manifest)
    for arm in [serial,end]:
        receipt=R/'runs'/arm['name']/'receipt.json'
        if receipt.exists():
            assert json.loads(receipt.read_text('utf-8'))['state']=='complete';continue
        check=subprocess.run([str(R/'bin/gateway.exe'),'-config',str(R/'configs'/(arm['name']+'.json')),'-routing',arm['mode'],'-check-config'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        (R/'configs'/(arm['name']+'-check.log')).write_bytes(check.stdout);assert check.returncode==0
        if not Arm(arm).execute():raise SystemExit(1)
    save('supplement-closed.json',dict(all_ports_free=free_ports()==PORTS))

if __name__=='__main__':main()
