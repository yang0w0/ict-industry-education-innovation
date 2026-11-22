"""Offline terminal bundle verification only. Never opens a candidate or service."""
from collections import Counter,defaultdict
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent

def encode(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
def digest(value):return hashlib.sha256(value if isinstance(value,bytes) else encode(value)).hexdigest()
def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def rows(path):return [json.loads(x) for x in Path(path).read_text(encoding='utf-8-sig').splitlines() if x.strip()]

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def independent_answer(fam,formula,f,value):
    if formula.startswith('divmod('):
        day,minute=divmod(value,1440);clock=f'{minute//60:02d}:{minute%60:02d}'
        return f'事件时间为第 {day} 天 {clock}（参考当天为第 0 天）。' if '-' in formula else f'完成时间为第 {day} 天 {clock}（开始当天为第 0 天）。'
    special={
        '(cm*10)^3':f'体积为 {value} 立方毫米。',
        'length^2+width^2':f'对角线平方为 {value} 平方厘米。',
        '2*length+width':f'边框总长为 {value} 厘米。',
        'red_ml+blue_red_difference_ml':f'蓝颜料为 {value} 毫升。',
        'stock+received':f'入库后共有 {value} 件。',
        'weight*base_rate+max(0,weight-included)*extra_rate':f'本次运费为 {value} 元。',
        'low<reading<high':f"本次{'允许' if value else '不允许'}。",
        'not disabled and available_quota<minimum_quota':f"操作判定：{'允许' if value else '拒绝'}。",
        'requested in (set(allowed)-{max(allowed)})':f"数量审核：{'通过' if value else '不通过'}。"}
    if formula in special:return special[formula]
    if fam=='unit_conversion':return f'换算结果为 {value} 毫米。'
    if fam=='rectangle_area':return f'面积为 {value} 平方厘米。'
    if fam=='rectangle_perimeter':return f'周长为 {value} 厘米。'
    if fam=='mixture_ratio':return f'需要蓝颜料 {value} 毫升。'
    if fam=='inventory_replenishment':return f'需要补货 {value} 件。'
    if fam=='tiered_cost':return f'运费为 {value} 元。'
    if fam=='interval_membership':return f"{'允许' if value else '不允许'}：读数 {f['reading']}，允许的闭区间为 [{f['low']}, {f['high']}]。"
    if fam=='set_membership':return f"{'通过' if value else '不通过'}：请求数量 {f['requested']}，允许集合为 {f['allowed']}。"
    if fam=='conditional_negation':
        q,m=f['available_quota'],f['minimum_quota']
        if f['disabled']:return '拒绝操作：账户已停用。'
        if q>=m:return f'允许操作：账户未停用，额度 {q} 满足不少于 {m} 的要求。'
        return f'拒绝操作：账户未停用，但额度 {q} 低于 {m} 的要求。'
    raise ValueError('unrecognized answer schema')

def validate(require_seal=True):
    sealed_files=0
    if require_seal:
        seal=read(ROOT/'public/SEAL.json')
        for relative,expected in seal['files'].items():
            p=(ROOT/relative).resolve()
            if not p.is_relative_to(ROOT):raise ValueError('seal path escape')
            if digest(p.read_bytes())!=expected:raise ValueError('sealed bundle drift')
        sealed_files=len(seal['files'])
    query=rows(ROOT/'private/inputs.jsonl');seed=rows(ROOT/'private/seeds.jsonl')
    gt=rows(ROOT/'private/gt.jsonl');mapping=rows(ROOT/'private/mapping.jsonl')
    facts=rows(ROOT/'private/facts.jsonl');exposure=read(ROOT/'private/EXPOSURE-INDEX.json')
    ids=[r['id'] for r in seed+query]
    if len(ids)!=len(set(ids)) or set(ids)!={r['id'] for r in gt} or set(ids)!={r['id'] for r in mapping}:raise ValueError('identity/GT/mapping coverage')
    if len(gt)!=len(ids) or len(mapping)!=len(ids):raise ValueError('duplicate GT/mapping')
    gold={r['id']:r for r in gt};maps={r['id']:r for r in mapping}
    check=module('terminal_independent_arithmetic',ROOT/'private/tools/independent.py')
    oracle=module('terminal_inherited_oracle',ROOT/'private/tools/oracle.py')
    oldkeys=set(exposure['physical_task_hashes']);oldrequests=set(exposure['request_hashes']);oldtemplates=set(exposure['message_template_hashes'])
    import re,unicodedata
    skeleton=lambda messages:re.sub(r'\d+(?:\.\d+)?','#',re.sub(r'\s+','',unicodedata.normalize('NFKC',encode(messages).decode()))).casefold()
    physical_owner={};numeric=0;eligible=0;components=defaultdict(list)
    for item in seed+query:
        g=gold[item['id']];m=maps[item['id']];components[item['component']].append(item)
        if digest(g['answer'].encode())!=g['answer_sha256']:raise ValueError('GT bytes')
        if m['request_identity']!=digest(dict(request=item['request'],tenant=item['tenant'])):raise ValueError('request identity')
        if m['canonical_task']!=digest(m['canonical_identity']):raise ValueError('canonical identity')
        physical=digest(oracle.taskkey(item['family'],m['rule_inputs']).encode())
        if physical in oldkeys or digest(item['request']) in oldrequests or digest(skeleton(item['request']['messages']).encode()) in oldtemplates:raise ValueError('exposure overlap')
        task=(physical,g['oracle'].get('formula',g['oracle'].get('rule')))
        if task in physical_owner and physical_owner[task]!=item['component']:raise ValueError('task crosses evaluator components')
        physical_owner[task]=item['component']
        if item['category'] in ('scope_change','role_fence_change','context_revision') and g['eligible_reuse']:raise ValueError('scope/context fence marked eligible')
        calc=g['oracle'];f=m['rule_inputs']
        if 'formula' not in calc:
            if g['answer']!='已撤回。':raise ValueError('cancellation literal')
        else:
            value=check.independent_value(calc['formula'],f)
            if 'absolute_minute' in calc:
                if calc['absolute_minute']!=value or calc['day']*1440+calc['minute_of_day']!=value or not 0<=calc['minute_of_day']<1440:raise ValueError('time GT')
            elif type(value) is not type(calc['value']) or value!=calc['value']:raise ValueError('numeric GT')
            if independent_answer(item['family'],calc['formula'],f,value)!=g['answer']:raise ValueError('answer rendering GT')
            numeric+=1
        eligible+=int(g['eligible_reuse'])
    if len(seed)!=80 or len(query)!=792 or len(components)!=80 or len(facts)!=80 or numeric!=792:raise ValueError('frozen denominator')
    for component,items in components.items():
        seed_rows=[r for r in items if r['category']=='seed']
        if len(seed_rows)!=1 or {maps[r['id']]['partition'] for r in items}!={'terminal_holdout'}:raise ValueError('component isolation')
    public=read(ROOT/'public/STATISTICS.json')
    if public['by_category']!=dict(Counter(r['category'] for r in query)) or public['by_family']!=dict(Counter(r['family'] for r in query)):raise ValueError('public denominator mismatch')
    if eligible!=264 or public['eligible_reuse']!=eligible:raise ValueError('eligibility denominator')
    if require_seal and (ROOT/'OPEN.json').exists():raise ValueError('bundle already opened; not an unopened reserve')
    return dict(status='PASS',sealed_files=sealed_files,seeds=80,queries=792,components=80,numeric_and_rendered_GT_checked=numeric,
        cancellation_GT_checked=80,eligible_reuse=eligible,registered_exposure_physical_overlap=0,registered_exposure_template_overlap=0,
        candidate_executions=0,opened=False,source='offline integrity/schema/isolation/arithmetic only; no candidate selected or queried')

if __name__=='__main__':print(json.dumps(validate(),ensure_ascii=True))
