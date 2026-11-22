# M4 v05 两文档差量收口

结论：D01、C04 已在指定 v05 文档准确同步；本次文档差量未见新阻塞。只审文档表达与既有评审边界，不重新认证实现或执行结果。

绑定 `version05/source/docs/interfaces`：api.md SHA `39c03c3e916b86c0ca32f95f35cd768a1813b19ef35525368984efb29d1e44c1`；registry.md SHA `16c402c27394303fadce35006291dfc09493644bd57e8259bde364394c4071e2`。与负责人指定值一致，保存及收口读取前后稳定。对照只取旧评审 `dependency-v03/docs/interfaces` 的两份文档；四份原字节与 CR 归一化 diff 随包保存，证据行号按 LF 计。

| 项目 | v05 证据 | 判断 |
|---|---|---|
| D01 entry/trace | api.md:41–47；registry.md:37–49 | PrepareDoEntry 工厂、entry.StartDo 实际 callback 提交、同 entry Once 幂等、真实新 Do 新 entry/trace、不可值复制、非 nil 零值不属支持契约均明确；未把重复通知与第二次真实调用混同。 |
| 启用范围 | api.md:339–353 | scalar 为 phases OR capacity；两者 OFF 不建 scalar；capacity-only 不自动开启 phaseStats、handler_enter_unix_ns、M8 Observer 或完整决策日志；M8 Observer 仍仅 phases 开启，完整 trace 原门不变。 |
| 观测含义 | api.md:45–52、64–75；registry.md:51–55 | WroteRequest 非 Do/首字节/首正文，缺回调不等于没写；两种 elapsed 不可直接相减；A/D 非 inflight/远端物理次数；各 Valid、覆盖/UNKNOWN、overflow 与原因覆盖边界保留。 |
| C04 熵故障 | registry.md:64–68 | 文档已把 Go1.27.4 crypto/rand.Read 底层失败 fatal 与 newCapacityClock 可返回 err 分支分开，明示未注入、不能保证继续服务，OFF 不构造 clock。仅确认这项限定表述已同步；未读/验证工具链实现，也未实测熵故障。 |
| 成本归因 | api.md:54–57、73–75 | phasesOff/capacityOff 到 phasesOff/capacityOn 是 legacy scalar+capacity 整包；纯 capacity 增量须两臂已有相同 scalar/phases、同 log_decisions/源码/配置/输入。两臂已有 scalar 的组件 benchmark 不外推 native；完整 JSON/global RSS/原生端到端成本仍 UNKNOWN。 |

文档升级没有把源码静态契约提升为产品测试、真 HTTP、race、原生或性能验收。负责人转述的 v05 5 roots/9 指定 run+pass 属原执行者/路由负责人审查范围；本次未读 raw，不独立认证。文档中的待验证/NOT_RUN 为保守状态文字，也不据此否认或扩写另行提供的执行证据。

本次仅阅读上述四份文档，未重读旧80项、生产代码、新测试或工具链；Go/test/build/gofmt、Python作者脚本、HTTP/服务/native 执行0，源树与旧评审/封条修改0。不要求额外 Go，不补产品实现，不与 L3/SSE892 合包。只交缓存负责人后经 routing lead。
