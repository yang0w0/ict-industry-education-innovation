"""Offline B-only fixture review; never executes Go, a binary or a server."""
import json
from pathlib import Path
from prepare import ROOT, read, save, sha, copy_verified


def main():
    source = ROOT.parent / 'drain-audit'
    patch = source / 'patches/01-semantic-shutdown-drain.patch'
    expected = '882aa32e77d34625cc60a9d9dc0d4747fbafbbfb7086bf1d452b76f4af697ee1'
    assert sha(patch) == expected
    out = ROOT / 'audits/drain-B-20261113-01'
    assert not out.exists()
    out.mkdir(parents=True)
    inputs = {}
    def capture(p, name):
        inputs[name] = {'original': str(p), 'sha256': sha(p)}
        copy_verified(p, out / 'inputs' / name, inputs[name]['sha256'])
    capture(patch, '01-semantic-shutdown-drain.patch')
    for name in ('test-fail-before.log', 'test-pass-after.log'):
        capture(source / 'evidence' / name, name)
    for name in ('cmd/gateway/main.go', 'cmd/gateway/semantic_shutdown_drain.go', 'cmd/gateway/semantic_shutdown_drain_test.go', 'internal/cache/semantic.go'):
        capture(source / 'source' / name, 'baseline/' + name + '.txt')
    s = patch.read_text('utf-8-sig')
    assert '+\tcase <-time.After(15 * time.Second):' in s
    assert '+\tif pending, _ := drainEvent["pending_semantic_tasks"].(float64); pending != 0 {' in s
    assert '+\t\t\tdrainEvent = evt' in s
    findings = [
        {'id': 'B01', 'priority': 'P1', 'title': '真实signal正例未执行8秒与严格ack验收',
         'where': '新增cmd/gateway/semantic_shutdown_drain_e2e_test.go:289-330（直接从B patch恢复行号）',
         'evidence': 'signal helper返回后才开始15秒wait；未检查drain_budget_ms或elapsed_ms；只保留最后一个drained事件；pending/active类型断言丢弃ok，缺失或错型被当0；未查failed事件与fanout_cleanup_after_http。',
         'minimum': '成功必须exit0、drained恰1/failed0；字段存在且类型正确；预算整数8000，elapsed为有限非负数且<=8000；pending/active为整数0，http/worker/fanout为true、forced为false，请求时计数为非负整数。signal调用前开始外部总计时，内部8秒不得放宽；进程收尾grace单独写明且不超过已有10秒stop约束，不能用15秒代替8秒证明。'},
        {'id': 'B02', 'priority': 'P1', 'title': '空队列与join不证明profile写入成功，真实失败/拒新路径缺验收',
         'where': 'B patch drainQueuedProfiles/beginSemanticProfileWork；基线internal/cache/semantic.go:1199-1303；新增signal测试只有成功依赖',
         'evidence': 'profile返回void；embedding失败仅failures++后return，Put失败failures++后continue；release仍归零active。B最终只判pending/active，未检查本次drain cohort profile失败/取消/未完成。现有M8拒新单测只覆盖Drain后顺序StoreSemantic，不覆盖enqueue与Drain竞争或真实signal失败进程。',
         'minimum': '产品唯一负责人明确本次drain cohort（含请求时已active任务）的终态/失败账本与严格失败语义，不能混用包含lookup、维护及历史错误的全局failures。夹具最少加embedding失败、Put失败表驱动负例：nonzero exit、failed恰1/drained0、失败与未完成计数诚实；预算耗尽真实signal负例同样验收并回收。补accepted enqueue/Drain竞争与拒新证明，拒绝不得入队或发依赖RPC。'},
        {'id': 'B03', 'priority': 'P2', 'title': '超时cleanup没有join/reap，helper与build也无局部deadline',
         'where': '新增e2e_test.go:113-116,210-219,289-295；e2e_windows_test.go:30-44',
         'evidence': 'Wait在goroutine，Cleanup未同步读取ProcessState后Kill，未等Wait返回即关日志；异常路径可能并发访问ProcessState并与TempDir回收竞争。build和CTRL_BREAK helper的CombinedOutput都没有独立超时；若helper挂住，15秒select尚未开始。此处是静态风险，未运行-race证实。',
         'minimum': '以关闭的done信号同步唯一Wait，cleanup只对自有未终态子进程Kill并有界等待reap，再关日志/回收TempDir，不并发读取ProcessState。build/helper设有界CommandContext并为父测试deadline留清理余量。强制回收始终属于测试失败，不能记正常退出。'},
        {'id': 'B04', 'priority': 'P2', 'title': 'backlog/写全的正例证据可以更精确',
         'where': '新增e2e_test.go:39-45,70-89,238-287,333-339',
         'evidence': 'firstEmbedHit来自前后台共用/embed，不能单独证明profile正在执行；queued_at_request>0能证明backlog，但不证明active。12unique IDs只证明假存储收到12个不同ID，未检查提交任务集合/答案payload，不能称真实Qdrant持久化。',
         'minimum': '使用profile特异的受控依赖barrier，正常signal用例同时验证真实非空pending与active；按已提交12个任务的question/tenant/model/revision/答案检查假存储payload集合，并确认成功响应。保留这是HTTP假存储契约测试的边界；避免任意sleep或只数ID替代证明。'},
        {'id': 'B05', 'priority': 'P2', 'title': '已知pop计数与Quiesce优先组合需要确定性回归',
         'where': 'B patch semantic.go requestShutdownSignal/trackPoppedPending/runWorker；新增semantic_drain_test.go:131-142',
         'evidence': 'channel receive后才trackPoppedPending存在快照漏计间隙。snapshot在drain && !quiescing时才加popped；已有Quiesce优先单测只把任务留在channel，未覆盖已pop、未准入再Quiesce/Drain，可能len(queue)=0掩盖未完成任务。',
         'minimum': '认可Root在enqueue锁下维护已接受未开始总数的方向，但须由Root实现并保持原Quiesce停止行为。本线不出产品补丁。增加确定性pop→track/准入barrier与Drain→Quiesce、Quiesce→Drain两种顺序，验证账本不丢、拒新，未完成不得成功ack；不要依赖随机重复竞态命中。'},
        {'id': 'B06', 'priority': 'P2', 'title': '信号隔离方案合理，构建身份和平台范围仍需明确',
         'where': '新增e2e_test.go:111-116；e2e_windows_test.go:23-80；e2e_unix_test.go:1-19',
         'evidence': 'Windows用自有隐藏console、子helper AttachConsole(pid)、CTRL_BREAK并以真实进程Wait验收，优于直接Kill；但go从PATH解析，自建binary未记SHA/源图，且go test -race不会自动给该go build加入-race。非Windowshelper使用!windows却依赖Unix信号API。',
         'minimum': '复验优先注入已封存候选binary并核SHA，或记录实际go路径/version、build argv、源码图和子binary SHA；明确子gateway是否-race。按项目支持的Unix GOOS设build约束，Windows/Unix结果分别报告；未跨OS编译运行不能宣称已可移植。保留独立helper和隐藏console，不向别的console/PID广播。'},
    ]
    existing = ['真实Windows CTRL_BREAK调用与exit0检查', '正常路径HTTPDrained/WorkerJoined/ForcedCancel检查',
        '非空队列快照及12unique假存储写入正例', 'M8 drain backlog/popped等待/取消/顺序拒新/Quiesce优先单测',
        '原装配层已有HTTP与worker共享deadline、失败ack、join超时单测；不能冒称无覆盖']
    matrix = [
        {'case': 'S1 正常真实signal', 'required': '受控pending+active；12预期任务payload全写；严格typed ack(8000/elapsed<=8000/drained1/failed0)；exit0、无强杀、完成reap'},
        {'case': 'S2 依赖失败（embedding/Put）', 'required': '冻结cohort失败/未完成账本；失败进程nonzero、failed1/drained0；无伪造零或丢任务来放行'},
        {'case': 'S3 真实signal预算耗尽', 'required': '共享8秒包含HTTP与semantic等待；失败nonzero、failed1/drained0；未观测终态保留unknown；所有自有进程与假依赖有界退出'},
        {'case': 'U1 计数/拒新/优先级', 'required': '确定性pop前后屏障、enqueue/Drain竞争及Drain/Quiesce两种顺序；accepted账本守恒且拒绝无新RPC'}]
    review = {'status': 'OFFLINE_REVIEW_REQUIRES_SUPPLEMENTS', 'scope': '仅B，不叠A；不改产品；不运行Go/native/race/run-all/24；不修改既有v11合格封存',
        'patch_sha256': expected, 'inputs': inputs, 'existing_coverage': existing, 'findings': findings, 'minimum_matrix': matrix,
        'historical_logs': {'before': '显示pending9却成功ack，被本夹具判FAIL', 'after': '显示pending0、elapsed449.2893、12unique，正例PASS；仅对应审计方patched-source，不等于当前Root v12或最终组合已测',
            'binding_limit': '这两份raw日志自身不带冻结Go源图/子binary SHA/完整构建命令，不能单靠日志把当前补丁或v12认定已合格'},
        'runtime_validation': 'NOT_RUN by explicit instruction', 'v11_receipt_sha256_unchanged': sha(ROOT / 'versions/final-minimal-v11-05/FINAL-RECEIPT.json')}
    assert review['v11_receipt_sha256_unchanged'] == '6567c9c8742fb7206a590e10fc091f233f0637f12fee72d0fff3fb65e151cc06'
    save(out / 'REVIEW.json', review)
    text = 'B补丁与真实Windows signal夹具：离线独立审查\n\n结论：有真实正例与部分失败单测，尚不足作为严格8秒/写全/失败退出验收。仅审B，未叠A、改产品或启动Go/native；v11封存保持原状。\n补丁SHA256：' + expected + '\n\n'
    for f in findings:
        text += f['id'] + ' [' + f['priority'] + '] ' + f['title'] + '\n位置：' + f['where'] + '\n证据：' + f['evidence'] + '\n最小补充：' + f['minimum'] + '\n\n'
    text += '最小复验矩阵（现在不执行；需新源/Mock封存和缓存有效窗口）：\n'
    for m in matrix:
        text += m['case'] + '：' + m['required'] + '\n'
    text += '\n历史raw正例和负例已独立查看并按SHA快照；不是当前v12合格凭证。原装配层已有共享deadline/失败ack/超时单测，不重复造同义单测，补真实signal链的边界即可。\n'
    (out / 'REVIEW.txt').write_text(text, encoding='utf-8')
    prompt = ('请由缓存Root继续唯一产品写入，消费本线离线报告：' + str(out / 'REVIEW.json') + '。\n'
        '只选B，不叠A；保留v11/19aa既有封存和历史失败。优先补锁下accepted未开始账本、Quiesce优先后的诚实未完成计数及本次drain cohort失败终态，避免全局failures混入lookup/历史错误。\n'
        '夹具最小修补：严格typed ack与drained1/failed0、8000和elapsed<=8000、fanout标记；成功12预期payload集合；实际signal依赖失败和预算耗尽非零退出；构建/helper有界超时与唯一Wait的完整reap；确定性pop/优先级/拒新竞争回归。Windows继续独立隐藏console CTRL_BREAK，记录实际binary/source/工具链身份，Unix平台范围如实限定。\n'
        '当前仅准备代码/审查，不启动本线Go/native、不重复原run-all或24；待新的产品源、route新Mock和binary/源图封存并获缓存单窗后，按REVIEW.json的S1/S2/S3/U1做受影响路径复验，保留全部失败、退出/强停/计数/ack原件，再决定是否需要最终组合公共收口。此提示词本身不新增运行、发布或改主线授权。\n')
    (out / 'NEXT-STEP-PROMPT.txt').write_text(prompt, encoding='utf-8')
    manifest = {p.relative_to(out).as_posix(): sha(p) for p in out.rglob('*') if p.is_file()}
    save(out / 'FILES-SHA256.json', manifest)
    assert sha(patch) == expected
    assert all(sha(out / n) == h for n, h in manifest.items())
    print(json.dumps({'review_sha256': sha(out / 'REVIEW.json'), 'manifest_sha256': sha(out / 'FILES-SHA256.json'), 'files': len(manifest), 'findings': len(findings), 'Go_native': 'NOT_RUN'}))


if __name__ == '__main__':
    main()
