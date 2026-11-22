"""Publish the reviewable final888 request; template is never execution authority."""
import json
import shutil
import time
from prepare import ROOT, read, save, sha


def main():
    v=ROOT/'versions/final-drain-mock-v12-06'
    f=read(v/'SOURCE-FROZEN.json')
    assert f['source_files']==888 and f['go_files']==504
    assert len(read(v/'SDK-VERIFIED.json')['packages'])==17
    old=v/'evidence/previous-current'
    assert not old.exists();old.mkdir()
    for n in ('TASK-STATE.json','CANDIDATE-SELECTION.json','HANDOFF.md','WINDOW-READY-01.md','WINDOW-REQUEST.md','WINDOW-GRANT-TEMPLATE.json','performance-window.json'):
        if (ROOT/n).exists():shutil.copyfile(ROOT/n,old/n)
    support={p.name:sha(p) for p in v.iterdir() if p.is_file() and p.suffix in ('.py','.ps1')}
    save(v/'SUPPORT-PREPARED-SHA256.json',support)
    owner='01a1d356-9a61-7e83-856d-6fbbf3f7fe90';issuer='01a1d26f-bfb4-7330-a17d-5cbcddcda329'
    request=('# 最终888原始公共E2E一次性窗口请求\n\n'
        'owner_thread: '+owner+'\nissuer_thread: '+issuer+'\nversion: '+str(v)+'\n'
        'source_zip_sha256: '+f['source_zip_sha256']+'\nsource_manifest_sha256: '+f['source_manifest_sha256']+'\n'
        'routing_map_sha256: bcaf7aff22a8e5ab68ec4d2b60b6da8f6980afdc8c09bc2e8127164e5a272f55\n'
        'gateway_sha256: '+f['binaries']['gateway.exe']+'\nmock_sha256: '+f['binaries']['mock-backend.exe']+'\n'
        'controller_sha256: '+support['gate.py']+'\nconfig_sha256: '+sha(v/'CONFIG-PREPARED.json')+'\n\n'
        '唯一入口为私有原始tests/run-all.ps1，包含原结构/fullGo/vet/smoke/P1/P2/P3/singleflight/P4/SDK。协调方已明确允许其中自动四signal子例；注入本版真实gateway/预期SHA/源图，保留逐case config/log/reap/receipt，不另build或单独重跑专项。反例子gateway的exit1是预期，Go测试/原始入口仍须exit0。SDK13与10套件完整检查。\n\n'
        '外层Gateway48090，三Mock9001/9002/9003。Gateway flags：-config <本版out/config.json> -semantic-shutdown-drain 8s。各Mock：-addr127.0.0.1:<port> -node-id mock-a/b/c -model-name mock -base-latency-ms120 -tpot-ms8 -tokens-min16 -tokens-max40 -max-inflight200 -prefix-cache-capacity0。完整CONFIG-PREPARED原字节（仅listen28099→48090），外层L3关闭；Go信号夹具自有随机loopback与L3受控HTTP依赖，不启动共享Qdrant/模型。\n\n'
        '需求：单次票GRANTED，not_before为实际清场后；有效期建议1800秒，期望600秒，原入口硬上限1200秒，额外退场与后验总预留不超过1500秒。不混旧v11票/结果，不跑整数24/benchmark/性能。四外层服务须exit0/unforced，内层signal须实际helper/reap、预期状态，源/bin一致、四端口空闲、实际Go/编译/服务/test子进程终态后归还。Redis集成既有SKIP与Root01旧race失败/单项夹具补验分别保留。\n')
    (v/'WINDOW-REQUEST.md').write_text(request,encoding='utf-8')
    template={'state':'TEMPLATE_ONLY','owner_thread':owner,'granted_by_thread':issuer,'single_use':True,
        'scope':'e2e one original tests/run-all.ps1 including fullGo/vet/SDK/all suites and its automatic four signal cases with injected qualified gateway; no standalone native repeat/build/24/benchmark',
        'source_zip_sha256':f['source_zip_sha256'],'source_manifest_sha256':f['source_manifest_sha256'],
        'binaries':f['binaries'],'request_path':str(v/'WINDOW-REQUEST.md'),'request_sha256':sha(v/'WINDOW-REQUEST.md'),
        'config_sha256':sha(v/'CONFIG-PREPARED.json'),'controller_sha256':support['gate.py'],
        'not_before_unix':0,'expires_unix':0,'requested_valid_seconds':1800,'expected_seconds':600,'max_seconds':1500,
        'ports':[48090,9001,9002,9003],
        'issue_rule':'Coordinator sets GRANTED and actual valid times, then sends explicit continuation with ticket path and SHA; never reuse old ticket'}
    save(v/'MACHINE-TICKET-TEMPLATE.json',template)
    shutil.copyfile(v/'WINDOW-REQUEST.md',ROOT/'WINDOW-REQUEST.md')
    save(ROOT/'WINDOW-GRANT-TEMPLATE.json',template)
    state={'stage':'QUALIFIED_FINAL888_WAIT_COORDINATOR_TICKET','current_version':'versions/final-drain-mock-v12-06',**f,
        'public_original_run_all':'NOT_RUN','full_Go_vet':'NOT_RUN','SDK_imports_verified':17,'config_sha256':sha(v/'CONFIG-PREPARED.json'),
        'issuer_thread':issuer,'run_eligibility':'BOUND_WAIT_COORDINATOR_TICKET','request_sha256':template['request_sha256'],
        'old_v11_receipt_preserved':True,'performance':'NOT_PROVEN','updated_unix':time.time()}
    save(ROOT/'TASK-STATE.json',state);save(ROOT/'CANDIDATE-SELECTION.json',state)
    save(ROOT/'performance-window.json',{'state':'RELEASED','thread_id':owner,'current_version':state['current_version'],
        'phase':'Offline qualified888 intake complete; no Go/native started; waiting coordinator ticket','updated_unix':time.time()})
    handoff=('# 最终888公共门待运行\n\n'
        '唯一当前提名：versions/final-drain-mock-v12-06；888源ZIP `'+f['source_zip_sha256']+'`；私有manifest `'+f['source_manifest_sha256']+'`（内容等于路由bcaf映射，JSON序列化SHA不同）。504 Go/模块与精确BUILD一致，真实Gateway `'+f['binaries']['gateway.exe']+'`、Mock `'+f['binaries']['mock-backend.exe']+'`均已核验。SDK17/1357与原配置5b0e…准备通过。\n\n'
        '**本版原始run-all/fullGo/vet/SDK公共门尚NOT_RUN。** 等协调者01a1d26f签一次票+明确续工、实际清场后执行唯一原入口。原入口自动四signal获明确允许，注入已合格gateway避免重建，独立保留四case原件；不单独重跑已测专项或整数24，不混旧v11结果/票。\n\n'
        '继承范围：Root01同d055四signal/分拆真实parent-race；保留原race exit1、单fixture补验exit0、RedisSKIP；Mock03同d055+28ea三schema控制，原件HIT断言通过但重复响应raw未单独存档，不外推数学/性能。公共脚本L3关闭，Go信号夹具L3启用且自有假HTTP依赖。当前GATES.md为NOT_RUN，后续仅据本次实际RESULT更新。旧v11原包、元数据修订02及角色覆盖补遗均保留，不能外推本新组合通过。\n')
    for p in (v/'HANDOFF.md',ROOT/'HANDOFF.md',ROOT/'WINDOW-READY-01.md'):p.write_text(handoff,encoding='utf-8')
    print(json.dumps({'version':str(v),'source_manifest_sha256':f['source_manifest_sha256'],
        'request_sha256':sha(v/'WINDOW-REQUEST.md'),'ticket_template_sha256':sha(v/'MACHINE-TICKET-TEMPLATE.json'),
        'controller_sha256':support['gate.py'],'issuer':issuer,'state':'READY_TO_SIGN_NOT_RUN'}))


if __name__=='__main__':main()
