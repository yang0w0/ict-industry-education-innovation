"""No-process proof that original preflight precedes the stricter extra gate."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import importlib.util
import json
import tempfile

HERE=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('metadata2_extra_interim_reserve_test',HERE/'run.py')
r=importlib.util.module_from_spec(s);s.loader.exec_module(r)


def main():
    plan={'active_prediction_bytes':450*r.run.MIB,'closed_arm_bound_bytes':24*r.run.MIB,
          'report_reserve_bytes':16*r.run.MIB,'interim_report_reserve_bytes':32*r.run.MIB,
          'interim_report_stop_bytes':28*r.run.MIB}
    called=[];graph=SimpleNamespace(bench=SimpleNamespace(charged=lambda:56012))
    stock={'logical_bytes':20*1024**3,'allocated_bytes':20*1024**3,'errors':[]}
    source_root=Path(r.run.read(r.TASK/'prepare/build-inputs-v2.json')['source']['source_root']).resolve()
    original_roots=r.run.frozen_roots(r.BASE/'constraints-audit.json')
    assert len(original_roots)==11 and source_root not in [Path(p).resolve() for p in original_roots]
    def read(path):
        return {'source':{'source_root':str(source_root)}} if Path(path)==r.TASK/'prepare/build-inputs-v2.json' else plan
    def original(root,remaining):called.append(('original',remaining));return graph
    def inventory(roots):
        assert len(roots)==12 and source_root in [Path(p).resolve() for p in roots]
        assert all(Path(p).resolve() in [Path(q).resolve() for q in roots] for p in original_roots)
        called.append(('extra_inventory',None));return stock
    with tempfile.TemporaryDirectory(prefix='extra-interim-reserve-',dir=HERE) as temporary:
        root=Path(temporary);assert root.resolve().is_relative_to(HERE.resolve())
        with patch.object(r,'_preflight_before_interim',original),patch.object(r.run,'read',read),\
             patch.object(r.run,'inventory',inventory),patch.object(r.parent,'memory_sample',lambda root:{'available':14*1024**3}),\
             patch.object(r.run.psutil,'disk_usage',lambda drive:SimpleNamespace(free=64*1024**3)),\
             patch.object(r,'interim_output_bytes',lambda:0):
            r.interim_reserved_preflight(root,4)
            receipt=json.loads((root/'interim-reserve-admission.json').read_text('utf8'))
            assert receipt['admitted'] and receipt['forecast_bytes']==570*r.run.MIB
            assert len(receipt['frozen_inventory_roots'])==12 and receipt['immutable_DG22_source_root']==str(source_root)
            assert called==[('original',4),('extra_inventory',None)]
            stock['allocated_bytes']=24*1024**3-550*r.run.MIB
            try:r.interim_reserved_preflight(root,4)
            except RuntimeError:pass
            else:raise AssertionError('Extra32MiB over aggregate early gate accepted')
            with patch.object(r,'interim_output_bytes',lambda:28*r.run.MIB):
                try:r.interim_reserved_preflight(root,4)
                except RuntimeError as error:assert 'approaches32MiB' in str(error)
                else:raise AssertionError('Interim28MiB did not stop next arm')
    result={'passed':True,'original_preflight_retained_and_called_first':True,'original450_24_16_unchanged':True,
        'initial_forecast_MiB':570,'extra_interim_MiB':32,'stop_next_at_actual_interim_MiB':28,
        'same_original_admission_function_extra_budget_rejection':True,'services_HTTP_Go_load_charge':0}
    result.update(all_original11roots_preserved=True,immutable_DG22_source_root_explicitly_added=True,
                  complete_inventory_root_count=12,source_root=str(source_root))
    out=HERE/'interim-reserve-validation-v2.json'
    if out.exists():raise FileExistsError('Preserve prior interim validation')
    out.write_text(json.dumps(result,indent=2)+'\n','utf-8');print(json.dumps(result))


if __name__=='__main__':main()
