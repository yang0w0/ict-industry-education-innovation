"""Record only sealed and actually validated v6 results."""
import json
from pathlib import Path

root=Path(__file__).resolve().parent
read=lambda path:json.loads(path.read_text(encoding='utf-8'))
export=read(root/'handoff/v6-publication-wait/EXPORT.json')
checks=read(root/'publication-wait-validation-01/results.json')
assert len(checks)==7 and all(step['exit_code']==0 for step in checks)
assert export['patch_applies_and_reproduces_archive_with_newline_restoration']
receipt=dict(version='v6-publication-wait',binary_sha256=export['candidate_binary_sha256'],
    source_zip_sha256=export['candidate_source_zip_sha256'],files=export['files'],
    validation=checks,correctness_scope=['original poisoned learning/replay chain rejected; valid origin can learn and hit',
        'normal retrieval grammar unchanged by private answer guard grammar',
        'HTTP/SSE origin bytes preserved; invalid cache admission/complete replay rejected',
        'publication waiting bounded by query concurrency and original request budget; cancellation releases slot',
        'unready ownership metadata cannot publish an unpinned lifecycle hit'],
    defaults='answer_guard, eviction, query_memo, publication_wait remain off',
    real_C32_status='NOT_RUN',adopted=False,
    limits=['Guard numerical proof currently covers complete context-free rectangle tasks only; schema_only is not generic factual proof.',
        'Local publication gate is not a distributed lock. Shared Qdrant collection remains unsupported.',
        'No claim of optimum, throughput/latency improvement, or completed real generalization acceptance.'])
(root/'publication-wait-validation-01/STAGE-RECEIPT.json').write_text(json.dumps(receipt,indent=2,ensure_ascii=False),encoding='utf-8')
state=read(root/'search-state.json')
state.update(phase='V6_GUARD_PUBLICATION_WAIT_SEALED_AWAITING_C32_WINDOW',goal_status='active',
    source_state='Active source sealed as v6-publication-wait; full checks11/race06 passed; no v6 service measurements yet',
    next_action='After explicit peer window release run same qualified v6 G0/guard/retention-guard/retention-wait-guard C32 isolation; no current experimental configuration adopted')
for item in ['v5 original wrong-answer learning chain reproduced and guard regressions passed; v5 export preserved but superseded',
             'v6 guard grammar isolated from retrieval; bounded lifecycle publication waiting and unready-metadata read gate passed directed/full/API/race checks',
             'v6 complete 828-file source/patch reproduced bytewise from frozen archive; real C32 isolation NOT_RUN']:
    if item not in state['completed']:state['completed'].append(item)
(root/'search-state.json').write_text(json.dumps(state,indent=2,ensure_ascii=False),encoding='utf-8')
handoff=root/'handoff-cache.md'
text=handoff.read_text(encoding='utf-8')
section='''## v6：答案守卫隔离与有界检索等待（回归通过，服务待验）

当前活动树已封存为 `qualified/v6-publication-wait/`，二进制 SHA256 `534fa31ff75323ee9143863e8572dae464a090a6f3979f7fdb9d0b2b1ea3531a`。完整精简源码 `handoff/v6-publication-wait/source.zip` 为 828 文件，SHA256 `dde713a4cfbee00f3fa7884b2cf64ab85d6d0efbfd59dcf7bac97c37dca9f20b`；changes.patch SHA256 `78852e77191529db8f43efb0e145eafbb2bb689f2632fc6a745d63d577745fdb`。补丁及显式换行恢复已复现全部源码 SHA。请使用封存件，不读取活动树推断历史受测版本。

`publication-wait-validation-01`、`checks-11`、`race-lifecycle-06.json` 均通过。守卫专用单位语法移入只读副本，原检索语法文件恢复 v4 字节；定向用例验证前后普通检索结果不变。新增可选 `cache.l3.eviction.publication_wait=true`：发生维护互斥时，等待槽最多为原 `max_concurrent_queries`，沿原 QueryBudget/请求取消退出，无额外协程；默认 false。维护未恢复就绪时不发布无法 pin 的 HIT。Reset/version/TTL/上下文、score=.7/margin=.06、8秒停止预算保留。仅本进程 gate，不是多副本锁。

所有新增功能默认仍关闭。启用答案守卫为 `answer_guard: {enabled: true, max_answer_bytes: 4096}`；等待只配合显式独占集合的 eviction/query_memo。先用同一 v6 二进制做 G0、guard-only、guard+旧淘汰、guard+等待淘汰四臂隔离。真实 C32 尚未执行；不宣称消除全部模型幻觉、性能改善或最优比例。

'''
if '## v6：' not in text:text=text.replace('## ① 错误复用：实测仍未关闭',section+'## ① 错误复用：实测仍未关闭',1)
handoff.write_text(text,encoding='utf-8')
print(json.dumps(dict(version=receipt['version'],C32='NOT_RUN',adopted=False)))
