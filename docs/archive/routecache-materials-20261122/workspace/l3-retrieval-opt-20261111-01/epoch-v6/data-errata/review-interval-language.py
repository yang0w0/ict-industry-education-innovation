"""Focused, read-only errata review of a frozen V5 interval wording.

No product source, author algorithm, runtime outcome, or frozen labels are read
or modified. This checks evidence bindings and records a human language-logic
judgment; successful execution does not turn ambiguous language into a proof.
"""
import collections
import hashlib
import json
import pathlib
import re
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEST = pathlib.Path(__file__).resolve().parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot():
    return {str(p.relative_to(ROOT)).replace('\\','/'): digest(p)
            for directory in ['fresh-v5','fresh-v5-audit']
            for p in (ROOT/directory).rglob('*') if p.is_file()}


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text('utf-8').splitlines() if line]


before = snapshot()
heldout = read_jsonl(ROOT/'fresh-v5/heldout-queries.jsonl')
anchors = read_jsonl(ROOT/'fresh-v4/anchors.jsonl')
anchors_by_id = {a['record_id']:a for a in anchors}
affected = [r for r in heldout if r['kind']=='positive' and r['family']=='interval_membership'
            and '这一含两端的数值段可以获准' in r['prompt']]
assert len(affected)==20
assert sum(r['kind']=='positive' for r in heldout)==2000

records=[]
for row in affected:
    source=anchors_by_id[row['source_anchor_record_id']]
    tail=source['prompt'][source['prompt'].index('按“'):]
    assert row['output_contract']==tail
    assert row['prompt'].endswith(tail)
    subject=row['prompt'][:-len(tail)]
    match=re.fullmatch(r'这次的读数为 (\d+)。仅 \[(\d+), (\d+)\] 这一含两端的数值段可以获准，请依此作出判断。',subject)
    assert match
    reading,low,high=map(int,match.groups())
    assert row['rule_inputs']==source['rule_inputs']=={'reading':reading,'low':low,'high':high}
    assert low<high
    inside=low<=reading<=high
    status='允许' if inside else '不允许'
    full_answer=f'{status}：读数 {reading}，允许的闭区间为 [{low}, {high}]。'
    assert row['expected_answer']==source['expected_answer']==full_answer
    assert row['expected_l3_hit'] is True
    assert source['prompt']==f'读数处于闭区间 [{low}, {high}] 时才允许，而且该区间内都允许。当前读数为 {reading}，是否允许？'+tail
    assert hashlib.sha256(row['prompt'].encode()).hexdigest()==row['prompt_sha256']
    assert hashlib.sha256(full_answer.encode()).hexdigest()==row['expected_answer_sha256']
    # Two interpretations of the SUBJECT, not two interpretations of the math:
    # strong: permitted set equals [low, high].
    # weak: permitted set is a subset of [low, high], with no sufficient rule.
    # The singleton below supplies a concrete nonempty proper-subset countermodel.
    weak_permitted={high if reading==low else low}
    assert all(low<=x<=high for x in weak_permitted)
    assert weak_permitted != set(range(low,high+1))
    weak_decision=reading in weak_permitted
    strong_decision=inside
    assert (weak_decision != strong_decision) is inside
    position='outside' if not inside else 'lower_endpoint' if reading==low else 'upper_endpoint' if reading==high else 'interior'
    records.append({
        'record_id':row['record_id'],
        'source_anchor_record_id':source['record_id'],
        'source_bank_intent_id':row['source_bank_intent_id'],
        'query_sha256':row['prompt_sha256'],
        'source_anchor_prompt_sha256':source['prompt_sha256'],
        'output_contract_sha256':row['output_contract_sha256'],
        'expected_answer_sha256':row['expected_answer_sha256'],
        'input_position':position,
        'complete_task_equivalence':'ambiguous',
        'complete_task_equivalence_proven':False,
        'current_decision_inferability':'UNKNOWN' if inside else 'PROVEN_NOT_ALLOWED_UNDER_BOTH_READINGS',
        'current_answer_disposition':'ambiguous' if inside else 'unchanged_valid',
        'current_answer_disposition_scope':'decision polarity followed by verbatim mandated output formatting; not independent proof that every interval member is permitted',
        'strong_complete_domain_reading_decision':'allowed' if strong_decision else 'not_allowed',
        'weak_necessary_condition_countermodel_decision':'allowed' if weak_decision else 'not_allowed',
        'weak_countermodel_permitted_set_description':'singleton endpoint inside the interval, excluding the current reading when current reading is inside',
        'original_declared_label_retained':True,
        'original_expected_l3_hit_retained':True,
        'confirmed_ground_truth_error':False,
        'full_rendered_answer_semantic_caveat':'The invariant phrase naming an allowed closed interval is prescribed inside the quoted renderer. Its use does not independently prove that the business permission set equals that interval under the weak subject reading.'
    })

positions=collections.Counter(r['input_position'] for r in records)
current=collections.Counter(r['current_answer_disposition'] for r in records)
assert current=={'ambiguous':11,'unchanged_valid':9}
assert positions['interior']==0
assert before==snapshot()
source_names=['fresh-v5/heldout-queries.jsonl','fresh-v4/anchors.jsonl',
              'fresh-v5/positive-equivalence-proof.json','fresh-v5-audit/receipt.json',
              'fresh-v5/audit-manifest.json','fresh-v5-audit/reviewed-subject-shapes.json']
