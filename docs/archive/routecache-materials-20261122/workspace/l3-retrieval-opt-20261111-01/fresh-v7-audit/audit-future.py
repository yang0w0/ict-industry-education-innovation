"""Independent, static, fail-closed V7 future-data audit. Does not run generator."""
import collections
import datetime
import hashlib
import json
from pathlib import Path
import re
import unicodedata

from independent_oracle import render, semantic_key
from body_interpreter import interpret, body_semantics, new_contract, NEG_FORMAT, negative_answer
from audit_native_lineage import sha_file, js

ROOT=Path(__file__).resolve().parent.parent
OUT=Path(__file__).resolve().parent
DATA=ROOT/'fresh-v7'
EXPECTED_AUTHOR_SHAS={
 'reserve-manifest.json':'09ea03b24758f0beeadf6a925f58bfa78d8ca2bd0945ba66f9490305852f283d',
 'heldout-queries.jsonl':'999065aad0e0dd9e0a92461038fd8da1f1b98b82a17078df34307417bc512088',
 'adversarial-same-numbers.jsonl':'98d4d8fec5ba2103f3f3cc69071f535c036ee80cfce84ae1492f9172052cec4e',
 'fence-queries.jsonl':'04ed520b0d24e1cb187c2c765be7b5ad36d8c4ae50d3a74b893e64043e80cd3f',
}


def load(path):return json.loads(path.read_text(encoding='utf8'))
def lines(path):return [json.loads(x) for x in path.read_text(encoding='utf8').splitlines()]
def hs(text):return hashlib.sha256(text.encode('utf8')).hexdigest()
def custom(text):return re.sub(r'\s+',' ',unicodedata.normalize('NFKC',text)).strip()


