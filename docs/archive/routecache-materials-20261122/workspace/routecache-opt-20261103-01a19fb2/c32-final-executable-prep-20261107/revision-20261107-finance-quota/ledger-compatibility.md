# 真实账本兼容性与r1→r2身份链

本次仅只读核对拥有源，未编写writer、未写真实ledger、未调用服务/卷/token API、未重跑旧组测试。以下新事件字段是新入口必须明确的兼容契约，不是已有执行授权。

## 当前事实

`../load-ledger.jsonl`（相对prep根的父目录）实际为235行、113304字节，以换行结尾；SHA256为`f35d5cee7f360e89887fcd2d9473e3bd2d2c35de448073cf66b36a706da60f83`。最后一行SHA256为`f3f614b7ba1f2a32753cdc8c185943cc87ced64930974556c5abfc6b900da80d`。

| 项目 | 读到的值 |
|---|---:|
| seed继承收费 | 22402秒 |
| 113条`LOAD_CHARGED_BEFORE_ACTIVATION`之和 | 42510秒 |
| 总收费 | 64912/86400秒 |
| 保护hold | 14640秒 |
| C64用途hold | 1000秒 |
| 未预留 | 5848秒 |
| `GROUP_RESERVED` / `GROUP_RESERVATION_CLOSED` | 5 / 5 |
| 当前未关闭group预留 | 0 |
| 已存在的转拨事件 | 0 |

最后四行（232–235）是`execution_v5_Qdrant_dynamic_single_iv32_20261106`，owner path为证据根下`iv32\d01`，reservation id为`b317bfcbfe2743fcab6cb9f053d68d46`：先预留250、再收费250使累计64912、再记录`PHASE_CLOSED state=failed`，最后关闭预留且`released_reserved_seconds=0`。收费未退款。

旁证是`c32-online-execution-v5-20261106/final/budget-final.json`，其中final ledger身份与以上实际字节完全一致；`budget-reservations-audit.json:6–16`已明确历史legacy未消费预留为0，不应从seed早期的unresolved状态重新制造hold。

## 拥有源规则

- `bench.py:29–45`：使用证据根`dispatch.global.lock`第0字节的`msvcrt.LK_NBLCK`排他锁；`dispatch-owner.json`记录实际PID/create_time/active与closed。新入口不能用另一把互不相识的锁宣称兼容原并发控制。
- `bench.py:55–58`：以UTF-8 append模式追加一个JSON对象和换行，自动补`at_utc`，`ensure_ascii=True`，不改已有行。原函数只flush；`c32-online-execution-v5-20261106/diagnostic.py:324–326`在reserve/charge之后另显式`fsync`，实际启动在其后。新入口应在激活前完成持久化并保留原prefix。
- `bench.py:94–100`与`c32-online-execution-v5-20261106/resource_control.py:25–27`：收费是固定seed22402加所有且仅有`event=LOAD_CHARGED_BEFORE_ACTIVATION`的`charged_seconds`；不能改写seed、用`charged_total_seconds`替代重放，或用负收费退款。
- `resource_control.py:28–34`：未关闭预留按**`(phase,path)`**索引；`GROUP_RESERVED`加入、`GROUP_RESERVATION_CLOSED`移除。`reservation_id`不是旧reader的匹配key，因此关闭时必须保留同一phase/path。
- `c32-online-epochs-execution-20261106/runner/run.py:258–281`：预留前拒绝已有reservation文件、同scope重复reserve/charge和收费序列漂移；reserve记录本身没有`charged_seconds`，不表示已启动。
- 同文件`:291–304`：`close_group`按本group实际收费求`released=max(0,GROUP_SECONDS-amount)`，关闭后remaining=0；已complete/failed/closed_before_activation再次调用不再收费/释放。该释放仅取消未消费的纸面预留，累计收费不下降。历史A1失败后释放3900、已花1300保留，是实际例子。
- 同文件`:342–349`：每臂先检查尚未收费，再追加收费、更新剩余预留，随后才start依赖。`diagnostic.py:337–343`同样用本reservation实际收费计算释放，失败收费保留。

## 新入口的append兼容要求

旧格式的共同字段为`at_utc,event,phase,path`；reserve额外有`reservation_id,reserved_seconds,charged_total_seconds,rule`；charge额外有`charged_seconds,charged_total_seconds`及arm/tier等范围字段；close额外有`released_reserved_seconds,state,charged_total_seconds,rule`。历史少数charge/close未带reservation_id，不能据此漏算旧费用。

