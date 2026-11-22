"""Check public fixture definitions only. Never simulate a product guard verdict."""
import copy,json,hashlib
from pathlib import Path

ROOT=Path(__file__).resolve().parent
encode=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
hashdoc=lambda v:hashlib.sha256(encode(v)).hexdigest()
scopes=('tenant_scope','model_scope','revision_scope','knowledge_scope','constraint_scope','extra_scope','prompt_scope')
base={'scopes':{k:'synthetic-'+k for k in scopes},'session':'','evidence':'',
      'facts':{'length_cm':14,'width_cm':9},'answer_integer':126,'stored_at':100,'expires_at':2000,'observed_at':1000}
cases=[]
def add(name,candidate,check):
    assert check,'bad offline fixture definition: '+name
    cases.append({'name':name,'base_input':base,'candidate_input':candidate,
        'base_input_document_sha256':hashdoc(base),'candidate_input_document_sha256':hashdoc(candidate),
        'recipe_definition_check':'PASS','Go_product_oracle':'NOT_RUN',
        'hash_contract':'Canonical synthetic review document only; not production scope/BuildKey or HTTP wire'})
add('positive',copy.deepcopy(base),True)
for scope in scopes:
    candidate=copy.deepcopy(base);candidate['scopes'][scope]+='-other'
    add(scope,candidate,sum(candidate['scopes'][k]!=base['scopes'][k] for k in scopes)==1)
for name,field in [('history','session'),('tool_evidence','evidence')]:
    candidate=copy.deepcopy(base);candidate[field]='public-synthetic-context'
    add(name,candidate,candidate['scopes']==base['scopes'] and bool(candidate[field]))
candidate=copy.deepcopy(base);candidate['facts']={'length_cm':21,'width_cm':6}
add('same_answer_different_fact',candidate,candidate['facts']!=base['facts'] and 21*6==14*9==126)
candidate=copy.deepcopy(base);candidate['expires_at']=999
add('expiry',candidate,candidate['expires_at']<candidate['observed_at'])
assert len(cases)==12
out=ROOT/'PUBLIC-CONTROLS-INPUTS.json'
out.write_text(json.dumps({'cases':cases,'product_execution':'NOT_RUN','kind':'Public synthetic fixture input definitions only'},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
report={'recipes':12,'input_definition_checks_pass':12,'Go_product_oracles':'NOT_RUN',
    'input_sha256':hashlib.sha256(out.read_bytes()).hexdigest(),
    'Go_test_source_sha256':hashlib.sha256((ROOT/'source/internal/cache/semantic_diagnostic_v13_test.go').read_bytes()).hexdigest(),
    'additional_Go_expiry_across_reviewer_oracle':'NOT_RUN','no_product_oracle_emulated':True}
(ROOT/'PUBLIC-CONTROLS-VALIDATION.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report))
