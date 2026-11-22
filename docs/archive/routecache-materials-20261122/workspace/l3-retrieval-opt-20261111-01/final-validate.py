"""Freeze selected settings before reading the independent large holdout."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
import struct
import time
import httpx
import harness as h
from experiment import run


def fingerprint(points):
    digest=hashlib.sha256()
    for point in sorted(points,key=lambda p:str(p['id'])):
        digest.update(json.dumps(dict(id=point['id'],payload=point['payload']),sort_keys=True,ensure_ascii=False,separators=(',',':')).encode())
        digest.update(b'\n');digest.update(struct.pack('<512f',*point['vector']));digest.update(b'\n')
    return dict(points=len(points),id_payload_float32_sha256=digest.hexdigest())


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--selection',type=h.Path,required=True)
    parser.add_argument('--collection',required=True);parser.add_argument('--prefix',required=True)
    args=parser.parse_args()
    selection=json.loads(args.selection.read_text(encoding='utf-8'))
    gate=json.loads((h.OUT/selection.get('calibration_gate','CALIBRATION-GATE-V2.json')).read_text(encoding='utf-8'))
    assert gate.get('safety_qualified') is True,'serial quality requalification is required before independent holdout'
    quality_path=h.OUT/gate.get('quality_file','geometry-v2-serial-quality.json')
    assert gate['quality_sha256']==h.sha(quality_path),'serial quality evidence changed'
    qualification=json.loads(quality_path.read_text(encoding='utf-8'))
    assert gate['binary_sha256']==qualification['binary_sha256']==selection['candidate_binary_sha256'],'qualification binary identity mismatch'
    assert gate['matrix_sha256']==h.sha(h.OUT/gate.get('matrix_file','geometry-v3-pool-matrix.json')),'calibration matrix changed'
    l3=qualification['cache']['semantic_l3']
    assert not l3['failures'] and not l3['timeouts'],'dependency failures cannot qualify answer safety'
    assert not any(l3['skips'].get(k,0) for k in ('budget','busy','breaker_open','repeat_miss')),'C1 shedding cannot qualify answer safety'
    assert selection['candidate_binary_sha256']==h.sha(h.OUT/'bin/candidate-gateway.exe'),'selected binary changed'
    assert selection['collection']==args.collection,'selected collection changed'
    options=selection.get('options',selection)
    freeze=h.OUT/(args.prefix+'-settings-frozen.json')
    if freeze.exists():raise RuntimeError('do not overwrite a prior holdout attempt')
    h.save(freeze,dict(at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),collection=args.collection,
        options=options,selection_sha256=h.sha(args.selection),binary_sha256=h.sha(h.OUT/'bin/candidate-gateway.exe'),
        source_inventory_sha256=h.sha(h.OUT/'source-after.json'),latency_protocol_sha256=h.sha(h.OUT/'LATENCY-PROTOCOL.json'),
        c1_quality_mode='legacy with overlap disabled; separately reported from selected performance mode',
        protocol_sha256=h.sha(h.OUT/'PROTOCOL.json'),amendment_sha256={name:h.sha(h.OUT/name) for name in ('PROTOCOL-AMENDMENT-01.json','PROTOCOL-AMENDMENT-02.json','PROTOCOL-AMENDMENT-03.json','PROTOCOL-AMENDMENT-04.json')}))
    known={row['intent_id'] for row in h.lines(h.OUT/'corpus-1k/anchors.jsonl')}
    rows=[row for row in h.lines(h.OUT/'corpus-10k/heldout-queries.jsonl') if row['intent_id'] not in known]
    adversarial=[row for row in h.lines(h.OUT/'corpus-10k/adversarial-same-numbers.jsonl') if row['intent_id'] not in known]
    h.save(h.OUT/(args.prefix+'-holdout-manifest.json'),dict(requests=len(rows),adversarial=len(adversarial),
        kinds=dict(Counter(r['kind'] for r in rows)),excluded_all_1k_intents=len(known),
        holdout_source_sha256=h.sha(h.OUT/'corpus-10k/heldout-queries.jsonl'),
        adversarial_source_sha256=h.sha(h.OUT/'corpus-10k/adversarial-same-numbers.jsonl')))
    bank_path=h.OUT/(args.collection+'-points.json')
    before=fingerprint(json.loads(bank_path.read_text(encoding='utf-8')))
    h.save(h.OUT/(args.prefix+'-bank-before.json'),before)
    result64=run(args.prefix+'-c64',args.collection,rows+adversarial,concurrency=64,**options)
    result1=run(args.prefix+'-c1',args.collection,rows+adversarial,concurrency=1,**dict(options,execution_core='legacy',overlap_upstream=False))
    fences=h.lines(h.OUT/'corpus-10k/fence-queries.jsonl')
    ordinary=[row for row in fences if not row.get('required_runtime_model_revision')]
    revision=[row for row in fences if row.get('required_runtime_model_revision')]
    scope=run(args.prefix+'-fence',args.collection,ordinary,concurrency=16,**options)
    revision_value={row['required_runtime_model_revision'] for row in revision};assert len(revision_value)==1
    scope_revision=run(args.prefix+'-revision',args.collection,revision,concurrency=16,revision=revision_value.pop(),**options)
    after=fingerprint(h.scroll(args.collection));h.save(h.OUT/(args.prefix+'-bank-after.json'),after)
    assert before==after,'persistent bank changed during evaluation'
    positives=[row for row in rows if row.get('expected_l3_hit')]
    positive_path=h.OUT/(args.prefix+'-positive-queries.jsonl')
    with positive_path.open('x',encoding='utf-8') as output:
        for row in positives:output.write(json.dumps(row,ensure_ascii=False)+'\n')
    summary=dict(settings_frozen=str(freeze),options=options,bank_before=before,bank_after=after,
        independent_c64=result64['groups'],independent_c1=result1['groups'],
        fences=scope['groups']['ALL'],revision_fences=scope_revision['groups']['ALL'],
        positive_queries_for_benchmark=str(positive_path),positive_queries_sha256=h.sha(positive_path))
    h.save(h.OUT/(args.prefix+'-summary.json'),summary)
    assert json.loads(freeze.read_text(encoding='utf-8'))['binary_sha256']==h.sha(h.OUT/'bin/candidate-gateway.exe')
    assert json.loads(freeze.read_text(encoding='utf-8'))['selection_sha256']==h.sha(args.selection)
    assert all(r['groups']['ALL']['wrong_hits']==0 and r['groups']['ALL']['errors']==0 for r in (result64,result1,scope,scope_revision)), 'independent quality failure; do not declare acceptance'


if __name__=='__main__':main()
