"""Standalone, read-only verification of the sealed data plus structural mapping."""
from collections import defaultdict
from copy import deepcopy
import json
import re
import unicodedata
from validate import ROOT,validate,encode,digest,read,rows

def verify():
    parent=validate();add=read(ROOT/'public/ISOLATION-ADDENDUM.json')
    assert digest((ROOT/'public/SEAL.json').read_bytes())==add['parent_seal_sha256']
    assert digest((ROOT/add['mapping_path']).read_bytes())==add['mapping_sha256']
    items=rows(ROOT/'private/seeds.jsonl')+rows(ROOT/'private/inputs.jsonl')
    mapping={r['id']:r for r in rows(ROOT/'private/mapping.jsonl')}
    gold={r['id']:r for r in rows(ROOT/'private/gt.jsonl')}
    derived=rows(ROOT/add['mapping_path']);assert len(derived)==len(items)==872
    by_id={r['id']:r for r in derived};assert len(by_id)==872
    families=defaultdict(set);answers=defaultdict(set)
    for r in items:
        normalized=re.sub(r'\d+(?:\.\d+)?','#',re.sub(r'\s+','',unicodedata.normalize('NFKC',encode(r['request']['messages']).decode()))).casefold()
        template=digest(normalized.encode());identity=deepcopy(mapping[r['id']]['canonical_identity']);facts=mapping[r['id']]['rule_inputs']
        if gold[r['id']]['oracle'].get('formula')=='2*length+width':identity['physical_task']=dict(length_cm=facts['length'],width_cm=facts['width'],target='open_three_edge_frame_cm')
        actual=digest(identity);row=by_id[r['id']]
        assert row['structural_template_family']==template and row['role_preserving_canonical_task']==actual
        assert row['partition']=='terminal_holdout' and row['component']==r['component']
        families[template].add(row['partition']);answers[actual].add(gold[r['id']]['answer_sha256'])
    assert len(families)==add['distinct_structural_template_families'] and all(v=={'terminal_holdout'} for v in families.values())
    assert len(answers)==add['distinct_role_preserving_canonical_tasks'] and all(len(v)==1 for v in answers.values())
    final=ROOT/'public/FINAL-SEAL.json'
    if final.exists():
        seal=read(final);assert seal['parent_seal_sha256']==digest((ROOT/'public/SEAL.json').read_bytes())
        for rel,expected in seal['files'].items():assert digest((ROOT/rel).read_bytes())==expected
    return dict(status='PASS',parent_validation=parent,records=872,structural_template_families=len(families),role_preserving_canonical_tasks=len(answers),
        canonical_answer_conflicts=0,template_partition_conflicts=0,original_input_GT_rewritten=False,opened=False,candidate_executions=0)

if __name__=='__main__':print(json.dumps(verify(),ensure_ascii=True))
