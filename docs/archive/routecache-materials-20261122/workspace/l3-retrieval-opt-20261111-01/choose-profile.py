"""Select only from measured, correctly answered calibration profiles."""
import json
import harness as h

matrix=json.loads((h.OUT/'calibration-final-latency-matrix.json').read_text(encoding='utf-8'))
safe=[item for item in matrix if item['kind']=='pool' and not item['result']['wrong_hits'] and not item['result']['errors']]
if not safe:raise RuntimeError('all measured profiles failed quality')
target=[item for item in safe if item['result']['positive_hit_rate']>=.90 and
    item['result']['positive_l3_ms']['p95']<=100 and item['result']['positive_l3_ms']['p99']<=200]
best=min(target,key=lambda item:item['result']['positive_l3_ms']['p95']) if target else max(safe,
    key=lambda item:(item['result']['positive_hit_rate'],-item['result']['positive_l3_ms']['p95']))
options=dict(best['options'],**{'vector_store.hnsw_ef':0})
selection=dict(collection='opt_n10000_v3',options=options,candidate_binary_sha256=h.sha(h.OUT/'bin/candidate-gateway.exe'),
    calibration_target_reached=bool(target),calibration=best,
    qdrant_selection='auto is the only measured K20 profile with Recall >= 0.99; dense RPC is not pipeline latency',
    quality_scope='Synthetic bank, CPU BGE/reranking; independently heldout outcomes have not yet been inspected.')
h.save(h.OUT/'selected-profile.json',selection)
h.save(h.OUT/'best-config.json',h.configuration(selection['collection'],readonly=True,**options))
print(json.dumps(selection,ensure_ascii=True),flush=True)
if (h.OUT/'HOLD-CALIBRATION.json').exists():
    raise RuntimeError('CALIBRATION_REVIEW_REQUIRED: validate the selected profile at C1 on the large bank before independent holdout')
