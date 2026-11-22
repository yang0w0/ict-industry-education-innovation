"""Final evidence and one-factor checks, with no services or traffic."""
import csv
import gzip
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
sys.path.insert(0,str(BASE))
from helpers import sha,save,utc


def read(p):return json.loads(Path(p).read_text('utf-8'))


def differences(a,b,prefix=''):
    if isinstance(a,dict) and isinstance(b,dict):
        out=[]
        for k in set(a)|set(b):
            out+=differences(a.get(k),b.get(k),prefix+'.'+k if prefix else k)
        return out
    return [] if a==b else [prefix]


def main():
    result=read(HERE/'SUMMARY.json')
    assert result['completed_arms']==12
    assert result['charged_seconds']==44512
    assert result['protected_seconds']==14640
    arms={a['index']:a for a in result['arms']}
    checks=[]
    for index,a in arms.items():
        assert a['observed_read_marker_concurrency']['peak']==64
        assert a['completion_counts']['successful_complete']==a['completion_counts']['issued']
        assert not any(a['completion_counts'][k] for k in ('native_errors','cancelled','timeouts','failed','missing_request_records','missing_TPOT'))
        assert sum(v for k,v in a['cross_groups'].items())==a['issued']
        source=read(a['source_native_json'])
        assert source==read(HERE/f'arm-{index:02d}/native-all-metrics.json')
        with (HERE/f'arm-{index:02d}/native-all-metrics.csv').open(encoding='utf-8-sig',newline='') as f:
            table={row['metric']:row for row in csv.DictReader(f)}
        assert set(table)==set(source)
        for metric,value in source.items():
            if not isinstance(value,dict):continue
            for field,x in value.items():
                cell=table[metric][field]
                if isinstance(x,(dict,list)):assert json.loads(cell)==x
                elif type(x) in (int,float):assert float(cell)==x
                elif x is None:assert cell==''
                else:assert cell==str(x)
        checks.append({'arm':index,'native_metrics':len(source),'requests':a['issued'],'peak':64,'all_fields_retained':True})
    def config(index):
        a=arms[index];batch=Path(a['source_native_json']).parent.parent
        return read(batch/'configuration-verification.json')['normalized_config']
    changes={}
    for x,y in ((5,6),(8,7),(9,10),(12,11)):
        observed=sorted(differences(config(x),config(y)))
        expected=['cache.enabled','cache.l3.enabled'] if y in (6,7) else ['cache.l3.execution_core']
        assert observed==expected,(x,y,observed)
        changes[f'{x}/{y}']=observed
    full=[2,3,5,8,9,12]
    for i in full[1:]:assert not differences(config(full[0]),config(i))
    # Original source and all historical collector/native bindings remain frozen.
    freeze=read(HERE/'freeze.json')
    for name,digest in freeze['files'].items():assert sha(Path(name))==digest
    source=read(BASE/'continuation-20261104-01a1a6b3/candidate-b24/candidate-v24.json')
    for name,digest in source['source_files'].items():assert sha(Path(source['source_root'])/name)==digest
    assert sha(Path(source['binary']['path']))==freeze['binary_sha256']
    save(HERE/'verification.json',{'passed':True,'at_utc':utc(),'arms':checks,'actual_configuration_changes':changes,
                                'all_F_actual_normalized_configs_equal':True,'source_and_binary_unchanged':True,
                                'complete_semantic_and_backend_gates':'Per-arm linked original gates; min recovery separately preserved',
                                'scope':'Root verification; not an independent reviewer or additional replication',
                                'source_sha256':sha(Path(__file__))})
    print(json.dumps({'passed':True,'arms':12,'one_factor_pairs':2,'boundary_pairs':2,'charged':result['charged_seconds']}))


if __name__=='__main__':main()
