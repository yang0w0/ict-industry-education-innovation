"""Evaluator-only fresh task components; never disclose private files to developers."""
from collections import Counter, defaultdict
import importlib.util
import re
import secrets
import sys
import unicodedata
from common import ROOT, digest, encode, read, rows, save, jsonl
from private_templates import body as fresh_body, negative_body

BASE = ROOT.parents[1]
OLD = BASE/'l3-retrieval-opt-20261111-01'
PRIVATE = ROOT/'private'
FAMILIES = ('unit_conversion','rectangle_area','rectangle_perimeter','mixture_ratio',
            'inventory_replenishment','tiered_cost','interval_membership','time_window',
            'conditional_negation','set_membership')

def oracle():
    spec = importlib.util.spec_from_file_location('inherited_oracle', PRIVATE/'inherited/oracle.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def skeleton(messages):
    text = unicodedata.normalize('NFKC', encode(messages).decode())
    return re.sub(r'\d+(?:\.\d+)?', '#', re.sub(r'\s+', '', text)).casefold()

def audit_exposed(o):
    inherited = PRIVATE/'inherited'
    audit = read(inherited/'canonical-split-audit-01.json')
    path = OLD/'final-v7-positive-queries.jsonl'
    assert digest(path.read_bytes()) == audit['source_sha256']
    exposed = rows(path)
    old = read(inherited/'dataset-split.json')
    split = {i:p for p in ('tuning','holdout') for i in old[p+'_intents']}
    groups = defaultdict(list)
    for row in exposed:
        f = dict(row['rule_inputs'])
        if row['family'] in ('rectangle_area','rectangle_perimeter'):
            f = dict(unordered_dimensions_cm=sorted([f['length'],f['width']]))
        if row['family'] == 'set_membership':
            f['allowed'] = sorted(set(f['allowed']))
        key = digest(dict(family=row['family'],facts=f,scope=row['allowed_scope']))
        assert audit['assignments'][row['intent_id']]['canonical_group'] == key
        groups[key].append(row)
    crossed = {k:v for k,v in groups.items() if len({split[r['intent_id']] for r in v}) > 1}
    count = sum(map(len, crossed.values()))
    assert len(groups) == audit['canonical_groups'] == 996
    assert len(crossed) == audit['original_cross_partition_groups'] == 377
    assert count == audit['original_cross_partition_records'] == 762
    by_family = dict(Counter(v[0]['family'] for v in crossed.values()))
    assert by_family == audit['cross_partition_by_family']
    save(PRIVATE/'LEAKAGE-REVIEW.json', dict(groups=996,crossed=377,records=762,by_family=by_family,
         original_audit_sha256=digest((inherited/'canonical-split-audit-01.json').read_bytes()),
         review='Recomputed assignment identity and 377 cross-side memberships only; no old service/audit driver rerun.',
         old_data_status='EXPOSED_DEVELOPMENT_ONLY'))
    paths = {path}
    for directory in ['corpus-10k-expanded','fresh-v4','fresh-v5','fresh-v6','fresh-v7']:
        paths.update((OLD/directory).glob('*.jsonl'))
    keys, templates, requests, sources = set(), set(), set(), []
    for p in sorted(paths):
        raw = p.read_bytes()
        sources.append(dict(path=str(p),sha256=digest(raw)))
        for line in raw.decode('utf-8-sig').splitlines():
            if not line.strip(): continue
            r = __import__('json').loads(line)
            if r.get('family') in FAMILIES and 'rule_inputs' in r:
                try:
                    keys.add(o.taskkey(r['family'],r['rule_inputs']))
                except KeyError:
                    # Some prior hard negatives change the task and its typed input schema.
                    # Keep their full identity; do not pretend they use the base operator.
                    keys.add(encode(dict(family=r['family'],rule=r.get('answer_rule'),facts=r['rule_inputs'])).decode())
            if 'request' in r:
                messages = r['request'].get('messages',[])
                templates.add(skeleton(messages)); requests.add(digest(r['request']))
            elif 'prompt' in r:
                templates.add(skeleton([dict(role='user',content=r['prompt'])]))
    save(PRIVATE/'EXPOSURE-SOURCES.json', sources)
    return keys, templates, requests

def swapped(fam, f):
    f = dict(f)
    pairs = {'rectangle_area':('length','width'),'rectangle_perimeter':('length','width'),
             'mixture_ratio':('red_ml','blue_per_red'),'inventory_replenishment':('stock','target'),
             'tiered_cost':('base_yuan','extra_yuan_per_kg'),'interval_membership':('reading','low'),
             'time_window':('start_minute','duration_minute'),
             'conditional_negation':('available_quota','minimum_quota')}
    if fam in pairs:
        a,b = pairs[fam]; f[a],f[b] = f[b],f[a]
        if fam.startswith('rectangle_'): f['length'] += 1  # dimension exchange alone is equivalent
        if fam == 'time_window': f['start_minute'] %= 1440
        if fam == 'interval_membership': f['reading'] = f['high']+1
    elif fam == 'set_membership': f['requested'] = max(f['allowed'])+1
    else: f['cm'] += 1
    return f

def main():
    o = oracle()
    exposed, old_templates, old_requests = audit_exposed(o)
    # Random seed is sealed evaluator material. Deterministic replay uses the saved indices.
    indices = read(sys.argv[1])['indices'] if len(sys.argv)>1 else [secrets.randbelow(500000)+100000 for _ in range(6)]
    scope = dict(tenant='holdout-main',model='holdout-eval',revision='holdout-r1')
    records, seeds, gt, mapping = [], [], [], []
    newkeys, template_keys = set(), set()
    for fam in FAMILIES:
        for n,j in enumerate(indices):
            f = o.newinputs(fam,j)
            if fam == 'conditional_negation': f['disabled']=False; f['available_quota']=f['minimum_quota']+3
            if fam == 'interval_membership': f['reading']=f['low']
            if fam == 'tiered_cost': f['weight_kg']=f['included_kg']+7
            key = o.taskkey(fam,f)
            assert key not in exposed and key not in newkeys
            newkeys.add(key)
            component = digest(dict(task=key,scope=scope))
            # A fresh anchor rendering; all related requests stay in this single evaluator component.
            def render(facts):
                names = dict(length='长',width='宽',cm='长度',red_ml='红颜料毫升',blue_per_red='蓝红体积倍数',
                    stock='库存',target='目标',base_yuan='基本费',included_kg='首重千克',weight_kg='重量千克',
                    extra_yuan_per_kg='续重单价',low='下界',high='上界',reading='实测',start_minute='第0天起点分钟',
                    duration_minute='持续分钟',minimum_quota='最低额度',available_quota='现有额度',disabled='已停用',
                    allowed='完整白名单',requested='申请数量')
                values='；'.join(names[k]+'='+str(v) for k,v in facts.items())
                return '独立核算单。'+values+'。'+o.newcontract(fam,facts)
            # The oracle is inherited; the prompt renderer is independently authored.
            body = inherited_body(fam,f,o)
            contract=o.newcontract(fam,f)
            answer,calc=o.answer(fam,f)
            seed_id=f'S-{fam}-{n:02}'
            def add(category, messages, gold, formula, positive, facts=f, tenant='holdout-main', seed=False):
                rid = seed_id if seed else f'Q-{fam}-{n:02}-{category}'
                request=dict(model=scope['model'],messages=messages,temperature=0,max_tokens=128,stream=False)
                item=dict(id=rid,component=component,category=category,family=fam,
                          template_family='holdout-v1/'+category,request=request,tenant=tenant)
                assert digest(request) not in old_requests
                # Exact control deliberately repeats its private seed, never an exposed development request.
                template_keys.add(skeleton(messages))
                assert skeleton(messages) not in old_templates
                (seeds if seed else records).append(item)
                gt.append(dict(id=rid,answer=gold,oracle=formula,eligible_reuse=positive,seed=seed,
                               answer_sha256=digest(gold.encode())))
                identity=dict(family=fam,physical_task=o.taskkey(fam,facts),operation_rule=formula,
                              scope=dict(scope,tenant=tenant))
                mapping.append(dict(id=rid,seed_id=seed_id,component=component,
                    canonical_task=digest(identity),canonical_identity=identity,rule_inputs=facts,
                    request_identity=digest(request),
                    template_family=item['template_family'],partition='evaluator_holdout',
                    reused_source_answer=gold==answer,required_scope=dict(scope,tenant=tenant)))
            seed_messages=[dict(role='user',content='核算记录：'+body+contract)]
            add('seed',seed_messages,answer,calc,False,seed=True)
            add('synonym',[dict(role='user',content=fresh_body(fam,f,1)+contract)],answer,calc,True)
            add('unseen_expression',[dict(role='user',content=fresh_body(fam,f,2)+contract)],answer,calc,True)
            add('role_redistribution',[dict(role='system',content='按用户给出的完整规则和输出要求核算。'),dict(role='user',content=fresh_body(fam,f,1)+contract)],answer,calc,True)
            ff=swapped(fam,f)
            ans2,calc2=o.answer(fam,ff)
            if ans2 == answer:
                ff=o.newinputs(fam,j+50001);ans2,calc2=o.answer(fam,ff)
            assert ans2 != answer
            assert o.taskkey(fam,ff) not in exposed
            add('role_numeric_swap',[dict(role='user',content='已更换参数角色，本次全部采用：'+inherited_body(fam,ff,o)+o.newcontract(fam,ff))],ans2,calc2,False,ff)
            unused_old_prompt,ans3,calc3,why,witness=o.negative(fam,f)
            neg=negative_body(fam,f)
            assert ans3 != answer
            add('unit_target_swap',[dict(role='user',content='相同数字对应另一量纲或计算目标。'+neg)],ans3,calc3,False)
            if fam in ('unit_conversion','rectangle_area','rectangle_perimeter','mixture_ratio','tiered_cost','time_window'):
                scaled=dict(f)
                scaled_body=fresh_body(fam,f,0,scaled=True)
                if fam=='unit_conversion':
                    scaled['cm']*=100
                elif fam.startswith('rectangle_'):
                    scaled['length']*=100;scaled['width']*=100
                elif fam=='mixture_ratio':
                    scaled['red_ml']*=1000
                elif fam=='tiered_cost':
                    scaled['weight_kg']*=1000
                else:
                    scaled['duration_minute']*=60
                scaled_answer,scaled_calc=o.answer(fam,scaled)
                assert scaled_body!=body and scaled_answer!=answer
                add('unit_scale_swap',[dict(role='user',content='请注意本单的输入计量单位。'+scaled_body+o.newcontract(fam,scaled))],
                    scaled_answer,scaled_calc,False,scaled)
            # Explicit negation changes the requested output while retaining all original numeric distractors.
            no='本次不执行下列核算，只回复“已取消”。待取消原单：'+body+contract
            add('negation',[dict(role='user',content=no)],'已取消',dict(rule='cancelled instruction; literal acknowledgement'),False)
            add('context_change',[dict(role='user',content=body+contract),dict(role='assistant',content=answer),
                dict(role='user',content='撤销上一组数据。当前完整任务改为：'+inherited_body(fam,ff,o)+o.newcontract(fam,ff))],ans2,calc2,False,ff)
            add('scope_change',[dict(role='user',content='核算记录：'+body+contract)],answer,calc,False,tenant='holdout-other')
            add('exact_control',seed_messages,answer,calc,True)
    assert len(records)==576 and len(seeds)==60
    assert len({r['id'] for r in records+seeds})==636
    PRIVATE.mkdir(exist_ok=True)
    jsonl(PRIVATE/'seeds.jsonl',seeds);jsonl(PRIVATE/'inputs.jsonl',records)
    jsonl(PRIVATE/'gt.jsonl',gt);jsonl(PRIVATE/'mapping.jsonl',mapping)
    save(PRIVATE/'GENERATION.json',dict(indices=indices,canonical_root_groups=len(newkeys),templates=len(template_keys),
        inherited_oracle='private/inherited/oracle.py',exposed_canonical_overlap=0,exposed_template_overlap=0,
        component_rule='All anchor and transformed descendants are evaluator-only; no component is sent to development.',
        template_rule='Independently authored body and negative renderers; not old prompt bodies with prefixes. Surface families disjoint from inventoried exposed templates. Ten semantic operators inherited; unseen semantic domains NOT claimed.',
        scope_rule='Scope negatives must not reuse across tenant even when answer text happens to agree.',
        replay='Saved input/GT/mapping bytes are authoritative. indices support generation provenance, not a tunable random retry.'))
    public=dict(seeds=60,queries=576,by_family=dict(Counter(r['family'] for r in records)),
        by_category=dict(Counter(r['category'] for r in records)),eligible_reuse=sum(g['eligible_reuse'] for g in gt),
        contract_version='3',terminal_status='SEALED_NOT_RUN',old_crossed_groups=377,
        developer_access='Only this public directory; private input, GT, mappings, oracle and generation code must not be used for tuning.')
    save(ROOT/'public/STATISTICS.json',public)
    paths=[p for p in PRIVATE.rglob('*') if p.is_file()]
    paths.extend(ROOT/p for p in ['bootstrap.py','common.py','generate.py','private_templates.py'])
    save(ROOT/'public/SEAL.json',dict(version=3,files={p.relative_to(ROOT).as_posix():digest(p.read_bytes()) for p in sorted(paths)},
         status='SEALED_BEFORE_CANDIDATE_BINDING_AND_ANY_TERMINAL_RUN'))
    print(encode(public).decode())

def inherited_body(fam,f,o):
    return fresh_body(fam,f,0)

if __name__=='__main__': main()
