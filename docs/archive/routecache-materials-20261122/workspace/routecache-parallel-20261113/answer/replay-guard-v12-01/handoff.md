# 完整回放守卫候选 · 等待新 Go 票

结果限于离线准备：已确认绕行并形成最小产品候选、定向用例和准确补丁；**gofmt、编译、Go 测试、race、HTTP/loopback 和服务均未运行**。不能宣称运行修复通过，不覆盖真实模型或性能。唯一汇报对象为缓存与正确性组长。

## 绑定与改动

父包是 qualified-final-v12-01 的原始 888 文件，archive SHA `cee94168d49b1dbe9afa262c215d87419668d36e92fde8a52116f36513cbef51`，原 FILES-SHA256.json SHA `bcaf7aff22a8e5ab68ec4d2b60b6da8f6980afdc8c09bc2e8127164e5a272f55`。已独立逐项核对 888/888。未写冻结目录、活动库、旧交付或主线。

候选 `delivery/source.zip`：891 文件；6 个修改、3 个新增、882 个原文件字节不变。9 文件详情与前后 SHA/bytes 见 `delivery/PATCH-MANIFEST.json`；独立前后文件见 `review/before`、`review/after`。

| 产物 | SHA256 |
| --- | --- |
| source.zip | 9d41818daa77d334da04185ad2db5714c79f3b9471e5967c928a82aa3c4ee431 |
| FILES-SHA256.json | 5e9797e80fc8ed56f7977dd28d9e1b2d7f7065a036caf34f57ec611c8f0d79c4 |
| changes.patch | 7e53f29f95d00acb9573113994949e2eca840bad60022331b2f59dd92f95b0ac |
| rollback.patch | 37ec4394a247f97d177ff25028bc3e4e5c3bbf5a718ef3856cf906c2ad31637e |
| PATCH-MANIFEST.json | 3080dbc5c6c834c41c830da012d1440fc8991183b6d1f9d03c34f5a88c1dea71 |

## 已确认路径与候选处理

| 基线路径 | 绕行 / 处理 |
| --- | --- |
| M8 Lookup / exactGate | 原有答案守卫保留并收口到 completeReplayAllowed；读取、证明和 L1 promotion 后复查版本；prior exact.Hit 也须先经过版本围栏。 |
| Join 首次与锁后 lookupExactQuiet | 原直接 Get 返回；候选逐层检查完整答案和当前版本，坏 L1 不遮住好 L2。锁释放或 promotion 后再次检查版本再记编排器 HIT。 |
| followComplete | 原 c.result 非空直接 HIT；候选用当前请求和当前版本重新判定，拒绝不计编排器 HIT/MERGED，回到原回源路径。 |
| waitForRemote | rawGetter/getQuiet 和普通 Get 原直接返回；候选两臂均验证，版本切换或拒绝立即安全放弃，不能把拒绝误记为超时。 |
| followCall live subscribe | 现有 subscribe 已拒绝 terminal flight，仍保留活跃 producer；终态/容量降级 followComplete 必须执行完整答案策略。已订阅者不被完整答案校验截断。 |
| M11 server / semantic_overlap | Join、JoinLive、overlapJoin 传同次 LookupResult.Input；M8 重建 Key 并核对全部字段，防止拿另一请求输入校验同一缓存键。 |
| GetOrCompute | 同步传 Input，并处理已存在的 JoinStoredHit 状态，避免回填成功后落入空 leader handle 路径。 |

守卫开启时缺 Input、多 Input 或 Key 不匹配的 Join 返回 JoinNotApplicable；关闭时旧 key-only 调用兼容。合法旧条目无需新增持久化元数据即可复用；拒绝条目允许竞争/回源。不开新默认值，不删除/清库，不改模型/七围栏/TTL/准入判据。L1/L2 Store 的物理 Get 命中统计保持原口径，完整答案验证后的 HIT/MERGED 指 Orchestrator 业务计数。额外绑定/校验的性能成本未测。

## 定向验证设计（未执行）

