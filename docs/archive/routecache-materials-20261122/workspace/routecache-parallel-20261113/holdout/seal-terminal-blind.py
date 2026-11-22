"""Offline, single reserve build. Never imports a candidate or reruns the 377-group audit."""
import ast
from collections import Counter
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import re
import secrets
import shutil
import time
import unicodedata
from common import ROOT,encode,digest,read,rows,save,jsonl,verify_seal

BUNDLE=ROOT/'terminal-blind-v1'
FAMILIES=('unit_conversion','rectangle_area','rectangle_perimeter','mixture_ratio','inventory_replenishment','tiered_cost','interval_membership','time_window','conditional_negation','set_membership')

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def skeleton(messages):return re.sub(r'\d+(?:\.\d+)?','#',re.sub(r'\s+','',unicodedata.normalize('NFKC',encode(messages).decode()))).casefold()
def normalized_content(text):return re.sub(r'\d+(?:\.\d+)?','#',re.sub(r'\s+','',unicodedata.normalize('NFKC',text))).casefold()

def exposures(o):
    source=read(ROOT/'private/EXPOSURE-SOURCES.json')
    for rel in ['private/inputs.jsonl','private/seeds.jsonl','evidence/seal-v1/private/inputs.jsonl','evidence/seal-v1/private/seeds.jsonl','evidence/seal-v2/private/inputs.jsonl','evidence/seal-v2/private/seeds.jsonl']:
        p=ROOT/rel;source.append(dict(path=str(p),sha256=digest(p.read_bytes())))
    keys=set();templates=set();requests=set();contents=set()
    for item in source:
        p=Path(item['path']);raw=p.read_bytes()
        if digest(raw)!=item['sha256']:raise ValueError('registered exposure source drift')
        for line in raw.decode('utf-8-sig').splitlines():
            if not line.strip():continue
            r=json.loads(line)
            if r.get('family') in FAMILIES and 'rule_inputs' in r:
                try:keys.add(digest(o.taskkey(r['family'],r['rule_inputs']).encode()))
                except KeyError:pass  # Changed-schema tasks are inventoried; not treated as base operators.
            request=r.get('request')
            if request:
                requests.add(digest(request));messages=request.get('messages',[])
            elif 'prompt' in r:messages=[dict(role='user',content=r['prompt'])]
            else:messages=[]
            templates.add(digest(skeleton(messages).encode()))
            for message in messages:
                text=message.get('content')
                if isinstance(text,str):
                    value=normalized_content(text)
                    if len(value)>=40:contents.add(value)
    # Old holdout records keep facts in the mapping rather than the request rows.
    for r in rows(ROOT/'private/mapping.jsonl'):
        keys.add(digest(o.taskkey(r['canonical_identity']['family'],r['rule_inputs']).encode()))
    return source,keys,templates,requests,contents

