import json
from pathlib import Path

root=Path(__file__).resolve().parent
p=root/'handoff-cache.md'
text=p.read_text(encoding='utf-8')
old='集成暂缓：v5 曾把新增单位句语法同时放入检索解析器。虽然全部回归通过，为严格隔离关闭守卫时的旧检索行为，活动树正将该规则移到守卫私有、只读的语法副本。请等待下一次封存版本，不导入活动源码；v5 原件留作已测阶段证据。'
new='仅 v5 集成暂缓（已由 v6 取代）：v5 曾把新增单位句语法放入共享检索解析器。v6 已将其隔离到守卫私有、只读语法副本并验证普通检索结果不变；v5 原件仅保留历史证据。v6 guard-only 可按上节完整配置用于独立重建和联合验证，不以本段误判为 v6 禁用。'
text=text.replace(old,new)
section='''## v6 guard-only 的可用集成边界与完整配置绑定

可使用 `handoff/v6-publication-wait/source.zip`（828文件，SHA256 `dde713a4cfbee00f3fa7884b2cf64ab85d6d0efbfd59dcf7bac97c37dca9f20b`）重建 guard-only 模式，eviction/query_memo 关闭。它通过完整原池派生工程流 C32/60秒单臂、HTTP/SSE/GT/NEW/accounting、零维护/预热错误和零队列停止门；这允许下一步联合验证，不等于已采用最优参数、独立重复验收或通用事实正确性证明。

健康通过臂：`service/guard-publication-wait-02/01-guard/manifest.json`，SHA256 `349d9e24e741da104b597b8bd9ee249b0331130f2ac5095a74f8971ec01aa2d3`；其实际完整配置为同目录 `gateway/instance/config.json`，SHA256 `f9b585375a87499bee877afe0e639039f25ddaa26ccba686e958f4652abd70bf`。机器可读绑定为 `v6-service-stage/integration-bindings.json`。包含所有原配置及 answer_guard enabled=true/max_answer_bytes=4096，不以少量开关代替完整绑定；环境/依赖/数据副本和受测二进制见该臂 manifest/protocol/started 收据。

本 Goal 采用的严格停止门为：worker_joined=true、active_work_after_join=0、pending_semantic_tasks=0、forced_cancel=false、elapsed_ms<=8000，并核对所有原生服务正常退出。原接口允许 quiesce 后留有未持久化的排队任务，故 pending>0 可记“旧接口停止门通过”，不能写为当前 Goal 的零队列/完整后台排空通过。queued_tasks_at_request 与最终 pending 同时保留。所有检查都不把无强制取消等同于任务已持久化。

活动树在 v6 后已有未封存 v7 修复（H 到 L 跨周期状态、显式整数输出格式），目前未跑测试或服务；请勿复制活动树与 v6 混绑。v6 ZIP/二进制及其单轮服务证据不受后续编辑影响。联合改动需新源码/二进制 SHA 与同构建对照，不继承 v6 性能结论。

'''
if '## v6 guard-only 的可用集成边界' not in text:text=text.replace('## ① 错误复用：实测仍未关闭',section+'## ① 错误复用：实测仍未关闭',1)
p.write_text(text,encoding='utf-8')
p=root/'search-state.json'
state=json.loads(p.read_text(encoding='utf-8'))
state.update(phase='V6_REPOSITORY_E2E_RUNNING_V7_SOURCE_PENDING_CHECKS',source_state='v6 immutable export service-tested; active source has untested v7 H-to-L hysteresis and explicit integer-format guard changes',
    next_action='Finish v6 archive-bound original repository e2e, return window; then acquire next slot for v7 targeted/full/race/build/export and fresh policy searches.')
p.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
print('integration bindings and active-source scope recorded')