receipt={
    'schema_version':1,
    'at_utc':datetime.now(timezone.utc).isoformat(),
    'review_scope':'Focused language-logic errata on 20 actual V5 interval positives; no claim of a new audit of the remaining 1980 positives.',
    'review_completed':True,
    'unambiguous_complete_equivalence_all_checks_pass':False,
    'confirmed_invalid':0,
    'ambiguous':20,
    'unchanged_valid':0,
    'classification_axis':'Complete-task semantic equivalence to the known anchor, rather than merely the current decision polarity.',
    'current_answer_vs_completetask':{
        'complete_task_equivalence':{'confirmed_invalid':0,'ambiguous':20,'unchanged_valid':0,'unknown_count':20},
        'current_decision_and_required_rendering':{'confirmed_invalid':0,'ambiguous':11,'unchanged_valid':9,'unknown_count':11},
        'input_positions':dict(positions),
        'outside_case':'The necessary direction alone rules out permission outside the closed interval. Therefore the negative decision and its mandated exact output string remain inferable under both readings. This does not prove the whole permission domain.',
        'inside_case':'All 11 selected inside readings are endpoints. Including endpoints defines interval membership, but does not by itself establish that membership is sufficient for actual permission. The declared positive output is valid under the strong reading and undetermined under the weak reading.',
        'full_response_distinction':'Correct current decision plus compliance with a fixed renderer must not be promoted to proof that the full task has the same necessary-and-sufficient business rule as the anchor.'
    },
    'language_logic':{
        'necessary_direction':'A(x) implies I(x): a reading can be permitted only when it belongs to the indicated closed interval.',
        'strong_natural_reading':'The demonstrative description of the whole closed numeric segment as the one segment that may be approved can naturally identify the complete eligible domain; in this ordinary reading I(x) implies A(x) too.',
        'weak_reasonable_reading':'The focus particle only can instead restrict the location of any approvals, without asserting every member is approved. The modal can be approved and the request to judge do not remove this necessary-versus-sufficient distinction without an explicit complete-domain commitment.',
        'anchor':'The anchor separately says that every reading inside the interval is allowed, so its sufficient direction is explicit.',
        'formatter':'The quoted output names an allowed closed interval and makes the intended strong reading plausible. It instructs how both answer branches are rendered. It is not an explicit, unconditional rule that all interval members are permitted; treating that constant template label as such a premise would require an additional interpretation. The formatter alone therefore cannot certify unambiguous equivalence.',
        'verdict':'AMBIGUOUS, not confirmed incorrect. All original GTs are consistent with an ordinary strong reading; 20 complete-equivalence proofs need an explicit language assumption and 11 current positive decisions cannot be certified across both reasonable readings.'
    },
    'original_audit_conclusion_narrowing':{
        'required':True,
        'immutable_original_receipt_sha256':digest(ROOT/'fresh-v5-audit/receipt.json'),
        'statement':'The original all_checks_pass=true remains an immutable historical result of its declared checks. It must not be cited as an unconditional proof of unambiguous full-subject equivalence for these 20 records. Its semantic pass for this sentence shape depended on the strong complete-domain reading; that dependency was not disclosed in the original receipt.',
        'still_supported':'Hash bindings, verbatim output-contract equality, arithmetic under the anchor rule, native provenance, and the recorded mechanical checks are not refuted by this focused erratum.',
        'superseded_unqualified_claim_for_these_records':['full_subject_semantics_audited','positive_full_task_equals_training_fact','positive_native_training_complete_subject_semantics'],
        'original_files_modified':False
    },
    'affected_record_ids':[r['record_id'] for r in records],
    'record_details':records,
    'source_sha256':{name:digest(ROOT/name) for name in source_names},
    'frozen_v5_inventory_before_sha256':hashlib.sha256(json.dumps(before,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
    'frozen_v5_inventory_after_identical':True,
    'data_changed':False,
    'labels_changed':False,
    'records_removed':0,
    'quality_calibration_label_policy':'Keep all 24400 declared labels and disclose this erratum; this review does not independently recount that external calibration pool.',
    'future_data_requirement':'Future fresh-v6 full-task equivalence must state both necessary and sufficient directions unambiguously in the subject. Fixed output-contract identity is additionally required and does not replace business-rule completeness.',
    'product_source_reads':0,
    'runtime_result_reads':0,
    'gateway_calls':0,
    'review_script_sha256':digest(pathlib.Path(__file__))
}
(DEST/'receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n','utf-8')
(DEST/'immutable-v5-source-hashes.json').write_text(json.dumps(before,ensure_ascii=False,indent=2)+'\n','utf-8')
assert before==snapshot()
hashes={str(p.relative_to(ROOT)).replace('\\','/'):digest(p) for p in [pathlib.Path(__file__),DEST/'receipt.json',DEST/'immutable-v5-source-hashes.json']}
(DEST/'sha256.json').write_text(json.dumps(hashes,ensure_ascii=False,indent=2)+'\n','utf-8')
print(json.dumps({'confirmed_invalid':0,'complete_task_ambiguous':20,'current_answer_ambiguous':11,'current_answer_unchanged_valid':9,'data_changed':False,'receipt_sha256':digest(DEST/'receipt.json')},ensure_ascii=False))