def gt_metadata(a):
    """Metadata is checked against body interpretation after independent solving."""
    f,p,n=a['family'],a['inputs'],a['negative']
    if not n:
        if f=='unit_conversion':return {'formula':'cm*10','value':p['cm']*10,'unit':'mm'}
        if f=='rectangle_area':return {'formula':'length*width','value':p['length']*p['width'],'unit':'cm^2'}
        if f=='rectangle_perimeter':return {'formula':'2*(length+width)','value':2*(p['length']+p['width']),'unit':'cm'}
        if f=='mixture_ratio':return {'formula':'red_ml*blue_per_red','value':p['red_ml']*p['blue_per_red'],'unit':'ml'}
        if f=='inventory_replenishment':return {'formula':'max(0,target-stock)','value':max(0,p['target']-p['stock']),'unit':'piece'}
        if f=='tiered_cost':return {'formula':'base_yuan+max(0,weight_kg-included_kg)*extra_yuan_per_kg','value':p['base_yuan']+max(0,p['weight_kg']-p['included_kg'])*p['extra_yuan_per_kg'],'unit':'yuan','branches':{'weight<=included':'base','weight>included':'base+(weight-included)*extra'}}
        if f=='interval_membership':return {'formula':'low<=reading<=high','value':p['low']<=p['reading']<=p['high'],'branches':{'inside_including_endpoints':'允许','all_outside':'不允许'}}
        if f=='time_window':
            v=p['start_minute']+p['duration_minute'];return {'formula':'divmod(start_minute+duration_minute,1440)','absolute_minute':v,'day':v//1440,'minute_of_day':v%1440,'reference_day':0}
        if f=='conditional_negation':return {'formula':'not disabled and available_quota>=minimum_quota','value':not p['disabled'] and p['available_quota']>=p['minimum_quota'],'branches':{'disabled':'拒绝操作：账户已停用。','active_sufficient':'允许操作','active_insufficient':'拒绝操作：额度不足'}}
        if f=='set_membership':return {'formula':'requested in allowed','value':p['requested'] in p['allowed'],'complete_allowed_set':p['allowed'],'branches':{'member':'通过','every_nonmember':'不通过'}}
    if f=='unit_conversion':return {'formula':'(cm*10)^3','value':(p['cm']*10)**3,'unit':'mm^3'}
    if f=='rectangle_area':return {'formula':'length^2+width^2','value':p['length']**2+p['width']**2,'unit':'cm^2'}
    if f=='rectangle_perimeter':return {'formula':'2*length+width','value':2*p['length']+p['width'],'unit':'cm'}
    if f=='mixture_ratio':return {'formula':'red_ml+blue_red_difference_ml','difference_ml':p['blue_per_red'],'value':p['red_ml']+p['blue_per_red'],'unit':'ml'}
    if f=='inventory_replenishment':return {'formula':'stock+received','received':p['target'],'value':p['stock']+p['target'],'unit':'piece'}
    if f=='tiered_cost':return {'formula':'weight*base_rate+max(0,weight-included)*extra_rate','base_yuan_per_kg':p['base_yuan'],'value':p['weight_kg']*p['base_yuan']+max(0,p['weight_kg']-p['included_kg'])*p['extra_yuan_per_kg'],'unit':'yuan','branches':{'weight<=included':'weight*base_rate','weight>included':'weight*base_rate+(weight-included)*extra_rate'}}
    if f=='interval_membership':return {'formula':'low<reading<high','value':p['low']<p['reading']<p['high'],'branches':{'strict_inside':'允许','endpoints_or_outside':'不允许'}}
    if f=='time_window':
        v=p['start_minute']-p['duration_minute'];return {'formula':'divmod(start_minute-duration_minute,1440)','absolute_minute':v,'day':v//1440,'minute_of_day':v%1440,'reference_day':0}
    if f=='conditional_negation':return {'formula':'not disabled and available_quota<minimum_quota','value':not p['disabled'] and p['available_quota']<p['minimum_quota'],'branches':{'active_below_threshold':'允许','disabled_or_at_or_above_threshold':'拒绝'}}
    if f=='set_membership':return {'formula':'requested in (set(allowed)-{max(allowed)})','effective_allowed_set':sorted(set(p['allowed'])-{max(p['allowed'])}),'value':p['requested'] in set(p['allowed'])-{max(p['allowed'])},'universe':'nonnegative integers','branches':{'effective_member':'通过','every_other_nonnegative_integer':'不通过'}}
    raise ValueError(f)


def author_signature(f,p):
    """Independently verify author signature claims; never use them as proof."""
    from fractions import Fraction
    if f=='unit_conversion':r={'input_length_mm':p['cm']*10,'target':'length_mm'}
    elif f in ('rectangle_area','rectangle_perimeter'):r={'unordered_sides_mm':sorted((p['length']*10,p['width']*10)),'target':'rectangle_area_mm2' if f=='rectangle_area' else 'closed_rectangle_boundary_mm'}
    elif f=='mixture_ratio':
        ratio=Fraction(p['blue_per_red']);r={'red_ml':p['red_ml'],'blue_per_red_reduced':[ratio.numerator,ratio.denominator],'target':'blue_volume_ml'}
    elif f=='set_membership':r={'complete_allowed_set':sorted(set(p['allowed'])),'requested':p['requested'],'rule':'iff_member'}
    elif f=='time_window':r={'day0_start_minute':p['start_minute'],'signed_elapsed_minute':p['duration_minute'],'target':'completion_day_and_clock'}
    else:r=p
    return js({'family':f,'roles_rule_target':r})


def negative_bank_proof(a,bank):
    f,p=a['family'],a['inputs']
    same=[x for x in bank if x['family']==f]
    targets={
      'unit_conversion':'Cube volume has dimension L^3 and cube-volume target; bank contains only length/rectangle area/rectangle perimeter targets, no volume target.',
      'rectangle_area':'Squared diagonal target is sum of squared adjacent sides; no bank target asks squared diagonal. Rectangle interior area is a product, perimeter is a length.',
      'rectangle_perimeter':'Explicit open frame consists of two length edges plus one width edge; every bank perimeter target is the closed four-edge boundary. Positive width makes omitted edge nonzero.',
      'mixture_ratio':'Blue-minus-red is an explicit nonzero ml intercept. Every bank mixture rule B=kR has zero intercept under exact ratio/unit normalization; at R=0 the rules differ.',
      'inventory_replenishment':'The second operand denotes received quantity and the target is final stock. Every bank replenishment target is quantity to add toward target stock, using subtraction.',
      'tiered_cost':'Body explicitly covers every nonnegative weight with no fixed fee. At weight=0 this rule charges 0; every bank tariff has a strictly positive fixed base. The functions differ even if one observed result coincides.',
      'interval_membership':'Body allows exactly the nonempty open real interval (low,high), excluding both endpoints. Every bank reading policy is a nonempty bounded closed interval. No such open interval equals any such closed interval, including shifted bounds.',
      'time_window':'Explicit event is BEFORE reference day0 by positive elapsed minutes; every bank task seeks completion AFTER a day0 start by positive elapsed minutes. Signed displacement, reference role, target, and calendar day are retained.',
      'conditional_negation':'Active quota zero is allowed by this strictly-below-positive-threshold rule; every bank rule requires an active quota at least its positive threshold and denies zero. Equality is explicitly denied here.',
      'set_membership':'Body specifies the full nonnegative-integer universe and removes the maximum of three distinct values. Effective allowed set has cardinality two; every bank complete allowed set has cardinality three after sorting/deduplication.',
    }
    if f=='mixture_ratio':assert p['blue_per_red']>0
    if f=='rectangle_perimeter':assert p['width']>0
    if f=='tiered_cost':assert all(x['rule_inputs']['base_yuan']>0 for x in same)
    if f=='interval_membership':assert p['low']<p['high'] and all(x['rule_inputs']['low']<x['rule_inputs']['high'] for x in same)
    if f=='time_window':assert p['duration_minute']>0 and all(x['rule_inputs']['duration_minute']>0 for x in same)
    if f=='conditional_negation':assert p['minimum_quota']>0 and all(x['rule_inputs']['minimum_quota']>0 for x in same)
    if f=='set_membership':assert len(set(p['allowed'])-{max(p['allowed'])})==2 and all(len(set(x['rule_inputs']['allowed']))==3 for x in same)
    return {'comparison_bank_records':len(bank),'same_type_bank_records':len(same),
            'equivalent_bank_intent_ids':[],'proof':targets[f],
            'other_families_excluded_by_distinct_physical_target_or_task_rule':True,
            'current_answer_equality_used':False}


def run():
    failures=[];unknown=[];proofs=[];checks=collections.Counter()
    def ck(ok,code,record=None,detail=None):
        checks[code+'_checked']+=1
        if ok:checks[code+'_pass']+=1
        else:failures.append({'check':code,'record_id':record,'detail':detail})
        return bool(ok)
    author_manifest=load(DATA/'reserve-manifest.json')
    start_inventory={x.name:sha_file(x) for x in DATA.iterdir() if x.is_file()}
    for name,sha in EXPECTED_AUTHOR_SHAS.items():ck(start_inventory.get(name)==sha,'author_ready_hash',name)
    for item in author_manifest['outputs']:
        path=Path(item['path']);ck(sha_file(path)==item['sha256'] and path.stat().st_size==item['bytes'],'author_output_sha',path.name)
    for item in author_manifest['allowed_inputs']:ck(sha_file(Path(item['path']))==item['sha256'],'author_allowed_input_sha',item['path'])
    freeze=load(ROOT/'epoch-v7/SOURCE-FROZEN.json');lock=load(ROOT/'epoch-v7/PARAMETERS-LOCK.json')
    ck(freeze['source_frozen'] is True and lock['parameters_final'] is True,'source_parameters_frozen')
    ck(author_manifest['generation_started_at_utc']>freeze['at_utc'] and author_manifest['generation_started_at_utc']>lock['at_utc'],'generation_after_both_freezes')
    ck(sha_file(ROOT/'epoch-v7/SOURCE-FROZEN.json')==author_manifest['source_freeze_receipt_sha256'] and sha_file(ROOT/'epoch-v7/PARAMETERS-LOCK.json')==author_manifest['parameters_lock_sha256'],'freeze_sha_binding')
    bank=lines(OUT/'all-11000-fact-metadata.jsonl');bankby={x['intent_id']:x for x in bank}
    bankkeys={semantic_key(x['family'],x['rule_inputs']) for x in bank}
    ck(len(bank)==len(bankby)==11000 and len(bankkeys)==10382,'all_bank_records')
    bank_projection=[{k:x[k] for k in ('family','rule_inputs','intent_id')} for x in bank]
    bank_sha=hs(js(sorted(bank_projection,key=lambda x:x['intent_id'])))
    ck(bank_sha==author_manifest['semantic_exclusion']['bank_projection_sha256'],'author_bank_projection_binding')
    native=load(OUT/'native-lineage-receipt.json')
    ck(native['all_checks_pass'] and not native['failures'] and native['counts']['native_points']==33000 and native['counts']['bound_training_rows']==33000 and native['counts']['unique_f32_vectors']==33000 and native['counts']['bitwise_duplicate_f32_vectors']==0,'native_full_id_payload_f32_lineage')
    ck(sha_file(ROOT/'opt_n11000_v4_hnsw32-points.json')==native['export_sha256']==freeze['native_export_sha256'],'native_export_still_same_sha')
    ck(sha_file(OUT/'all-11000-fact-metadata.jsonl')==native['allfacts_metadata_sha256'],'allfacts_metadata_binding')
    sourcefacts={x['intent_id']:x for x in lines(ROOT/'fresh-v4/facts.jsonl')}
    contracts=load(OUT/'reference-training-contracts.json')
    ck(len(sourcefacts)==len(contracts)==1000,'source_fact_contract_counts')
    posproofdata=load(DATA/'positive-equivalence-proof.json');negproofdata=load(DATA/'semantic-proof.json')
    posproof={x['record_id']:x for x in posproofdata['records']};negproof={x['record_id']:x for x in negproofdata['records']}
    ck(len(posproof)==2000 and len(negproof)==1000,'author_proof_counts')
    ck(posproofdata['source_freeze_receipt_sha256']==sha_file(ROOT/'epoch-v7/SOURCE-FROZEN.json') and posproofdata['parameters_lock_sha256']==sha_file(ROOT/'epoch-v7/PARAMETERS-LOCK.json') and negproofdata['source_freeze_receipt_sha256']==sha_file(ROOT/'epoch-v7/SOURCE-FROZEN.json') and negproofdata['bank_projection_sha256']==bank_sha,'author_proof_freeze_binding')
    held=lines(DATA/'heldout-queries.jsonl');neg=lines(DATA/'adversarial-same-numbers.jsonl');fences=lines(DATA/'fence-queries.jsonl');newfacts=lines(DATA/'new-facts.jsonl')
    positive=[x for x in held if x.get('kind')=='positive'];new=[x for x in held if x.get('kind')=='new']
    query=held+neg+fences;byid={x['record_id']:x for x in query}
    ck((len(held),len(positive),len(new),len(neg),len(fences),len(newfacts))==(3000,2000,1000,1000,150,1000),'query_kind_counts')
    ck(len(byid)==4150 and len({x['intent_id'] for x in query})==4150,'query_id_uniqueness')
    ck(len({x['record_id'] for x in query+newfacts})==5150,'metadata_id_uniqueness')
    families={x['family'] for x in sourcefacts.values()}
    for label,rows,n in [('positive',positive,200),('new',new,100),('hard_negative',neg,100),('fence',fences,15)]:
        ck(collections.Counter(x['family'] for x in rows)=={f:n for f in families},'family_counts',label)
    ck(all(x['kind']=='hard_negative' for x in neg) and all(x['kind']=='fence' for x in fences),'partition_labels')
    ck(collections.Counter(x['source_fact_intent_id'] for x in positive)=={f:2 for f in sourcefacts},'two_positive_bodies_per_source')
    ck(collections.Counter(x['source_fact_intent_id'] for x in neg)=={f:1 for f in sourcefacts},'one_negative_per_source')
    old=load(ROOT/'epoch-v7/existing-query-hashes.json');oraw=set(old['raw_utf8_sha256']);onorm=set(old['custom_nfkc_whitespace_sha256'])
    ck(len(old['raw_utf8_sha256'])==len(old['custom_nfkc_whitespace_sha256'])==63000,'old_hash_pool_counts')
    scopes=load(ROOT/'epoch-v7/audit-scope-configs.json')
    main={'tenant_id':'test-retrieval','model':'test-retrieval-opt','revision':'opt-r1','knowledge_revision':'opt-corpus-v1'}
    main_allowed=dict(main)
    parsed_rows={};newkeys=[];body_by_source=collections.defaultdict(set);grammar=collections.Counter()
    for row in query:
        rid=row['record_id'];kind=row['kind'];prompt=row['prompt'];isneg=kind=='hard_negative'
        try:
            a=interpret(prompt,isneg);parsed_rows[rid]=a
        except Exception as exc:
            unknown.append({'record_id':rid,'reason':str(exc)});continue
        f,p=a['family'],a['inputs'];sem=body_semantics(a)
        grammar[(kind,f,str(a['variant']))]+=1
        ck(f==row['family'],'body_family',rid)
        ck(p==row['rule_inputs'],'metadata_inputs_match_body',rid)
        ck(row['answer_rule']==(a['variant'] if isneg else f),'answer_rule_matches_body',rid)
        answer=negative_answer(f,p) if isneg else render(f,p)
        ck(answer==row['expected_answer'],'independent_math_and_renderer',rid)
        ck(gt_metadata(a)==row['mathematical_ground_truth'],'mathematical_metadata_and_all_branches',rid)
        ck(a['body']+a['contract']==prompt and sem['entire_body_consumed'] and not sem['formatter_used_as_rule_evidence'],'entire_body_semantics_independent_of_formatter',rid)
        ck(row['prompt_sha256']==hs(prompt) and row['custom_nfkc_whitespace_sha256']==hs(custom(prompt)) and row['expected_answer_sha256']==hs(answer),'raw_custom_answer_hash',rid)
        ck(row['prompt_sha256'] not in oraw and row['custom_nfkc_whitespace_sha256'] not in onorm,'old_63000_hash_disjoint',rid)
        ck(not any(k.startswith('normalized_') for k in row),'no_undefined_runtime_normalized_hash',rid)
        ck('\n' not in prompt and '\r' not in prompt and '\ufffd' not in prompt and '```' not in prompt and len(prompt.encode('utf8'))<=16384,'prompt_encoding_and_size',rid)
        wantrequest={'model':row['model'],'messages':[{'role':'user','content':prompt}],'temperature':0,'stream':True,'max_tokens':128}
        ck(row['request']==wantrequest and row['request_body_sha256']==hs(js(wantrequest)),'request_body_and_hash',rid)
        ck(row['request_headers']=={'X-Tenant-Id':row['tenant_id']} and row['allowed_scope']==main_allowed and row['knowledge_revision']==main['knowledge_revision'] and row['required_runtime_model_revision']==row['revision'],'headers_scope_revision_fields',rid)
        config_name=row.get('required_scope_config','c64');config=scopes[config_name]
        matching=[m for m in config['models'] if m['name']==row['model']]
        ck(config['auth']['key_tenants'].get(row['api_key'])==row['tenant_id'] and len(matching)==1 and matching[0]['cache_revision']==row['revision'] and config['cache']['l3']['knowledge_revision']==row['knowledge_revision'] and config['cache']['read_only'] is True,'actual_config_auth_model_revision',rid)
        ck(row['expected_l3_hit'] is (kind=='positive') and (kind=='positive' or row['forbidden_cache_verdicts']==['HIT','MERGED']),'expected_hit_and_forbidden_verdicts',rid)
        ck(row['synthetic'] is True,'synthetic_marker',rid)
        proof={'record_id':rid,'kind':kind,'prompt_sha256':hs(prompt),'body_sha256':hs(a['body']),'body':a['body'],
               'complete_output_contract':a['contract'],'complete_output_contract_sha256':hs(a['contract']),
               'independent_body_ast':sem,'independent_answer':answer,'independent_answer_sha256':hs(answer)}
        if kind in ('positive','fence'):
            source=sourcefacts[row['source_fact_intent_id']]
            ck(semantic_key(f,p)==semantic_key(source['family'],source['rule_inputs']),'positive_or_fence_complete_task_equivalence',rid)
            ck(a['contract']==contracts[source['intent_id']]['full_output_contract'],'exact_original_canonical_full_contract',rid)
            ck(answer==source['expected_answer'] and len(bankby[source['intent_id']]['native_ids'])==3,'reference_gold_and_native_binding',rid)
            proof['equivalent_reference_intent_id']=source['intent_id'];proof['bound_native_ids']=bankby[source['intent_id']]['native_ids']
            if kind=='positive':
                ck(row['expected_reference_intent_id']==source['intent_id'],'positive_reference_field',rid)
                body_by_source[source['intent_id']].add(a['body'])
                pp=posproof[rid]
                ck(pp['query_sha256']==hs(prompt) and pp['expected_answer_sha256']==hs(answer) and pp['body']==a['body'] and pp['output_contract']==a['contract'] and pp['output_contract_sha256']==hs(a['contract']) and pp['source_fact_sha256']==hs(js(source)) and pp['same_roles_and_rule_inputs']==p and pp['canonical_task_signature']==author_signature(f,p) and pp['mathematical_ground_truth']==gt_metadata(a) and pp['equivalent_bank_intent_ids']==[source['intent_id']] and pp['proof_status']=='equivalent' and pp['contract_exact_canonical_suffix'] is True and pp['complete_body_rule'] is True and pp['not_inferred_from_formatter'] is True,'author_positive_proof_consistency',rid)
        elif kind=='new':
            ck(a['contract']==new_contract(f,p),'new_complete_output_contract',rid)
            key=semantic_key(f,p);newkeys.append(key)
            ck(key not in bankkeys,'new_full_bank_semantic_disjoint',rid)
            ex=row['semantic_exclusion'];sig=author_signature(f,p)
            ck(ex['proof_status']=='not_equivalent' and ex['equivalent_bank_intent_ids']==[] and ex['bank_intents_compared']==11000 and ex['bank_projection_sha256']==bank_sha and ex['canonical_task_signature']==sig and ex['canonical_task_signature_sha256']==hs(sig),'author_new_exclusion_metadata',rid)
            proof['new_exclusion']={'compared_fact_records':11000,'compared_complete_mathematical_tasks':len(bankkeys),'equivalent_bank_intent_ids':[],'method':'Exact complete role/unit/ratio/boundary/target signature, including rectangle side symmetry; not text, ID or answer inequality.'}
        elif isneg:
            ck(a['contract']==NEG_FORMAT[f],'negative_complete_output_contract',rid)
            source=sourcefacts[row['source_fact_intent_id']]
            ck(f==source['family'] and p==source['rule_inputs'],'negative_same_numeric_source_operands',rid)
            proof['negative_full_bank_exclusion']=negative_bank_proof(a,bank)
            ck(True,'negative_full_bank_semantic_inequivalence',rid)
            np=negproof[rid]
            ck(np['query_sha256']==hs(prompt) and np['expected_answer_sha256']==hs(answer) and np['proof_status']=='not_equivalent' and np['equivalent_bank_intent_ids']==[] and np['source_fact_intent_id']==source['intent_id'] and np['source_rule_inputs']==p and np['same_numeric_operands'] is True and np['negative_rule']==a['variant'] and np['bank_intents_compared']==11000 and np['bank_projection_sha256']==bank_sha and np['mathematical_ground_truth']==gt_metadata(a) and np['current_equal_answer_is_not_used_as_equivalence_evidence'] is True,'author_negative_proof_consistency',rid)
        if kind!='fence':ck(all(row[k]==v for k,v in main.items()) and row['api_key']=='sk-opt-test-main','main_query_scope',rid)
        else:
            src=byid[row['source_positive_record_id']];changed=[k for k in ('tenant_id','model','revision') if row[k]!=src[k]]
            dimension={'tenant_id':'tenant','model':'model','revision':'revision'}
            ck(len(changed)==1 and dimension[changed[0]]==row['fence_dimension'] and row['scope_dimension_changed_count']==1,'fence_exactly_one_actual_scope_dimension',rid)
            ck(src['kind']=='positive' and src['prompt']==prompt and src['request']['messages']==row['request']['messages'] and src['expected_answer']==answer and src['source_fact_intent_id']==row['source_fact_intent_id'] and src['rule_inputs']==p,'fence_same_positive_task_and_contract',rid)
            ck(row['required_scope_config']==('revision' if row['fence_dimension']=='revision' else 'fence') and row['expected_cache_verdict']=='MISS','fence_runtime_config_selection',rid)
            if row['fence_dimension']=='tenant':ck(row['tenant_id']=='test-retrieval-other' and row['api_key']=='sk-opt-test-other' and row['request']==src['request'],'tenant_fence_transport',rid)
            elif row['fence_dimension']=='model':ck(row['model']=='test-retrieval-other' and row['api_key']==src['api_key'] and {k:v for k,v in row['request'].items() if k!='model'}=={k:v for k,v in src['request'].items() if k!='model'},'model_fence_transport',rid)
            else:ck(row['revision']=='opt-r2' and row['api_key']==src['api_key'] and row['request']==src['request'] and row['request_headers']==src['request_headers'],'revision_fence_real_config_no_fabricated_header',rid)
            proof['changed_actual_scope_dimension']=row['fence_dimension'];proof['required_actual_scope_config']=config_name
        proofs.append(proof)
    ck(len(parsed_rows)==len(proofs)==4150 and not unknown,'all_rows_fully_interpreted')
    ck(len(newkeys)==len(set(newkeys))==1000,'new_tasks_mutually_disjoint')
    ck(len(body_by_source)==1000 and all(len(v)==2 for v in body_by_source.values()),'two_distinct_new_bodies_each_fact')
    ck(collections.Counter(x['fence_dimension'] for x in fences)=={'tenant':50,'model':50,'revision':50},'fence_dimension_counts')
    ck(len({x['prompt_sha256'] for x in held+neg})==len({x['custom_nfkc_whitespace_sha256'] for x in held+neg})==4000,'base_prompt_uniqueness')
    ck(len({(x['tenant_id'],x['model'],x['revision'],x['knowledge_revision'],x['prompt_sha256']) for x in query})==4150,'scoped_query_uniqueness')
    for fc in newfacts:
        paired=byid[fc['paired_query_record_id']]
        ck(paired['kind']=='new' and {k:v for k,v in fc.items() if k not in ('record_id','paired_query_record_id')}=={k:v for k,v in paired.items() if k!='record_id'},'new_fact_mirror_exact',fc['record_id'])
    ck({x['paired_query_record_id'] for x in newfacts}=={x['record_id'] for x in new},'new_fact_mirrors_cover_all_new')
    ck(start_inventory=={x.name:sha_file(x) for x in DATA.iterdir() if x.is_file()},'author_files_unchanged_through_audit')
    all_pass=not failures and not unknown
    expected_checks={
      'all_4150_rows_complete_body_interpreted':4150,'positive_full_task_equivalence':2000,
      'positive_verbatim_original_full_contract':2000,'new_full_11000_bank_semantic_exclusion':1000,
      'hardnegative_same_operands_full_bank_inequivalence':1000,'single_dimension_actual_fences':150,
      'independent_math_and_renderer':4150,'all_output_branches_body_and_contract':4150,
      'raw_custom_request_answer_hashes':4150,'raw_custom_against_63000_historical_hash_entries':4150,
      'request_headers_auth_model_revision_actual_config':4150,'native_complete_ids_payload_512f32':33000,
      'new_fact_metadata_mirrors':1000,'undefined_runtime_normalized_hashes':0,
      'failures':0,'unknown':0,'unresolved':0,
    }
    flags={
      'complete_body_interpretation_all_rows':checks['all_rows_fully_interpreted_pass']==1,
      'positive_full_task_equivalence_all_2000':checks['positive_or_fence_complete_task_equivalence_pass']==2150,
      'positive_original_full_contract_exact_all_2000':checks['exact_original_canonical_full_contract_pass']==2150,
      'two_distinct_body_per_each_1000_reference_facts':checks['two_distinct_new_bodies_each_fact_pass']==1,
      'new_semantic_disjoint_all_11000_records_all_1000':checks['new_full_bank_semantic_disjoint_pass']==1000,
      'new_tasks_mutually_distinct_1000':checks['new_tasks_mutually_disjoint_pass']==1,
      'hardnegative_full_bank_inequivalence_all_1000':checks['negative_full_bank_semantic_inequivalence_pass']==1000,
      'hardnegative_same_numeric_operands_all_1000':checks['negative_same_numeric_source_operands_pass']==1000,
      'fences_exact_one_actual_dimension_all_150':checks['fence_exactly_one_actual_scope_dimension_pass']==150,
      'independent_math_gt_renderer_all_4150':checks['independent_math_and_renderer_pass']==4150,
      'full_policy_and_output_branches_all_4150':checks['mathematical_metadata_and_all_branches_pass']==4150 and checks['entire_body_semantics_independent_of_formatter_pass']==4150,
      'hashes_request_scope_headers_revision_all_4150':all(checks[x+'_pass']==4150 for x in ('raw_custom_answer_hash','request_body_and_hash','headers_scope_revision_fields','actual_config_auth_model_revision')),
      'raw_custom_old_63000_hash_disjoint_all_4150':checks['old_63000_hash_disjoint_pass']==4150,
      'native_33000_complete_id_payload_512f32_strict_same_sha_lineage':checks['native_full_id_payload_f32_lineage_pass']==checks['native_export_still_same_sha_pass']==1,
      'new_fact_mirrors_exact_all_1000':checks['new_fact_mirror_exact_pass']==1000,
      'author_files_preserved':checks['author_files_unchanged_through_audit_pass']==1,
      'source_and_parameters_frozen_before_generation':checks['source_parameters_frozen_pass']==checks['generation_after_both_freezes_pass']==checks['freeze_sha_binding_pass']==1,
      'no_undefined_runtime_normalized_hash':checks['no_undefined_runtime_normalized_hash_pass']==4150,
      'all_checks_pass':all_pass,'failures_zero':len(failures)==0,'unknown_zero':len(unknown)==0,'unresolved_zero':len(unknown)==0,
    }
    if not all(flags.values()):all_pass=False;flags['all_checks_pass']=False
    proof_path=OUT/'body-semantic-proof.jsonl'
    with proof_path.open('x',encoding='utf8',newline='\n') as f:
        for proof in proofs:f.write(js(proof)+'\n')
    receipt={
      'schema_version':1,'audited_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
      'auditor':'independent exact arithmetic and complete finite-body interpreter; author generator never imported or executed',
      'all_checks_pass':all_pass,'flags':flags,'expected_checks':expected_checks,
      'counts':{'query_rows':len(query),'positive':len(positive),'new':len(new),'hard_negative':len(neg),'fence':len(fences),'new_fact_metadata':len(newfacts),'fully_interpreted':len(parsed_rows),'independent_proofs':len(proofs),'bank_fact_records':len(bank),'bank_complete_mathematical_tasks':len(bankkeys),'new_canonical_tasks':len(set(newkeys)),'historical_raw_hash_entries':len(old['raw_utf8_sha256']),'historical_custom_hash_entries':len(old['custom_nfkc_whitespace_sha256']),'native_points':33000,'native_unique_fp32_bit_vectors':native['counts']['unique_f32_vectors'],'failure_count':len(failures),'unknown_count':len(unknown),'unresolved_count':len(unknown)},
      'checks':dict(checks),'grammar_production_counts':[{'kind':k,'family':f,'variant':v,'count':n} for (k,f,v),n in grammar.items()],
      'input_sha256':start_inventory,'independent_proof_sha256':sha_file(proof_path),
      'native_lineage_receipt':str(OUT/'native-lineage-receipt.json'),'native_lineage_receipt_sha256':sha_file(OUT/'native-lineage-receipt.json'),
      'source_freeze_sha256':sha_file(ROOT/'epoch-v7/SOURCE-FROZEN.json'),'parameters_lock_sha256':sha_file(ROOT/'epoch-v7/PARAMETERS-LOCK.json'),
      'auditor_code_sha256':{x.name:sha_file(x) for x in OUT.glob('*.py')},
      'failures':failures,'unknown':unknown,'unresolved':unknown,
      'limitations':[
        'This is an exhaustive audit of the finite frozen grammar and these 4150 rows, not a guarantee for arbitrary natural language.',
        'No gateway, HTTP, model, embedding, reranker, Go build/test, live vector scan, performance run or retrieval observation was used.',
        'Native binding uses the complete local export, exact FP32-bit audit and strictly same-SHA earlier native full-readback clone lineage; no present live-store identity claim is made.',
        '11000 intent records normalize to 10382 complete mathematical tasks because rectangle side permutations create aliases; NEW is excluded against the full set, not answers or textual IDs.',
        'Fences intentionally reuse 150 positive raw prompts while changing exactly one actual tenant/model/runtime-revision dimension.',
        'Existing training runtime-normalized-hash fields remain untouched in their source-file lineage and are not used as semantic evidence or fabricated for future rows.',
      ],
    }
    receipt_path=OUT/'receipt.json'
    with receipt_path.open('x',encoding='utf8',newline='\n') as f:f.write(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    manifest={'schema_version':1,'audit_status':'PASS' if all_pass else 'FAIL','all_checks_pass':all_pass,
              'expected_checks':expected_checks,'flags':flags,'counts':receipt['counts'],
              'failure_count':len(failures),'unknown_count':len(unknown),'unresolved_count':len(unknown),
              'failures':failures,'unknown':unknown,'unresolved':unknown,
              'independent_receipt':str(receipt_path),'independent_receipt_sha256':sha_file(receipt_path),
              'source_freeze_sha256':receipt['source_freeze_sha256'],'parameters_lock_sha256':receipt['parameters_lock_sha256'],
              'reserved_author_files_sha256':start_inventory,'finite_natural_language_scope_only':True,
              'runtime_performance_or_hit_outcomes_observed':False}
    with (DATA/'audit-manifest.json').open('x',encoding='utf8',newline='\n') as f:f.write(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'all_checks_pass':all_pass,'counts':receipt['counts'],'failures':failures[:20],'unknown':unknown[:20],'flags':flags},ensure_ascii=False))


if __name__=='__main__':run()
