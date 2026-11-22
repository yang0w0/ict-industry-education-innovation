"""Version a display correction; never overwrite the sealed runtime evidence."""
import json
from pathlib import Path
import shutil
from prepare import ROOT, read, save, sha, copy_verified


def main():
    version = ROOT / 'versions/final-minimal-v11-05'
    old = version / 'handoff/public-gate-v11-01'
    new = version / 'handoff/public-gate-v11-02-metadata'
    assert not new.exists()
    old_manifest = read(old / 'BUNDLE-SHA256.json')
    assert sha(old / 'BUNDLE-SHA256.json') == '24e66d753d8cbb7500d269d58069a197e67236f177df79d2997799291e754028'
    assert sha(old / 'EXPORT.json') == 'bece1d4d28d1e3318bef324bd61def973cdcc829677ad441382ed18eeb47fa6c'
    for name, expected in old_manifest.items():
        assert sha(old / name) == expected
    result_path = version / 'runs/public-run-all-01/RESULT.json'
    result = read(result_path)
    final = read(old / 'FINAL-RECEIPT.json')
    assert sha(result_path) == final['RESULT_sha256'] == 'aed9779390ca42e3d01877be6c93c8a4dfe1f7d85b90a355b743ff09376a8aff'
    assert result['functional_gate_passed'] and result['exit_code'] == 0 and result['all_expected_suites_passed']
    assert len(result['suite_summary']) == 10 and all(x['passed'] for x in result['suite_summary'])
    assert any(x['suite']=='go vet' for x in result['suite_summary'])
    assert any(x['suite'].startswith('go test') for x in result['suite_summary'])
    assert result['SDK_checks'] == {'passed':13,'failed':0}
    assert read(old / 'GATES.json')['full_Go_vet'] == 'PASS'
    assert final['original_run_all_invocations'] == 1
    new.mkdir(parents=True)
    for name, expected in old_manifest.items():
        copy_verified(old / name, new / name, expected)
    role_root = ROOT / 'coverage/wire-role-scope-20261113-01'
    assert sha(role_root / 'SCOPE.json') == '44617ad869e3e55286ccdf7cf5ca562ef5f32abcef563153dfad90505fce17eb'
    copy_verified(role_root / 'SCOPE.json', new / 'ROLE-SCOPE.json', sha(role_root / 'SCOPE.json'))
    copy_verified(role_root / 'SCOPE.txt', new / 'ROLE-SCOPE.txt', sha(role_root / 'SCOPE.txt'))
    text = (old / 'GATES.md').read_text('utf-8-sig')
    replacements = {
        '# 合并版功能门与关闭判定表': '# v11公共功能门与关闭判定表（元数据修订02）',
        '复算：`python -B gate_table.py`。': '本文件依据原实际RESULT/FINAL离线更正展示文字，复核见`CORRECTION.json`；原v01与当时执行脚本保留原字节。',
        '最终组合完整Go/vet与公共E2E待执行。': '本v11最终组合的唯一原始run-all已完成：完整Go/vet与公共E2E均PASS（exit0、10套件、SDK13/13、79项运行检查0失败0警告）。',
        '历史P2/P4/SDK通过仅属于原v7收据，不冒称新组合通过。': '历史v7回执不代替本版验证；本表当前P2/P4/SDK等PASS均依据本v11组合的实际RESULT认定。',
    }
    for before, after in replacements.items():
        assert text.count(before) == 1, before
        text = text.replace(before, after)
    text += ('\n覆盖补充：旧公共门/SDK与wire-error传输、JSON/error、结束序列通过，不代表逐包严格delta.role零异常；历史角色审计35,862请求/609,654空角色包来自53,869请求的历史35臂数据，不作本次run-all分母。详见本包ROLE-SCOPE。新Root01+Route03组合资格、实际新Mock写回/角色与性能证据须另行封存验证，不能从本旧v11 PASS外推。\n')
    assert '最终组合完整Go/vet与公共E2E待执行。' not in text
    (new / 'GATES.md').write_text(text, encoding='utf-8')
    gates = read(old / 'GATES.json')
    gates['metadata_revision'] = {'revision':2,'kind':'NARRATIVE_CORRECTION_ONLY', 'basis_RESULT_sha256':sha(result_path),
        'full_Go_vet':'PASS','public_original_run_all':'PASS_ONCE', 'original_GATES_md_sha256':old_manifest['GATES.md'],
        'strict_per_packet_role_contract':'NOT_ASSERTED_BY_OLD_PUBLIC_GATE','new_Root01_Route03_qualification':'NOT_CLAIMED',
        'correction_receipt':'CORRECTION.json'}
    save(new / 'GATES.json', gates)
    handoff = (old / 'HANDOFF.md').read_text('utf-8-sig')
    handoff += ('\n\n本包为v11公共门元数据修订02。GATES中完整Go/vet与公共E2E现明确标为已通过，依据原实际RESULT/FINAL；旧v01及其遗留展示文字保留供追溯，原始运行收据没有变化。ROLE-SCOPE列明严格角色不在旧公共门逐包覆盖内。新排空Root01与Mock Route03的组合、最终binary、写回/角色及性能资格另验，本次未重新运行任何测试。\n')
    (new / 'HANDOFF.md').write_text(handoff, encoding='utf-8')
    prompt = ('请只读接收本v11元数据修订包：' + str(new) + '。先校验本包BUNDLE-SHA256/EXPORT/CORRECTION，再校验父v01 BUNDLE SHA24e66d753d8cbb7500d269d58069a197e67236f177df79d2997799291e754028仍保持15项原字节。\n'
        '核对原RESULT SHAaed9779390ca42e3d01877be6c93c8a4dfe1f7d85b90a355b743ff09376a8aff、FINAL SHA6567c9c8742fb7206a590e10fc091f233f0637f12fee72d0fff3fb65e151cc06和WINDOW归还，确认唯一原始run-all exit0、完整Go/vet/10套件PASS、SDK13/13、79检查0失败0警告。GATES.md中待执行与v7代替本版等遗留叙述已按此纠正；这只是显示元数据修订，不是新测试。\n'
        '并列ROLE-SCOPE边界：旧SDK/传输审计通过不保证逐包严格角色零异常；历史35臂53,869请求中35,862请求/609,654空角色包不作run-all分母。新Root01+Route03只依其最终source/binary封存、独立门与实际新数据认定；旧v11公共PASS不能外推native Store/Put、严格role、排空、性能或新组合资格。\n'
        '无需为此重跑旧run-all、整数24、Go或服务。将最新展示指向本修订，保留原v01和所有raw收据；本提示词不授予额外运行、发布或主线修改权限。\n')
    (new / 'NEXT-STEP-PROMPT.txt').write_text(prompt, encoding='utf-8')
    correction = {'kind':'METADATA_ONLY_VERSIONED_CORRECTION','revision':2,'parent_path':str(old),
        'parent_EXPORT_sha256':sha(old/'EXPORT.json'),'parent_BUNDLE_sha256':sha(old/'BUNDLE-SHA256.json'),
        'RESULT_sha256':sha(result_path),'FINAL_sha256':sha(old/'FINAL-RECEIPT.json'),'WINDOW_RETURN_sha256':sha(old/'WINDOW-RETURN.json'),
        'runtime_receipts_raw_source_binaries_changed':False,'new_run_all_invocations':0,'Go_native_services':'NOT_RUN',
        'corrections':replacements,'original_GATES_md_sha256':old_manifest['GATES.md'],'corrected_GATES_md_sha256':sha(new/'GATES.md'),
        'original_GATES_json_sha256':old_manifest['GATES.json'],'corrected_GATES_json_sha256':sha(new/'GATES.json'),
        'role_scope_sha256':sha(new/'ROLE-SCOPE.json'),'support_hashes':'Original execution support hashes unchanged; this display correction uses a separate generator',
        'generator_sha256':sha(Path(__file__)),'scope':'Only old v11/19aa/0f355/0d31 public gate; no qualification claim for new Root01/Route03'}
    save(new/'CORRECTION.json',correction)
    export=read(old/'EXPORT.json')
    export['status']='FINAL_PUBLIC_FUNCTIONAL_PASS_METADATA_REVISION_02'
    export['metadata_revision']={'revision':2,'original_packet':str(old),'original_EXPORT_sha256':sha(old/'EXPORT.json'),
        'original_BUNDLE_sha256':sha(old/'BUNDLE-SHA256.json'),'CORRECTION_sha256':sha(new/'CORRECTION.json'),
        'runtime_evidence_unchanged':True,'retests':0,'latest_GATES':'GATES.md + GATES.json','role_scope':'ROLE-SCOPE.json'}
    export['scope']=list(export['scope'])+['Old public gate does not assert zero strict per-packet delta.role violations','New Root01 + Route03 final combination requires its own exact frozen binding and independent validation; this packet does not establish qualification']
    save(new/'EXPORT.json',export)
    manifest={p.relative_to(new).as_posix():sha(p) for p in new.rglob('*') if p.is_file()}
    save(new/'BUNDLE-SHA256.json',manifest)
    assert all(sha(new/n)==h for n,h in manifest.items())
    assert all(sha(old/n)==h for n,h in old_manifest.items())
    unchanged=[n for n in old_manifest if sha(new/n)==old_manifest[n]]
    assert {'FINAL-RECEIPT.json','WINDOW-RETURN.json','raw-evidence.zip','SOURCE-FROZEN.json','BINDING.json'}<=set(unchanged)
    pointer={'revision':2,'path':str(new),'EXPORT_sha256':sha(new/'EXPORT.json'),'BUNDLE_sha256':sha(new/'BUNDLE-SHA256.json'),
        'source_zip_sha256':export['source']['sha256'],'runtime_result_sha256':sha(result_path),'new_test_runs':0}
    save(ROOT/'PUBLIC-GATE-METADATA-LATEST.json',pointer)
    note='\n\n本旧v11公共门最新展示修订为`versions/final-minimal-v11-05/handoff/public-gate-v11-02-metadata/GATES.md`：完整Go/vet与公共E2E均已通过；原v01遗留待执行句已在新包更正，旧封存与实际收据保持原字节。本次仅元数据修订，未重测，也不外推新Root01+Route03资格。接收步骤见修订包NEXT-STEP-PROMPT.txt。\n'
    for name in ('HANDOFF.md','WINDOW-READY-01.md'):
        p=ROOT/name
        old_text=p.read_text('utf-8-sig')
        assert 'v11-02-metadata/GATES.md' not in old_text
        p.write_text(old_text.rstrip()+note,encoding='utf-8')
    for name in ('TASK-STATE.json','CANDIDATE-SELECTION.json'):
        p=ROOT/name; state=read(p); state['public_gate_metadata_revision']=pointer;save(p,state)
    with (ROOT/'NEXT-STEP-PROMPT.txt').open('a',encoding='utf-8') as stream:
        stream.write('\n最新公共门展示更正接收步骤：'+str(new/'NEXT-STEP-PROMPT.txt')+'；原v01保留，完整Go/vet与公共E2E实际已通过，新组合资格另验。\n')
    print(json.dumps({'revision':2,'bundle_files':len(manifest),'EXPORT_sha256':sha(new/'EXPORT.json'),
        'BUNDLE_sha256':sha(new/'BUNDLE-SHA256.json'),'old_bundle':'UNCHANGED','unchanged_copied_files':len(unchanged),'new_runs':0}))


if __name__=='__main__':main()
