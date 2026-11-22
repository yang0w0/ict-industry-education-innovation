# TTL 过期缓存正确性候选 01

2026-11-15，A/M7。独立候选；原 a01/a02/a03 配置与成员原 delivery.patch 保持封存，不影响 D 的公共二进制/S02。修改仅为 servicecurve.go、七项定向测试草案、M7 变更记录。

聚合缓存原先只有 dirty/ring长度变化才重算，时间跨 TTL 本身不触发失效。候选增加三个内部缓存标量：上次聚合时刻、当时生效 TTL、最早非零保留样本时刻。沿用原 `now.Sub(at)>ttl`，普通 read 只做 O(1) 比较；下一样本真正过期才重算原有窗口/排序/拟合，同时更新最早剩余时间。选择最早时间不依赖环形插入顺序。全部过期后也可 O(1) 复用空结果，不反复扫描旧 ring。

TTL 配置变化会重算，TTL=0仍不过期，zeroAt仍按原规则保留。样本没有被物理删除，所以扩大/关闭 TTL 仍能按原谓词重新考虑有界ring内的样本。读时刻倒退会重算，避免把较晚时刻排除的样本永久漏掉。没有新增 Clock.Now、配置项、公开字段或单位，也未改聚合求和次序、曲线公式/阈值、预算、权重、调度、预留或工作账。

七项草案覆盖缓存后无put跨TTL及全部过期、严格边界/刚越界/部分过期与乱序插入、TTL0、TTL缩短/延长/启停、zeroAt混合、读时钟回退/未来样本、正常缓存复用与新put失效。全部用传入的确定性时间，无sleep、服务或性能负载。缓存复用通过聚合时刻保持不变验证，不能用“每次重算但数值相同”通过该断言。

`CHANGES.json` 给出三个文件的前后SHA、独立补丁SHA与原配置/原补丁保持的SHA；`preimage/` 保留旧文件。`offline-check.json` 只记录文本/文件校验，所有 Go/gofmt/动态检查均 NOT_RUN。当前不宣称 C128 性能提升。

最窄待执行（仅协调者新窗口票后）：

```powershell
gofmt -d internal/routing/servicecurve_ttl_test.go
go test ./internal/routing -run '^TestServiceCellTTL' -count=1
```

若上述通过，再由协调者决定既有 service-curve 回归和后续 a03 功能资格是否整合；本候选不提前授予 a03 ready。
