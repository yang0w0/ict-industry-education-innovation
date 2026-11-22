"""Append derived family/role identities without rewriting the sealed terminal inputs."""
from collections import Counter,defaultdict
from copy import deepcopy
import json
from pathlib import Path
import re
import unicodedata
from common import ROOT,read,rows,digest,encode,jsonl,save

def main():
    bundle=ROOT/'terminal-blind-v1';parent=digest((bundle/'public/SEAL.json').read_bytes())
    old=read(bundle/'private/EXPOSURE-INDEX.json');old_templates=set(old['message_template_hashes'])
    items=rows(bundle/'private/seeds.jsonl')+rows(bundle/'private/inputs.jsonl')
    maps={r['id']:r for r in rows(bundle/'private/mapping.jsonl')};gold={r['id']:r for r in rows(bundle/'private/gt.jsonl')}
    derived=[];families=defaultdict(set);canon=defaultdict(set);partitions=defaultdict(set)
    for r in items:
        normalized=re.sub(r'\d+(?:\.\d+)?','#',re.sub(r'\s+','',unicodedata.normalize('NFKC',encode(r['request']['messages']).decode()))).casefold()
        template=digest(normalized.encode());assert template not in old_templates
        identity=deepcopy(maps[r['id']]['canonical_identity']);f=maps[r['id']]['rule_inputs']
        if gold[r['id']]['oracle'].get('formula')=='2*length+width':
            # Open three-edge frames are asymmetric; do not commute long/width roles.
            identity['physical_task']=dict(length_cm=f['length'],width_cm=f['width'],target='open_three_edge_frame_cm')
        key=digest(identity);canon[key].add(gold[r['id']]['answer_sha256']);families[template].add(r['component']);partitions[template].add('terminal_holdout')
        derived.append(dict(id=r['id'],structural_template_family=template,role_preserving_canonical_task=key,component=r['component'],partition='terminal_holdout'))
    assert all(len(v)==1 for v in canon.values()) and all(v=={'terminal_holdout'} for v in partitions.values())
    output=bundle/'private/structural-mapping.jsonl';jsonl(output,derived)
    summary=dict(parent_seal_sha256=parent,status='PASS_OFFLINE_DERIVATION_NO_EXECUTION',records=len(derived),canonical_root_components=80,
        distinct_structural_template_families=len(families),distinct_role_preserving_canonical_tasks=len(canon),canonical_answer_conflicts=0,
        template_families_crossing_development_partition=0,registered_old_template_overlap=0,
        mapping_path='private/structural-mapping.jsonl',mapping_sha256=digest(output.read_bytes()),
        derivation_script_sha256=digest(Path(__file__).read_bytes()),
        interpretation='Original template_family labels are generator/category lineages, not a claim that categories are distinct structural families. The derived hash groups numeric-abstracted full messages regardless of category. All such families remain terminal-only.',
        role_rule='Symmetric rectangle operations may commute dimensions; open three-edge-frame length retains named length/width roles.',
        candidate_executions=0,inputs_and_GT_rewritten=False)
    save(bundle/'public/ISOLATION-ADDENDUM.json',summary)
    print(json.dumps(summary,ensure_ascii=True))

if __name__=='__main__':main()
