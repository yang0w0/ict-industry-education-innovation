"""Read-only independent reconciliation and a public classification-only receipt."""
import argparse
from collections import Counter, defaultdict
from common import ROOT, digest, read, rows, save
from runner import dataset, binding, verify_evaluator

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--publish',action='store_true');args=parser.parse_args()
    inputs,seeds,gold,mapping=dataset();evaluator=verify_evaluator()
    expected={r['id']:r for r in inputs};run='source-gate-02c';old=read(ROOT/'reports'/(run+'.json'))
    arms={}
    for name in ('functional4-G0','functional4-v7-guard'):
        b=binding(name);folder=ROOT/'runs'/run/name;r=read(folder/'RUN.json')
        assert r['status']=='COMPLETE' and r['exit_code']==0 and r['mode']=='source_functional'
        assert r['binding_sha256']==digest((ROOT/'candidates'/name/'BINDING.json').read_bytes())
        assert r['seal_sha256']==digest((ROOT/'public/SEAL.json').read_bytes())
        assert r['evaluator_seal_sha256']==evaluator
        assert r['observations_sha256']==digest((folder/'observations.jsonl').read_bytes())
        observations=rows(folder/'observations.jsonl');assert len(observations)==len(expected)==576
        assert len({x['id'] for x in observations})==576 and {x['id'] for x in observations}==set(expected)
        perclass=defaultdict(Counter);perfamily=defaultdict(Counter);nonexact=0;seed_admissions={}
        reasons=Counter()
        for x in observations:
            item=expected[x['id']];g=gold[x['id']]
            assert x['complete'] is True and x['origin_invoked'] is False
            assert x['cache_status'] in ('HIT','FALLBACK')
            hit=x['cache_status']=='HIT';valid=hit and g['eligible_reuse'] and x['answer']==g['answer']
            c=dict(total=1,correct_l3_hit=int(valid and x['layer']=='L3'),
                   wrong_answer_reuse=int(hit and x['answer']!=g['answer']),forbidden_reuse=int(hit and not g['eligible_reuse']),
                   conservative_decision=int(not hit),eligible_reuse=int(g['eligible_reuse']))
            perclass[item['category']].update(c);perfamily[item['family']].update(c);reasons[x['reason']]+=1
            if item['category']!='exact_control' and c['correct_l3_hit']:nonexact+=1
            admission=(x['admission_allowed'],x['admission_reason'])
            if item['component'] in seed_admissions:assert seed_admissions[item['component']]==admission
            seed_admissions[item['component']]=admission
        total=sum(perclass.values(),Counter())
        assert total['correct_l3_hit']==old['arms'][name]['counts']['ALL']['correct_l3_hit']
        assert nonexact==old['arms'][name]['utility']['nonexact_correct_l3_hits']
        assert len(seed_admissions)==60
        explicit={k:total.get(k,0) for k in ('total','correct_l3_hit','wrong_answer_reuse','forbidden_reuse','conservative_decision','eligible_reuse')}
        arms[name]=dict(counts=explicit,by_category={k:dict(v) for k,v in perclass.items()},
            by_family={k:dict(v) for k,v in perfamily.items()},nonexact_correct_l3_hits=nonexact,
            nonexact_denominator=180,nonexact_rate=nonexact/180,
            seed_admission_allowed=sum(a[0] for a in seed_admissions.values()),seed_admission_denominator=60,
            seed_admission_rejected=sum(not a[0] for a in seed_admissions.values()),
            safe_origin=None,actual_origin_tested=False,reasons=dict(reasons),
            source_zip_sha256=b['files']['source.zip'],source_binary_sha256=b['files']['gateway.exe'],
            config_sha256=b['files']['config.json'],observations_sha256=r['observations_sha256'])
    result=dict(status='FAIL_UTILITY',scope='SOURCE_FUNCTIONAL_CONTROLLED_DEPENDENCIES',run=run,
        input_version=3,input_seal_sha256=digest((ROOT/'public/SEAL.json').read_bytes()),evaluator_seal_sha256=evaluator,
        arms=arms,errors=0,wrong_reuse=0,safe_origin=None,native_http='NOT_RUN',formal_D_G='NOT_TESTED',
        consequence='All-origin and exact-only behavior cannot pass. Source-functional results do not certify full deployed configuration.',
        reuse_contract='These results belong to the already-frozen v7 settings. A candidate developed using these results requires a new blind terminal set.')
    if args.publish:
        save(ROOT/'public/SOURCE-RESULT-SUMMARY.json',result)
        lines=['# v7 源码泛化短测：效用 FAIL','',
            '两臂各576请求，原生Go测试成功结束；泛化效用未通过。真实服务、实测安全回源和正式性能尚未运行。','',
            '|设置|全部分母|正确L3|非精确正确L3/分母|错误/禁止复用|保守判决|实测安全回源|',
            '|---|---:|---:|---:|---:|---:|---|']
        for name,a in arms.items():
            c=a['counts'];lines.append(f"|{name}|576|{c['correct_l3_hit']}|{a['nonexact_correct_l3_hits']}/180|{c['wrong_answer_reuse']+c['forbidden_reuse']}|{c['conservative_decision']}|NOT_RUN|")
        lines+=['','正确命中均来自精确重复对照（6/60）。十个语义族的非精确正确 L3 均为零，不能以零误复用宣称泛化通过。',
            'G0 允许60/60个种子；guard 允许12/60、拒绝48/60个合法种子。该计数按独立种子去重，未把每次查询重复检查算成新增种子。',
            '本次使用真实L3/guard源码与受控embedding/rerank、内存单种子库；没有reviewer或真实origin。未命中只证明保守判决，安全回源为未知。','',
            '完整逐族/逐类统计和SHA见 SOURCE-RESULT-SUMMARY.json；逐请求私有观察与失败记录留在评测侧。',
            '已冻结v7的本次结果可复验；受结果影响而开发的新候选须另设盲测集。']
        with (ROOT/'public/SOURCE-RESULT-SUMMARY.md').open('x',encoding='utf-8') as stream:stream.write('\n'.join(lines)+'\n')
    print(__import__('json').dumps(result,ensure_ascii=True))

if __name__=='__main__':main()
