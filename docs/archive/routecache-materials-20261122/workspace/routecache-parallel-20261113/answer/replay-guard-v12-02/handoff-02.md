# v12-02 · 历史夹具修正候选，等待新票

01 已失败并归还：缓存19顶层/53叶，46叶通过、7叶失败；API未执行。原票、完整JSON、NEEDS_CLEANUP及后验清理校正均在 ../replay-guard-v12-01/window-01 原样保留。归还SHA a58e398afda74246f5a257761b57f9aae29e80ed23b71b926b2845b22e60abf2；结果 RESULT-01.json SHA 345658db20fae9c814a8e4f19809c64c5bb88124115f351196f28923950169eb。

02相对01仅修改 internal/cache/complete_replay_test.go，其他890文件（含全部生产代码/TTL/guard）字节相同；可独立审阅 fixture-only.patch。相对原888父包仍为6修改+3新增，891文件；完整前后、补丁与回滚见 delivery、review。冻结888、旧候选、旧票均未修改。

- replayEntry补已有StoredAt字段的当前有效时间，不增加新持久化要求。
- 合法/非法历史样本及旧调用兼容样本Set后先直接Get确认命中，避免过期MISS冒充guard拒绝。
- 旧坏答案必须使replayRejected实际增加，随后走安全leader/回源；无错误HIT。
- 独立L1/L2零StoredAt过期对照与活历史拆开，不降低生产TTL或答案判据。

CAUSE-01.json给出源码因果演绎：01遗漏StoredAt，Set按零时间+30秒/30分钟生成公元1年期限，Get在2026年先删除，guard尚未触达。旧日志与该解释一致；日志没有记录该期限，因此新鲜Get与过期对照的运行因果验证仍为NOT_RUN，不能把演绎当作新实测。

新执行器仅准备必要的参数化新票校验、显式UTF8及6/7/8消息/PID重用记录修正；按进程实例记录，未知创建身份写UNKNOWN。采样RSS只报观测，Job硬限制/归属/终态与实际清场另记；没有重写旧资源证据。执行器仅Python AST静态检查，未启动Go/gofmt/fixture。

| 交付 | SHA256 |
| --- | --- |
| delivery/changes.patch | 231e360b3aba4464b75cb15b78f2a72684aff549a6f678c860c9a7ae226163c9 |
| delivery/FILES-SHA256.json | 22b43cc257cc39c14a9785208b31b004f1df2e03e2ab2f6a5cab4bde2a222528 |
| delivery/PATCH-MANIFEST.json | 3589bc7746a23e2ef9ad1e0942925ea5b582728667dfc0b6d15fb157c86876be |
| delivery/rollback.patch | 054459d1d55f72e838810e99e074a4038f5ae0022bf5228c506748b4d5152ab2 |
| delivery/source.zip | 2ad1e77f4defb4d18b8f7365885acf3c5ae457fb45b1d826d0bbbdfef17709d0 |
| fixture-only.patch | 4a651cb9dc01883228fd93395c16dafda0408282070b8a5d81bb726c6902130f |

静态：父包888/map逐项、891 ZIP读回、范围/便携路径/词法括号、独立Git正向9/9和回滚6/6字节回环通过；Go语法/类型/运行尚未在02验证。新用例计划10顶层/54叶（M8新增过期对照2叶），最终分母以新Go JSON为准。

统一依据网关优化审查-最终888.md：03优先；04公开漏斗由组长收口。25 Reset前精确请求晚写回、26有效空白保真仍未解决/未验证，模型版本检查和当前KeyInput绑定不能替代这些后续项；双计数仍仅旁注。没有真实Redis/模型/性能/独立留出结论。

下一步只审核并合并 WINDOW-REQUEST-02.md / GO-REQUEST-02.json 的新300秒短票：沿用两条精确普通测试，2核，RSS/磁盘各1536MiB，临时127.0.0.1:0；旧票不可再用。票未签，当前不占窗口。首失败停，不扩scope，不重跑。

签前门禁已独立修订，详见 GATE-REVISION-01.md：签票实际stage path/hash+解析绑定，完整相关租约清单、外部RELEASED/自有GRANTED分验；20个纯Python正反控通过。旧02执行器/申请/receipt/bundle原字节已封存，产品891/regex/scope不变。路由账本由早先ACTIVE转为RELEASED，协调仍需核查真实归还；尚未获02票，不运行Go/gofmt/HTTP fixture。