M8 新增 7 个顶层用例，M11 新增 2 个；计划 52 个叶用例：历史 L1/L2 × 守卫开关 × 合法/非法；缺失/错租户/多个输入；锁后与远端 raw/普通读取 × 合法/非法/读取期间换版本；本地等待前、等待中、完成后换版本；存储读取与 promotion 期间换版本；活跃 live 原始帧继续/终态 journal 拒绝；GetOrCompute 的并发回填；三个 core × 流式/非流式 × 旧合法/旧非法后真实回源及新答案再次命中；overlapJoin 并发回填合法/拒绝。旧 SSE 闭环等待者同步传 Input。

基线漏洞依据是已核代码中的直接返回，**没有伪造基线红测**。这些是公开开发回归，不是盲测；没有读取私有 GT/题/生成器。最终实际用例数、Go 正确性、真实 Redis/多副本行为、race 与性能均待验证。

## 未覆盖与后续排期

统一依据 `workspace/routecache-parallel-20261113\网关优化审查-最终888.md`：本候选只处理 03 完整回放守卫；04 公开开发漏斗仍由组长收口。以下两项仅列限制，不进入本补丁或本次 Go 申请：

- 25：Reset 前已入场的精确请求可能在 Reset 后经原 JoinHandle 晚写回。本候选的模型版本检查不构成 Reset 代际围栏，未修复或验证该问题；建立干净基线须先停入场并排清，在线 Reset 的精确代际另行排期。
- 26：现有精确键文本规范化裁剪整体首尾及逐行行尾空白，对逐字转换、代码或 Markdown 可能损失有效信息。本候选绑定的是现有规范化输入，未解决有效空白保真、版本化键迁移或前缀亲和兼容；需独立公开空白对照后另行排期。

不修改上述规范化、Reset、前缀亲和或冻结 888；本次定向通过也不能作为 25/26 已解决的依据。

## 仅记录旁注

1. Redis 锁：distlock.go 的 redisLock.Acquire 在 SETNX 错误时返回 true,err，orchestrator 计 lockErrors 后沿本地降级路径继续；不再泛称“Redis 错误导致 30 秒等待”。30 秒上限/25ms polling 是真实竞争、持有者失效、上游耗时与 ctx 取消传播条件项；频率/性能影响未测。本候选不改 Redis 锁实现。
2. Store/Complete：M8 Store 在 L2 Set 或 L1 promotion 失败时增加 storeErrors，JoinHandle.Complete 捕获同一 Store 错误后再次增加 storeErrors；同一次错误可能双计。成功 stores 并非这里的双计对象。与回放守卫无必需因果关系，本次不修。

## 已做静态验证与回滚

`python prepare_delivery.py` 已通过父 archive/map、范围/无删除、Go 词法括号（非语法/类型检查）、便携路径、关键调用点、候选 ZIP 逐字节读回，以及独立 git 正向/回滚逐字节回环；详见 STATIC-RESULT.json。Windows 全局 autocrlf 会改变应用后字节，因此交付使用显式关闭转换的命令：

```powershell
git -c core.autocrlf=false -c core.safecrlf=false apply changes.patch
git -c core.autocrlf=false -c core.safecrlf=false apply rollback.patch
```

仅在匹配前/后 SHA 的隔离副本应用；回滚对本补丁新增的 3 文件执行补丁内的删除，并恢复 6 个修改文件。已在私有 patch-roundtrip 目录实际核对 9/9 正向及 6/6 回滚字节。失败的首次 autocrlf 回环原样保留为 patch-roundtrip-01，随后显式关闭转换的回环通过；未借此改写父包或运行 Go。

## 下一步

唯一必要决策是 `WINDOW-REQUEST-01.md` 的新 Go 票：300 秒、2 核、RSS/磁盘各 1536 MiB、仅两包定向普通测试和临时 loopback fixture。含确切工具链 SHA、测试 regex、日志/停机/真实归还要求及可复制提示词。票未签，不占窗口，不启动编译或服务。

公开阶段漏斗和 888 cache/memo 最小矩阵由组长在 `cache-lead/PUBLIC-FUNNEL-01.json`、`cache-lead/CACHE-MEMO-MATRIX-01.json` 统一维护，本线不重复整理、不将旧 v7 开发结果归入此候选。组长审核并申请新票后再做运行验证；本候选不擅自合并。
