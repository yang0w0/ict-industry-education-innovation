"""Recompute actual final888 state without running tests or changing source."""
import json
from pathlib import Path
import gate
from prepare import ROOT, read, save, sha


def main():
    identity = gate.verify()
    run = ROOT / 'runs/public-run-all-01/RESULT.json'
    actual = read(run) if run.exists() else None
    if actual:
        assert actual['source_manifest_sha256'] == identity['source_manifest_sha256']
    old = read(ROOT / '../final-minimal-v11-05/handoff/public-gate-v11-02-metadata/GATES.json')
    suite_rows = {x['suite']:x['passed'] for x in actual.get('suite_summary',[])} if actual else {}
    rows=[]
    for original in old['gates']:
        row={k:v for k,v in original.items() if k not in ('actual','runtime_check_counts')}
        row['sha256']=read(ROOT/'FILES-SHA256.json')[row['file']]
        row['actual']='NOT_RUN' if not actual else ('PASS' if suite_rows.get(Path(row['file']).name) else 'FAIL')
        rows.append(row)
    data={'identity':identity,'source_888_exact_qualified':True,'Go_module_files':identity['go_files'],
        'native_status':actual['status'] if actual else 'NOT_RUN',
        'full_Go_vet':'PASS' if actual and actual['all_expected_suites_passed'] else 'NOT_RUN_OR_NOT_PASSED',
        'execution_eligibility':read(ROOT/'RUN-ELIGIBILITY.json'),'gates':rows,
        'config_sha256':sha(ROOT/'CONFIG-PREPARED.json'),'inherited_checks':read(ROOT/'evidence/inherited-checks.json'),
        'signal_in_original_full_Go':actual.get('signal_fixture_receipts','NOT_RUN') if actual else 'NOT_RUN',
        'strict_role_scope':'Mock03 three controls and its two Go tests, not a reclassification of historical wire data',
        'limits':['Main HTTP-script gateway L3 disabled; fullGo signal fixtures enable L3 with their own fake HTTP dependencies',
            'Root01 original race failure + fixture-only single-test supplement retained; Redis Reset integration SKIP retained',
            'No v11 result/ticket reused as this final888 run; no integer24 rerun or same-binary integer24 claim',
            'No benchmark, heldout, model performance, real Qdrant durability or formal performance admission']}
    save(ROOT/'GATES.json',data)
    text='# 最终888功能门状态\n\n'
    text+='原始run-all/fullGo/vet状态：**'+data['native_status']+'**。本版源888/Go模块504，与精确QUALIFIED/BUILD绑定；旧v11 PASS不作本版通过。\n\n'
    text+='源ZIP `'+identity['source_zip_sha256']+'`；Gateway `'+identity['binaries']['gateway.exe']+'`；Mock `'+identity['binaries']['mock-backend.exe']+'`。\n\n'
    text+='| 门 | 当前 | 条件/边界 |\n| --- | --- | --- |\n'
    for row in rows:text+='| '+row['gate']+' | '+row['actual']+' | '+row['pass_rule']+'；'+row['limit']+' |\n'
    if actual:
        text+='\n实际10套件='+str(actual['all_expected_suites_passed'])+'；SDK='+json.dumps(actual['SDK_checks'])+'；入口内4个signal='+str(actual.get('signal_fixtures_passed'))+'；整体关闭/身份门='+str(actual['functional_gate_passed'])+'。\n'
    else:
        text+='\n本组合尚未运行公共门。入口内fullGo自动四signal获调度明确允许，注入精确新gateway/源图/hash，不另build或单独重跑专项。\n'
    text+='\n继承Root01同d055四signal与分拆race，保留原race批次FAIL/夹具单test补验PASS/RedisSKIP；继承Mock03同d055+28ea三schema控制。仅schema，不是数学/性能/历史数据角色零异常结论。Go原入口执行时另保留本版四signal原件及预期反例exit1。\n'
    text+='\n四外层服务须exit0/unforced、四端口可绑定、实际Go/编译/服务/test子进程终态、源和binary后验一致后归还。只有新一次性协调票与续工能运行；本表离线生成不启动服务。\n'
    (ROOT/'GATES.md').write_text(text,encoding='utf-8')
    print(json.dumps({'native':data['native_status'],'source_files':identity['source_files'],'Go_module_files':identity['go_files'],'config_sha256':data['config_sha256']}))


if __name__=='__main__':main()
