"""Prepare V6 reporting templates without reading any new questions or results."""
from pathlib import Path
root=Path(__file__).resolve().parent
text=(root/'report_final_v5.py').read_text(encoding='utf-8')
for old,new in [('epoch-v5','epoch-v6'),('aiperf-final-v5-exec2-01','aiperf-final-v6-01'),('final-v5-exec2','final-v6'),
    ('FINAL-RESULT-EXEC2.json','FINAL-RESULT.json'),('post-aiperf-bank-fingerprint-exec2.json','post-aiperf-bank-fingerprint.json'),
    ('candidate-v5-gateway.exe','candidate-v6-gateway.exe'),('selected-profile-operating.json','selected-profile.json'),
    ('RouteCache V5','RouteCache V6'),
    ('completed, sealed V5 measurements','completed V6 measurements'),
    ('validate_v5.py','validate_v6.py'),('final_verify_v5','final_verify_v6'),
    ('Parameter selection is best within the registered tested candidates, not a global optimum or a future hit-rate guarantee.',
     'V6 uses a fixed preregistered runtime profile without a new parameter grid; no global optimum or future hit-rate guarantee.'),
    ('Go full tests/vet/build/structurecheck passed; final M8 race passed; source/binary hashes unchanged.',
     'V5 global Go test/vet/build passed. V6 full M8 test/vet/race, gateway build and structurecheck passed; source/binary hashes unchanged.'),
    ('Original V4 evidence, binary, bank snapshot and failed target results preserved.',
     'Original V4/V5 evidence, binaries, exact V5 source archive, native bank snapshot and failed target results preserved.')]:
    assert old in text,old;text=text.replace(old,new)
with (root/'report_final_v6.py').open('x',encoding='utf-8') as stream:stream.write(text)
text=(root/'seal_delivery_v5.py').read_text(encoding='utf-8')
text=text.replace('V5 evidence','V6 evidence').replace('epoch-v5','epoch-v6').replace('fresh-v5','fresh-v6')
text=text.replace('aiperf-final-v5-exec2-01','aiperf-final-v6-01').replace('final-v5-*','final-v6-*')
text=text.replace('v5-cal-*','v6-cal-*').replace('v5-operating-*','v6-operating-*')
text=text.replace(",'EVALUATION-INPUT-LOCK-EXEC2.json'",'')
text=text.replace("'report_final_v5.py','seal_delivery_v5.py','measure_final_v5.py','measure_final_v5_exec2.py','seal_evaluation_exec2_v5.py'",
    "'report_final_v6.py','seal_delivery_v6.py','measure_final_v6.py','seal_evaluation_v6.py','freeze_source_v6.py'")
text=text.replace('delivery-sha256-v5.json','delivery-sha256-v6.json')
with (root/'seal_delivery_v6.py').open('x',encoding='utf-8') as stream:stream.write(text)
print('Prepared V6 report and delivery templates; no future reads or HTTP')
