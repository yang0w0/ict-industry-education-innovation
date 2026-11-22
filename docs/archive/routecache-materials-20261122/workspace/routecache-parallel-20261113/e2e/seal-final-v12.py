"""Seal the completed final888 gate; no test/service execution."""
import json
import re
from pathlib import Path
import shutil
import zipfile
import hashlib
from prepare import ROOT, read, save, sha, copy_verified


def main():
    v=ROOT/'versions/final-drain-mock-v12-06';out=v/'runs/public-run-all-01'
    result=read(out/'RESULT.json');frozen=read(v/'SOURCE-FROZEN.json');monitor=read(out/'resource-overlap-observations.json')
    assert result['functional_gate_passed'] and result['exit_code']==0 and result['all_expected_suites_passed']
    assert result['SDK_checks']=={'passed':13,'failed':0} and result['signal_fixtures_passed']
    counts={k:sum(row[k] for row in result['section_check_counts'].values()) for k in ('PASS','FAIL','WARN')}
    assert counts=={'PASS':79,'FAIL':0,'WARN':0}
    assert monitor['complete'] and not monitor['foreign_native_observed'] and not monitor['errors']
    assert not monitor['samples'][-1]['resources']
    returned=read(v/'WINDOW-RETURN.json')
    assert returned['RESULT_sha256']==sha(out/'RESULT.json')
    assert returned['source_all888_exact_after_run'] and returned['SDK_all1357_exact_after_run']
    assert all(sha(v/'bin'/n)==h for n,h in frozen['binaries'].items())
    assert len(result['signal_fixture_receipts'])==4 and all(x['helper_reaped'] and not x['forced_cleanup'] for x in result['signal_fixture_receipts'])
    save(v/'RUN-ELIGIBILITY.json',{'state':'COMPLETE_DO_NOT_RERUN','original_run_all_invocations':1,
        'ticket_sha256':'b45a6abbd680610a08cc558e8404f31d5b2daa615dc9646ae25df020782d017d','RESULT_sha256':sha(out/'RESULT.json')})
    raw={p.relative_to(out).as_posix():sha(p) for p in out.rglob('*') if p.is_file()}
    assert 'RAW-SHA256.json' not in raw
    save(out/'RAW-SHA256.json',raw)
    delivery=v/'handoff/public-gate-v12-01';assert not delivery.exists();delivery.mkdir(parents=True)
    archive=delivery/'raw-evidence.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for n,h in sorted(raw.items()):
            assert sha(out/n)==h;z.write(out/n,n)
        z.write(out/'RAW-SHA256.json','RAW-SHA256.json')
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert all(hashlib.sha256(z.read(n)).hexdigest()==h for n,h in raw.items())
    events=[]
    for line in (out/'gateway.log').read_text('utf-8').splitlines():
        if line.startswith('{'):
            row=json.loads(line)
            if row.get('msg','').startswith('semantic_shutdown_'):events.append(row)
    good=[e for e in events if e['msg']=='semantic_shutdown_drained'];bad=[e for e in events if e['msg']=='semantic_shutdown_failed']
    assert len(good)==1 and not bad
    ack=good[0]
    assert all(ack[k] is True for k in ('http_drained','fanout_cleanup_after_http','worker_joined'))
    assert ack['forced_cancel'] is False and ack['drain_budget_ms']==8000 and 0<=ack['elapsed_ms']<=8000
    assert ack['pending_semantic_tasks']==ack['active_work_after_join']==ack['profile_failures_during_drain']==0
    go_packages=re.findall(r'^ok\s+(\S+)\s+(\d+(?:\.\d+)?s)',(out/'run-all.log').read_text('utf-8',errors='replace'),re.MULTILINE)
    assert len(go_packages)==17
    receipt={'status':'FINAL888_PUBLIC_FUNCTIONAL_PASS','version':v.name,**frozen,
        'original_run_all_invocations':1,'exit_code':0,'seconds':result['seconds'],'all_10_suites_passed':True,
        'suite_summary':result['suite_summary'],'runtime_checks':counts,'SDK_checks':result['SDK_checks'],
        'full_Go_vet':'PASS from this original run-all; CGO0, not whole-program race',
        'Go_package_results':[{'package':n,'elapsed':elapsed} for n,elapsed in go_packages],
        'signal_original_entry_cases':result['signal_fixture_receipts'],'signal_gateway_injected':True,
        'outer_closures':result['closures'],'outer_strict_shutdown_ack':ack,
        'ports_free':result['ports_verified_free'],'all_resource_handles_terminal':result['all_resource_handles_terminal'],
        'source_all888_post_exact':True,'SDK_all1357_post_exact':True,'two_binaries_post_exact':True,
        'config_sha256':result['config_sha256'],'RESULT_sha256':sha(out/'RESULT.json'),
        'run_all_log_sha256':sha(out/'run-all.log'),'raw_manifest_sha256':sha(out/'RAW-SHA256.json'),
        'raw_archive_sha256':sha(archive),'raw_files':len(raw),'window_return_sha256':sha(v/'WINDOW-RETURN.json'),
        'lease_attachment_sha256':sha(v/'WINDOW-RETURN-LEASE.json'),
        'monitor':{'samples':len(monitor['samples']),'started_unix':monitor['started_unix'],'foreign_native_observed':False,
            'errors':0,'scope':'Periodic CIM plus actual pre/post checks, not continuous telemetry'},
        'intake_component_snapshots':'Immutable QUALIFIED/ROOT01/inherited NOT_RUN fields describe intake time; current final RESULT is the completed gate authority',
        'history_preserved':['Old v11 packet and metadata revision02','Root01 original race exit1 plus fixture-only single-test race pass',
            'Root01 legacy0f pending9 false success reproducer','Redis Reset integration previously SKIP; current default nonverbose fullGo output does not establish a distinct Redis integration outcome'],
        'limits':['Main public script gateway uses L3disabled; original Go signal cases enable L3 with controlled fake HTTP dependencies',
            'Root01/Mock03 native component evidence only at exact d055/28ea and stated scopes; positive repeated HIT raw not separately saved in upstream03',
            'New Mock03 unit/schema controls do not reclassify historical role audit or claim a complete per-packet role audit of all public requests',
            'No integer24 replay; old integer24 belongs to oldv11 binary, not a new same-binary claim',
            'No benchmark/real-model performance, broad heldout/generalization, real-store durability or formal performance admission'],
        'recipient_group_leader':'01a1d4a5-a285-7a91-ba62-c3b0d6c07853'}
    save(v/'FINAL-RECEIPT.json',receipt)
    text=('# 最终888端到端功能门完成\n\n'
        '版本`final-drain-mock-v12-06`；源888/Go与模块504；ZIP `'+frozen['source_zip_sha256']+'`；私有manifest `'+frozen['source_manifest_sha256']+'`（映射内容等于路由bcaf，JSON字节SHA不同）。Gateway `'+frozen['binaries']['gateway.exe']+'`，Mock `'+frozen['binaries']['mock-backend.exe']+'`。全部绑定精确QUALIFIED/BUILD，未改变源或重编binary。\n\n'
        '**唯一原始run-all实际PASS：exit0，251.89秒，10套件全通过，完整Go/vet、17有测试Go包通过；79运行检查PASS、0FAIL/0WARN，SDK13/13。** 原入口自动四signal获签票明确允许，均注入精确d055/预期SHA/504源图：success12unique/12points exit0；embedding503、Put503与8秒耗尽子exit1为预期，helper实际reap、无强杀、依赖active0。未在入口外单独重放专项或整数24。\n\n'
        '四外层gateway67428/mock-c34752/mock-b63100/mock-a71320均exit0/unforced；run-all父34036真实exit0，四signal子PID65680/52952/68412/5208分别按预期exit1/1/1/0且退场。外层严格ack恰1、失败0、8秒总预算、pending/active/profile失败0。四端口48090/9001/9002/9003可绑定，实际Go/编译/服务/test进程终态；源888、SDK1357及两binary后验原字节一致。41次周期CIM无外部native观察，不冒称连续遥测。\n\n'
        'RESULT SHA `'+receipt['RESULT_sha256']+'`；原始run-all log SHA `'+receipt['run_all_log_sha256']+'`。不可变归还`WINDOW-RETURN.json` SHA `'+receipt['window_return_sha256']+'`，租约绑定附件SHA `'+receipt['lease_attachment_sha256']+'`；public/version实际RELEASED租约均SHA8a8c150c34952af06d26c0143793175674dcd00e2f0148fd1d9c5cd513db6b5d。\n\n'
        '所有原始输出/逐case config/log/receipt/前后源图与租约快照已入`handoff/public-gate-v12-01/raw-evidence.zip`，RAW-SHA256逐项核验。入口内负例子进程exit1不作外层服务非正常关闭；不把父-race组件证据说成子gateway或本全包带race。Root01原race失败/单夹具补验、Redis原SKIP、旧v11与角色审计均独立保留；旧角色计数不移作本门分母。生产QUALIFIED及继承快照中的pending字段是摄入阶段原件，当前状态以本实际RESULT/FINAL为准。\n\n'
        '本次通过只界定工程功能：外层脚本L3关闭；内部signal为可控HTTP依赖；Mock03原生三控为schema/写回证据，重复HIT原始响应未另存。未证明性能、真实模型、广泛盲测泛化、存储持久性或正式性能准入；不声称历史role零异常或已独立核验真实Redis集成。\n\n'
        '窗口已真实归还、票已消费，`COMPLETE_DO_NOT_RERUN`。日常只向验证与验收组长01a1d4a5-a285-7a91-ba62-c3b0d6c07853交付，由组长转报总协调；后续新原生授权仍只来自总协调具体有效票。复制接收步骤见NEXT-STEP-PROMPT.txt。\n')
    for p in (v/'HANDOFF.md',ROOT/'HANDOFF.md',ROOT/'WINDOW-READY-01.md'):p.write_text(text,encoding='utf-8')
    prompt=('请验证与验收组长只读接收 '+str(delivery)+'：校验BUNDLE-SHA256、EXPORT/FINAL/WINDOW-RETURN与lease附件、原RESULT/log/rawzip SHA，逐项解包对照RAW-SHA256。核888/504源图与QUALIFIED/BUILD/真实d055+28ea，原入口仅1次、exit0/251.89s、10套件/Go17包/vet/SDK13/79checks无失败警告。\n'
        '复核原入口4个signal注入同d055与504源图，success12unique、两503与8秒总耗尽预期exit1；全部helper/reap/依赖active0、四外层exit0/unforced、父34036终态、四端口空闲、源888/SDK1357/两binary前后验与实际RELEASED租约SHA。组件原race失败/单test补验与RedisSKIP仍单独保留，非verbose新fullGo不构成独立Redis集成证明；父race不外推子race。\n'
        '把本精确888/d055/28ea的公共工程功能状态收口为PASS，保留Mock03schema、L3关闭外层/内部假依赖、角色及真实模型/泛化/性能/正式准入边界。旧v11和所有失败不覆盖。将本阶段门和真实归还转报总协调，后续泛化/性能等待独立协议和总协调已签具体票，不重开E2E或整数24。此提示词不新增原生/发布授权。\n')
    (v/'NEXT-STEP-PROMPT.txt').write_text(prompt,encoding='utf-8');shutil.copyfile(v/'NEXT-STEP-PROMPT.txt',ROOT/'NEXT-STEP-PROMPT.txt')
    state={'stage':'FINAL888_PUBLIC_FUNCTIONAL_PASS','current_version':'versions/final-drain-mock-v12-06',**frozen,
        'public_original_run_all':'PASS_ONCE','full_Go_vet':'PASS','SDK_checks':result['SDK_checks'],'runtime_checks':counts,
        'entry_signal_cases':'4PASS injected exact gateway','RESULT_sha256':receipt['RESULT_sha256'],'window':'RELEASED',
        'run_eligibility':'COMPLETE_DO_NOT_RERUN','direct_group_leader':receipt['recipient_group_leader'],
        'performance_formal_admission':'NOT_PROVEN','next_step_prompt':'NEXT-STEP-PROMPT.txt'}
    for p in (ROOT/'TASK-STATE.json',ROOT/'CANDIDATE-SELECTION.json'):save(p,state)
    current=read(v/'CURRENT-EXECUTION.json');current['status']='COMPLETE';current['RESULT_sha256']=receipt['RESULT_sha256'];save(v/'CURRENT-EXECUTION.json',current)
    for name in ('FINAL-RECEIPT.json','WINDOW-RETURN.json','WINDOW-RETURN-LEASE.json','HANDOFF.md','NEXT-STEP-PROMPT.txt','SOURCE-FROZEN.json','BINDING.json','FUNCTIONAL-COMPATIBILITY.json','SDK-VERIFIED.json'):
        copy_verified(v/name,delivery/name,sha(v/name))
    save(delivery/'EXPORT.json',{'status':'FINAL888_PUBLIC_FUNCTIONAL_PASS','version_root':str(v),
        'source':{'path':str(v/'inputs/tested-source.zip'),'sha256':frozen['source_zip_sha256']},
        'source_manifest':{'path':str(v/'FILES-SHA256.json'),'sha256':frozen['source_manifest_sha256']},
        'binaries':{n:{'path':str(v/'bin'/n),'sha256':h} for n,h in frozen['binaries'].items()},
        'RESULT_sha256':receipt['RESULT_sha256'],'FINAL_sha256':sha(v/'FINAL-RECEIPT.json'),
        'window_return_sha256':receipt['window_return_sha256'],'lease_attachment_sha256':receipt['lease_attachment_sha256'],
        'raw_archive_sha256':sha(archive),'public_original_run_all_invocations':1,'scope':receipt['limits'],
        'captured_pre_gate_qualification':'Original producer QUALIFIED pending status is immutable intake history; this FINAL/RESULT records completion'})
    print(json.dumps({'raw_files':len(raw),'raw_archive_sha256':sha(archive),'FINAL_sha256':sha(v/'FINAL-RECEIPT.json'),'EXPORT_sha256':sha(delivery/'EXPORT.json')}))


if __name__=='__main__':main()
