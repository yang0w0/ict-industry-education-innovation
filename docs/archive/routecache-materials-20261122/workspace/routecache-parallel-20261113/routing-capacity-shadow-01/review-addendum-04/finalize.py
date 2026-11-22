"""Append a merged review clarification; retain all prior receipts and datasets."""
import hashlib
import json
from pathlib import Path
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
parent=ROOT/'RECEIPT.json'
runtime=ROOT/'runtime-routing-addendum-02/RECEIPT.json'
assert sha(parent)=='723c7de25608b0cb1bdd94e1dae677bd5291f51ce26de8ff8e7ab06d9dbf149b'
assert sha(runtime)=='ae0699822789df91359865250048907e901ec6eb23104ff2337b3c82640c465e'
for row in read(parent)['files']:
    assert sha(ROOT/row['path'])==row['sha256'],row['path']
for row in read(runtime)['files']:
    assert sha(runtime.parent/row['path'])==row['sha256']
evidence=runtime.parent/'EVIDENCE.json'
assert all(a['actual_runtime_strategy']=='weighted_cost' for a in read(evidence)['arms'])
(HERE/'RUNTIME-EVIDENCE.json').write_bytes(evidence.read_bytes())
text=(runtime.parent/'ADDENDUM.zh-CN.txt').read_text(encoding='utf-8')
text+='\n集合申请措辞补充：缺实现/开关只指capacity epoch/scrape/admission扩展及独立开销开关，不能解释为891整个observer不存在。891已有prepareAttempt、真实Do callback登记、httptrace及request-local有界snapshot，可复用，不重做v02。最窄新增跨M4/M5/M7/M11，若要求独立默认关闭开关与同build OFF/ON增量开销验证，再含M0/M12配置装配；详见CAPACITY-SCOPE.zh-CN.txt、MODULE-SCOPE.json与891-EXISTING-SCALAR.json。没有新实现许可、Go或新采集，现方案仍NOT_READY。旧34项数据/原收据本次逐SHA验证未变。\n'
(HERE/'ADDENDUM.zh-CN.txt').write_text(text,encoding='utf-8')
files=[Path(__file__),HERE/'RUNTIME-EVIDENCE.json',HERE/'ADDENDUM.zh-CN.txt',
    HERE/'CAPACITY-SCOPE.zh-CN.txt',HERE/'MODULE-SCOPE.json',HERE/'891-EXISTING-SCALAR.json']
packet=dict(stage='CAPACITY_SHADOW_MERGED_REVIEW_ADDENDUM_04',created_unix=time.time(),
    status='OFFLINE_REVIEW_CLARIFIED_NO_IMPLEMENTATION_OR_NEW_COLLECTION',
    parent_receipt_sha256=sha(parent),original_34_materials_verified_unchanged=True,
    runtime_proof_receipt_sha256=sha(runtime),
    historical_arms_actual_strategy='all4 weighted_cost verified by actual command+startup record+owning build/source',
    provenance_labels='C500/WC08 are source arm labels; never config text alone as runtime proof',
    numeric_limits='C500 lean lacks independent numeric contribution proof;WC08-02 plateau/slope identifies .8/500;WC08-03 identifies .0016 ratio only',
    existing891_observer='prepareAttempt + actualDo callback dispatch registration + httptrace + request-local bounded snapshot EXISTS',
    missing_implementation_scope='capacity epoch/scrape/admission identity/counters/shared-origin extension and dedicated toggle only;not whole observer',
    proposed_minimum_owners=['M4','M5','M7','M11','M0/M12 dedicated option and construction wiring'],
    not_part_of_extension=['second SSE reader','Mock latency or output changes','new routing score or cache policy'],
    source891_static_only=True,new_collection_ready=False,new_Go_native_service_calls=0,
    retained_preparation_failures=['runtime-routing-addendum-01/FAILED.json','runtime-routing-addendum-03/FAILED.json'],
    files=[dict(path=p.name,sha256=sha(p),bytes=p.stat().st_size) for p in files])
target=HERE/'RECEIPT.json'
assert not target.exists()
target.write_text(json.dumps(packet,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(path=str(target),sha256=sha(target),old_materials_unchanged=34,new_files=len(files),status=packet['status'])))