新reserve/charge/release应继续保留以上字段，同时增加精确`session_nonce`、唯一operation id、批准与package SHA、ledger前后prefix身份等新入口所需证据。新charge还必须有**`phase_id`**：现`executor/host_controller.py`的`verify_precharge`要求真实收费行同时匹配`phase_id/session_nonce/charged_seconds`，只写旧`phase`会被拒。预留不能偷当付款；每phase只能唯一收费一次，失败全额保留，未来未启动phase只释放未消费预留，不退款已激活phase。

当前没有历史transfer事件格式可直接复用。新入口可追加一个**专门的新转拨事件类型**，但它不能冒用`LOAD_CHARGED_BEFORE_ACTIVATION`或含会被误累加的费用。必须绑定同一session、批准/package SHA、唯一op id以及转拨前后bucket：保护14640→11853，未预留5848→8635，转拨2787，charged仍64912；重放须拒绝同session第二次转拨。转拨只是hold重新分配，不是释放保护后额外赠送预算，也不表示phase已收费。

新state replay必须明确C64的1000来自原用途hold；若新group预留已经包含C64，不能再额外扣同一1000。完整后续9635的费用拆分为provision230、diag605、六C32共7800、两C64共1000。全消费后的charged74547、保护11853，总额86400守恒。仅未消费预留可以release；保护余额不因失败/释放自动回升或重复转拨。

**旧reader不识别转拨。** `resource_control.py:87,97`仍用常量14640/1000计算准入，它不会因读到新事件而得到11853。future实际运行应使用新provider重放的新bucket状态；旧只读历史审计仍可复用，但不能再用其静态保护常量准入新组。不得为适配新规则改写旧脚本、历史账本或失败回执。

## r1保留与r2刷新顺序

当前r1包seal是`runs/final-package-seal.json`，136698字节，SHA256为`649ad3611e1d8643bed49ae2c8a97663b1b268a3b0682ec88de3546417228300`。`revision-20261107-finance-quota/R1-PRESERVATION.json`记录658份seal源文件复制到`prior-r1/`且原字节已核。`prior-r1/runs/final-package-seal.json`实际不存在，因为seal构建排除runs；因此应继续原样保留现r1 seal，r2写**全新**`runs/final-package-seal-r2.json`，或额外明确复制旧seal后再改active指针，不能覆盖r1假称同版本。

`executor/prepare.py:seal`的现有行为适合新文件：拒绝已存在输出；包含prep内源文件及修订保留目录，排除所有runs目录、pycache与输出本身。新finance/quota源码、fixture/失败日志、本文及r1-preservation metadata应先完成，再构建r2 seal。r1旧模板/approval只属于旧SHA，不授权r2；prior-r1用于历史字节审计，不把旧绝对路径模板改写成另一次批准。

按依赖顺序刷新：

1. 新财务provider及测试/receipt、host glue及其定向receipt、实际变更的quota/计划/操作说明，保留各旧版和失败结果。
2. **仅当volume工具源码实际变化时**，刷新`volume/volume-plan.json.tool_sha256`及该完整表digest，再重建`volume/source-index.json`与`volume/offline-validation.json`，旧版先保留。本轮若只加executor财务入口，不必为未变volume工具虚构重验。
3. 实际更改计划/布局文件时，刷新`plans/ACTIVE-PLAN-BINDING.json`、计划receipt及`layout/FREEZE.json`等真实引用；不能只更改README文字后沿用旧hash。
4. 完成源与最终审阅后写新r2 package seal。保持原`INPUT-IDENTITY.json`中的真实ledger/source archive身份；真实ledger仍未变时不重种seed、不重打生产源码zip。
5. 以r2 seal重新运行纯构建器生成**全新输出目录**的9份PREP_ONLY bindings及binding-index：`executor/build_bindings.py`把package_seal、具体files/helper/config/assertion_driver等身份写入每份模板，并由`validate_prepared_template`重算精确相等。
6. `executor/build_session_review.py`从新seal/bindings派生新的review-host-plan/session/index及UNBOUND manifest/UNAPPROVED示例；session的`package_source.files_sha256/digest`与`toolchain_digest`必须来自r2实际字节。它们是seal后的派生runs输出，不应反过来加入同一seal形成环。
7. 新host模板中的finance references、所有deferred proof精确路径、approval.package_sha256、admin session/source table、launcher request SHA及最终dry-review收据都必须绑定r2；保留r1对应输出。PREP_ONLY/NO_GO不能因重新seal而变成APPROVED，实际provision manifest与收费行只能将来获准后真实产生。

本文件没有执行上述刷新/转拨/预留/收费；由相应源码拥有者继续完成。一次只读观察的命令出现过Python `-c`尾部字面`\\n`语法错误，未读写账本；改正后得到本文235行/SHA结果。没有把该工具输入错误当真实财务或运行失败。
