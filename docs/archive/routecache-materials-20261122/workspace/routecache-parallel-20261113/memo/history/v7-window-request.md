# memo-functional-01

状态：READY，尚未获取窗口。原主线和原库只读。

需要唯一重负载窗口约 5–10 分钟，冷构建、M8 全包测试、定向 race 和 gateway 构建；仅测试自建随机 loopback HTTP 端口，不使用现有原生服务、Qdrant 数据库或压测端口。不跑正式负载。

入口：`python -B run_checks.py --ticket <absolute-ticket.json> --go <actual-GOROOT>/bin/go.exe --gcc <gcc16-root> --out checks-01`。

授权票据格式：`{"state":"GRANTED","scope":"memo-functional-01","granted_by":"缓存或路由窗口负责人/明确消息标识","no_concurrent_heavy_jobs":true}`。

可由原负责人在本目录创建票据后代跑，或明确通知 memo 对话并交付票据。等待授权期间不运行编译。runner 的所有源码、缓存、临时目录、二进制和收据均位于 memo 专属目录，原源码封存 SHA：`3abed1fb949873c15c65d8723bb68ab4a32b4589538a53fee2d79bfc4706f8f3`。

测试覆盖：原容器 TTL/旧代/clone/字节容量；新增公共 LookupSemantic 的真实 HTTP RPC 开关对照、正负决策分母、诊断绕过、版本切换及回滚、Reset、负 memo 在 profile 发布后失效、完整输入指纹、并发 clear/get/put、精确 TTL 边界和交付回执隔离。新增固定 CPU lane 标签和正文驻留观测，默认 memo 仍关闭。

服务测量需要下一次单独窗口，待功能通过后冻结入口。先 memo-only/Gref，缓存候选只接收原线封存，不做 D/L/权重搜索。正式 D/G 由路由集成线执行。

## 已备服务入口（功能通过后另排）

`python -B run_native.py --ticket <native-ticket.json> --checks <owned-check-dir> --name memo-only-01`；票据 scope 为 `memo-native-memo-only-01`，其余字段同上。固定六臂 G0/memo/memo/G0/G0/memo，完整原池 C32/60s、每臂全新私有库和网关，guard 同开、eviction 同关。预计 15–25 分钟，非正式验收。`--profile-cpu` 仅供额外诊断批次；正式选型对照默认不采 CPU profile。冻结支持与入口已通过 Python AST。`python -B analyze_native.py native/memo-only-01` 复算，缺失不填零。

已看到 answer 首短测优先排队；本线等待其明确释放后由缓存负责人交接，不自行抢占。
