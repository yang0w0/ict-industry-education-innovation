# 普通 SSE 生命周期隔离候选 01

已交付产品代码及离线材料，状态为 **PREPARED / NOT_COMPILED / NOT_RUN / NOT_READY_TO_EXECUTE**。后续须两位组长独立静态复核、路由组 fixture/runner/config/payload/spy/teardown 绑定及新的窄 Go 签票；没有复用旧票或891资格结果。

- 基线源ZIP：`2ad1e77f4defb4d18b8f7365885acf3c5ae457fb45b1d826d0bbbdfef17709d0`，完整891文件。
- 候选 `delivery/source.zip`：`31c9684d865572351ec1d309e75d3bd11c41aeccfe534da5778ab388b42ad4b5`，892文件。
- `SOURCE-MAP.json`：`fed3d4f5f47d7331cfeb23668f6c8cb18e431b79756edb185f2d29243bb1c398`。
- `SOURCE-DELTA.json`：`bae68a34f5d7c0ff8a49eed4bb45b8655cfdde626443dfb8d8730093396ea026`，逐文件完整比较；887不变、4修改、1新增、0删除。可读完整补丁为 `DIFF-FROM-891.patch`。

M3修改 `internal/backend/adapter.go` 与接口文档：新增 Abort/CleanupDone 和异步body的可选 StreamCleanupNotifier；异常先取消实际upstream lifecycle，body有效Close由abort/drain/timer共用once；真实M3完成通知等待drain/body+notifier、已启动timer callback及lifecycle清理，旧Close/BG兼容不改。它不证明所有net/http后台任务、远端停止或HTTP复用。

M11修改 `internal/api/server.go`、新增 `internal/api/ordinary_stream.go` 并更新接口文档：普通源SSE真实单读取pump；同buffered reader转交M3清理；真实cleanup/pump/watcher退出后，actual池归还和各适用终态账户归还。live原循环及M4/M7实现不改；没有新增训练、派发、默认参数或写失败补DONE。原EOF/读错误既有协议终态仍保留，不能因此称源完整。

实际接口以**冻结SOURCE-MAP/源码**及 **handoff03的BeforeRead + handoff04的异常Abort语义**为准。handoff01/02是历史工作快照，其SHA不是最终源绑定。Event只非阻塞观察；BeforeRead与BeforePumpExit是两个明确测试门，必须由fixture teardown解除。严格ORD02只能靠真实pump门→实际writerEntered→同pump真实下一Raw Read.enter/block的独立确认，不单凭无缓冲交接。

`RESOURCE-AND-RECOVERY-MAP.md/json`给真实ID、源挂点、账户/lease移交与终态归还、同reader和无自等依赖；`CONFIG-AND-DRAIN-BINDING.json`给源事实：原adapter headerTimeout、手工Response默认60s、pre/底层各1MiB及同一cleanup timer。**实际fixture配置尚未提供**，对应SHA为null，不能把这些源事实当P03已齐。

`COMMAND-SUGGESTIONS.json`列六个保持原字节的无HTTP M3根项exactregex；ORD两项最终root/runner由路由组提供，当前命令为null。六项+两ORD不能替代完整跨模块build/test/structure、格式、race、真实HTTP reuse/abort或891资格。

`RESPONSE-LITERAL-INVENTORY.json`记录28个字面量的静态定位，唯一生产构造位于M3 adapter，懒初始化支持既有测试/手工字面量和nil。`STATIC-REVIEW.json`明确源判断与未知项；`ARTIFACT-VALIDATION.json`仅记录字节/JSON完整性。Go、test、build、gofmt/格式检查、fixture、服务、HTTP、native、压测均0。

路由组仅写其私有stage overlay的 `ordinary_lifecycle_fixture_support_test.go`、`ordinary_lifecycle_fixture_test.go`。本线没有新增测试。公共891/intake、旧合同/review和资格控制器没有写入。新M4 epoch/token/观察器/反馈仍未实现并关闭；live排除本轮新训练，整链内存与任意Write/Join/cleanup/远端停止SLA仍UNKNOWN。