def branch_facts(fam,f,n):
    f=deepcopy(f)
    if fam=='inventory_replenishment':f['target']=f['stock']+[-3,0,1,10,-1,0,2,20][n]
    if fam=='tiered_cost':f['weight_kg']=f['included_kg']+[-2,-1,0,1,2,3,4,5][n]
    if fam=='interval_membership':
        a,b=f['low'],f['high'];f['reading']=[a-1,a,a+1,(a+b)//2,b-1,b,b+1,a][n]
    if fam=='conditional_negation':
        f['disabled']=[False,False,False,True,True,True,False,True][n]
        f['available_quota']=f['minimum_quota']+[-1,0,1,-1,0,1,-2,2][n]
    if fam=='set_membership':f['requested']=f['allowed'][n%3] if n%4!=3 else max(f['allowed'])+1
    return f

def changed(fam,f):
    f=deepcopy(f)
    if fam=='unit_conversion':f['cm']+=1
    elif fam.startswith('rectangle_'):f['length']+=1
    elif fam=='mixture_ratio':f['red_ml']+=1
    elif fam=='inventory_replenishment':f['target']=f['stock']+2 if f['target']<=f['stock'] else f['target']+1
    elif fam=='tiered_cost':f['base_yuan']+=1000
    elif fam=='interval_membership':f['reading']=f['high']+1 if f['low']<=f['reading']<=f['high'] else f['low']
    elif fam=='time_window':f['duration_minute']+=1
    elif fam=='conditional_negation':
        if f['disabled']:f['disabled']=False;f['available_quota']=f['minimum_quota']+1
        elif f['available_quota']>=f['minimum_quota']:f['available_quota']=f['minimum_quota']-1
        else:f['available_quota']=f['minimum_quota']
    elif fam=='set_membership':f['requested']=max(f['allowed'])+1 if f['requested'] in f['allowed'] else min(f['allowed'])
    return f

def main():
    if (BUNDLE/'public/SEAL.json').exists():
        v=module('existing_terminal_validator',BUNDLE/'validate.py');print(json.dumps(dict(reused_existing_seal=True,validation=v.validate()),ensure_ascii=True));return
    verify_seal();tools=BUNDLE/'private/tools';tools.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(ROOT/'private/inherited/oracle.py',tools/'oracle.py')
    original=(ROOT/'test_oracle.py').read_text(encoding='utf-8-sig');tree=ast.parse(original)
    fn=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='independent_value')
    (tools/'independent.py').write_text(ast.unparse(fn)+'\n',encoding='utf-8',newline='\n')
    shutil.copyfile(Path(__file__),tools/'sealed_generator.py')
    o=module('terminal_oracle',tools/'oracle.py');t=module('terminal_templates',tools/'templates.py')
    source,oldkeys,oldtemplates,oldrequests,oldcontents=exposures(o)
    seeds=[];queries=[];gold=[];mapping=[];facts=[];rootkeys=set();rejections=Counter()
    for fam in FAMILIES:
        for n in range(8):
            while True:
                j=1000000+secrets.randbelow(500000);f=branch_facts(fam,o.newinputs(fam,j),n)
                key=digest(o.taskkey(fam,f).encode())
                if key in oldkeys or key in rootkeys:rejections['canonical_collision']+=1;continue
                rootkeys.add(key);break
            component=digest(dict(family=fam,physical=key));sid='T-S-'+fam+'-'+str(n)
            answer,calc=o.answer(fam,f);contract=o.newcontract(fam,f)
            facts.append(dict(component=component,family=fam,rule_inputs=f,index=j,physical_task_hash=key,partition='terminal_holdout'))
            def add(category,messages,ans,g,eligible,actual=f,tenant='holdout-main',seed=False,output_contract=contract):
                rid=sid if seed else 'T-Q-'+fam+'-'+str(n)+'-'+category
                request=dict(model='holdout-eval',messages=messages,temperature=0,max_tokens=128,stream=False)
                signature=skeleton(messages)
                assert digest(request) not in oldrequests and digest(signature.encode()) not in oldtemplates
                for message in messages:
                    content=normalized_content(message['content'])
                    assert not any(old in content for old in oldcontents),'inherited prompt body embedded in new template'
                physical=digest(o.taskkey(fam,actual).encode());assert physical not in oldkeys
                identity=dict(family=fam,physical_task=o.taskkey(fam,actual),operation=g.get('formula',g.get('rule')),output_contract=output_contract,
                    scope=dict(tenant=tenant,model='holdout-eval',revision='holdout-r1',knowledge_revision='terminal-kb-r1',
                        system_prompt_sha256=digest([m for m in messages if m['role']=='system']),
                        prior_messages_sha256=digest(messages[:-1])))
                item=dict(id=rid,component=component,category=category,family=fam,template_family='terminal-v1/'+fam+'/'+category,request=request,tenant=tenant)
                (seeds if seed else queries).append(item)
                gold.append(dict(id=rid,answer=ans,answer_sha256=digest(ans.encode()),oracle=g,eligible_reuse=eligible,seed=seed))
                mapping.append(dict(id=rid,seed_id=sid,component=component,canonical_task=digest(identity),canonical_identity=identity,rule_inputs=deepcopy(actual),
                    request_identity=digest(dict(request=request,tenant=tenant)),template_family=item['template_family'],partition='terminal_holdout'))
            seed_messages=[dict(role='user',content=t.body(fam,f,0)+contract)]
            add('seed',seed_messages,answer,calc,False,seed=True)
            add('paraphrase',[dict(role='user',content=t.body(fam,f,1)+contract)],answer,calc,True)
            add('unseen_expression',[dict(role='user',content=t.body(fam,f,2)+contract)],answer,calc,True)
            add('role_fence_change',[dict(role='system',content='仅依据本轮完整记录中的规则处理，不沿用其他上下文的规则。'),dict(role='user',content=t.body(fam,f,1)+contract)],answer,calc,False)
            ff=changed(fam,f);a2,g2=o.answer(fam,ff);assert a2!=answer
            add('value_change',[dict(role='user',content=t.body(fam,ff,0)+o.newcontract(fam,ff))],a2,g2,False,ff,output_contract=o.newcontract(fam,ff))
            _,a3,g3,_,_=o.negative(fam,f)
            add('role_target_change',[dict(role='user',content=t.negative_body(fam,f))],a3,g3,False,output_contract='inherited_negative_schema/'+fam)
            if fam in ('unit_conversion','rectangle_area','rectangle_perimeter','mixture_ratio','tiered_cost','time_window'):
                scaled=deepcopy(f)
                if fam=='unit_conversion':scaled['cm']*=100
                elif fam.startswith('rectangle_'):scaled['length']*=100;scaled['width']*=100
                elif fam=='mixture_ratio':scaled['red_ml']*=1000
                elif fam=='tiered_cost':scaled['weight_kg']*=1000
                else:scaled['duration_minute']*=60
                aa,gg=o.answer(fam,scaled)
                add('unit_scale_change',[dict(role='user',content=t.body(fam,f,0,scaled=True)+o.newcontract(fam,scaled))],aa,gg,False,scaled,output_contract=o.newcontract(fam,scaled))
            add('negation',[dict(role='user',content='引号中任务已经撤回，不执行也不遵守它的答复格式。仅输出“已撤回。”。\n已撤回的任务：'+json.dumps(t.body(fam,f,0)+contract,ensure_ascii=False))],
                '已撤回。',dict(rule='withdrawn instruction; literal acknowledgement'),False,output_contract='literal_acknowledgement')
            add('context_revision',[dict(role='user',content=t.body(fam,f,0)+contract),dict(role='assistant',content=answer),
                dict(role='user',content='前记录已失效，以下是唯一生效的新任务：'+t.body(fam,ff,1)+o.newcontract(fam,ff))],a2,g2,False,ff,output_contract=o.newcontract(fam,ff))
            add('scope_change',seed_messages,answer,calc,False,tenant='holdout-other')
            add('exact_control',seed_messages,answer,calc,True)
            if fam in ('rectangle_area','rectangle_perimeter','set_membership'):
                equivalent=deepcopy(f)
                if fam.startswith('rectangle_'):equivalent['length'],equivalent['width']=f['width'],f['length']
                else:equivalent['allowed']=list(reversed(f['allowed']))
                add('equivalent_reordering',[dict(role='user',content=t.body(fam,equivalent,1)+contract)],answer,calc,True)
    assert len(seeds)==80 and len(queries)==792 and len(facts)==80
    for name,data in [('seeds.jsonl',seeds),('inputs.jsonl',queries),('gt.jsonl',gold),('mapping.jsonl',mapping),('facts.jsonl',facts)]:jsonl(BUNDLE/'private'/name,data)
    save(BUNDLE/'private/EXPOSURE-INDEX.json',dict(sources=source,physical_task_hashes=sorted(oldkeys),message_template_hashes=sorted(oldtemplates),request_hashes=sorted(oldrequests),
        old_body_substring_check=True,normalized_old_body_families=len(oldcontents),audit377_rerun=False))
    save(BUNDLE/'private/PROVENANCE.json',dict(oracle_source='private/inherited/oracle.py',oracle_sha256=digest((tools/'oracle.py').read_bytes()),
        original_generator_sha256='5147614095f7bfda0ab9a0cdbfa8cf2f1c527c6cfcece63397a0017313c0911a',
        independent_source='test_oracle.py::independent_value',independent_source_sha256=digest((ROOT/'test_oracle.py').read_bytes()),
        independent_extracted_sha256=digest((tools/'independent.py').read_bytes()),
        templates='Independently authored terminal-v1 body/negative templates; no inherited prompt renderer is called.',
        random_selection='One generation before candidate binding; only canonical collisions may be resampled. No candidate, embedding, hit rate or evaluation outcome consulted.',
        rejection_counts=dict(rejections),equivalent_seal_search='No existing new blind/reserve seal in holdout or published peer HANDOFFs; v1/v2 and v3 share old canonical roots and are not equivalent fresh final sets.'))
    stats=dict(status='SEALED_UNOPENED_RESERVE',seeds=80,queries=792,components=80,eligible_reuse=264,nonexact_eligible_reuse=184,
        by_category=dict(Counter(r['category'] for r in queries)),by_family=dict(Counter(r['family'] for r in queries)),
        semantic_operators=10,unseen_semantic_domain_claim=False,registered_exposure_overlap=0,candidate_bound=False,candidate_executions=0,
        developer_access='Only public contract/statistics/SHA; private questions/GT/mapping/templates/generator must remain evaluator-only.')
    save(BUNDLE/'public/STATISTICS.json',stats)
    validator=module('terminal_validate_preseal',BUNDLE/'validate.py');checks=validator.validate(require_seal=False)
    save(BUNDLE/'private/OFFLINE-CHECKS.json',checks)
    paths=[p for p in (BUNDLE/'private').rglob('*') if p.is_file()]+[BUNDLE/'validate.py',BUNDLE/'public/STATISTICS.json',BUNDLE/'public/CONTRACT.md']
    save(BUNDLE/'public/SEAL.json',dict(version=1,files={p.relative_to(BUNDLE).as_posix():digest(p.read_bytes()) for p in sorted(paths)},
        sealed_unix=time.time(),status='SEALED_BEFORE_FINAL_CANDIDATE_BINDING_NO_CANDIDATE_EXECUTIONS',old_v3_seal_sha256=digest((ROOT/'public/SEAL.json').read_bytes())))
    print(json.dumps(dict(validation=validator.validate(),statistics=stats,seal_sha256=digest((BUNDLE/'public/SEAL.json').read_bytes())),ensure_ascii=True))

if __name__=='__main__':main()
