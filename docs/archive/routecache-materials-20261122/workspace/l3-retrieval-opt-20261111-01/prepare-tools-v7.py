"""Create epoch-isolated wrappers; retained V4-V6 evidence is never edited."""
from pathlib import Path

root=Path(__file__).resolve().parent
for source,destination in (
    ('dependencies_v6_diagnostic.py','dependencies_v7.py'),
    ('stop_dependencies_v6_diagnostic.py','stop_dependencies_v7.py'),
    ('awake_run_v6.py','awake_run_v7.py'),
    ('freeze_source_v6.py','freeze_source_v7.py'),
):
    value=(root/source).read_text(encoding='utf-8')
    for old,new in (('epoch-v6-diagnostic','epoch-v7'),('epoch-v6','epoch-v7'),('candidate-v6-gateway','candidate-v7-gateway'),('V6','V7')):
        value=value.replace(old,new)
    with (root/destination).open('x',encoding='utf-8') as stream:stream.write(value)

value=(root/'measure_final_v5.py').read_text(encoding='utf-8')
for old,new in (
    ('epoch-v5/selected-profile-operating.json','epoch-v7/selected-profile.json'),
    ('epoch-v5/CALIBRATION-GATE-OPERATING.json','epoch-v7/CALIBRATION-GATE.json'),
    ('epoch-v5','epoch-v7'),('candidate-v5-gateway','candidate-v7-gateway'),
    ('final-v5','final-v7'),('aiperf_v5.py','aiperf_v7.py'),
    ('harness_v5.py','harness_v7.py'),('fresh-v5','fresh-v7'),
    ('validate_v5.py','validate_v5_exec2.py'),
):value=value.replace(old,new)
with (root/'measure_final_v7.py').open('x',encoding='utf-8') as stream:stream.write(value)
