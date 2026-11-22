# 本组失败后的重启边界

本文件是只读分析的落盘结果，不创建重启授权、财务事件或新会话。当前正式组已失败并停止；不能从本文件启动下一组。

## 已发生的终态

- session：`a867a926cc5e5d5f98c62edee6f4c205`。
- provision唯一RunAs在原工作180秒及清理220秒内未返回；`process=null`、`exit_code=null`、`launch_pending=true`。不能将未观察到helper PID/卷目录写成已证明未启动，原启动与退出仍有UNKNOWN。
- provision收费230秒保留；`GROUP_RESERVATION_CLOSED=FAIL`，`FINANCE_SESSION_CLOSED=FAIL`。没有收费的九个业务阶段仍为NOT_RUN。
- 本次闭合账本SHA256：`9fad0439257151b47b575c62916035926a0db80c1520d92b8961785393231ff9`。
- 当前余额：累计65142/86400秒；未预留8405秒；保护11853秒；C64预留1000秒；活动预留0。
- 原转拨2787秒已经实际发生，不能再次执行，也不能退还失败230秒。

## 为什么现协议不能再次启动

`financial_provider.py`的`_state`将失败及FINANCE_SESSION_CLOSED设为terminal，`ensure_stage`拒绝terminal或已闭合阶段；其event_id、reservation_id和状态目录绑定原nonce。`provision_supervisor.py`亦拒绝任何已有预留/收费阶段及已存在provision根目录。重新调用不属于幂等财务恢复，将是未经授权的业务重试。

现有grant、派生record及sealed inputs都绑定旧nonce、原始账本前缀和本组9635秒截止。`derived_authorization.py`还强制原授权SHA、原source/config/ledger identity、预算不变、原grant nonce相等。将nonce、ledger或terminal字段改成新值不能形成有效授权；修改旧grant也不允许。

原四项实际批准继续证明原技术和权限范围，不包含失败后的额外provision尝试或额外保护预算。不得重问原四项，也不得把它们写成已经批准了新会话。

## 若未来另行准备一次有限新组

这只是边界核算，尚无可执行、已验收的重启入口；本文件不请求用户批准以后再实现的入口。

一次新组仍为provision230＋diag605＋C32六臂7800＋C64两臂1000＝9635秒；业务顺序、每臂费用及无替补臂规则保持。非C64需要8635秒，当前未预留8405秒，至少缺230秒。若日后明确批准仅新增保护转拨230秒，余额将为未预留8635、保护11623；新组全部消费后的累计为74777秒，未预留及C64预留为0。任何新失败费用继续保留。

必须先准备并离线验证以下有限材料，再形成可审阅的具体增量决定，不能现在声称已获重启授权：

1. 原组失败链、实际账本完整前缀与终态绑定；确认原RunAs/迟到helper不会与新组并存。未解决原启动退出UNKNOWN前，不启动第二套控制器。
2. 一个全新nonce、独立财务/控制/证据目录、新账本起点和实际PID/creation/SID绑定；原nonce及失败记录保留。18卷路径必须重新证明不存在或已按既有权限闭合，不能自动覆盖、删除或借用旧卷。若需要改变卷路径或权限，另有具体范围差异，不能声称已由旧批准覆盖。
3. 新有限预算输入及仅一次provision重启的增量决定记录；新记录链接原四项实际grant、原闭合失败及当前账本，而不重写旧grant。只新增230秒转拨，不重复2787秒。
4. 新封存、精确差分、静态九份PREP模板、session、packet、普通bootstrap与唯一supervisor脚本SHA；真实卷manifest仍只能由实际运行生成。旧工程源码/构建/race/干净副本证据在身份未变时复用。
5. 覆盖新base/nonce/230转拨、旧terminal拒绝、重复收费拒绝、写入中断和完整财务容量的临时账本验证；18卷/16helper/180工作、220清理、230外层及组9635秒保持。新组截止只能来自新组实际provision收费起点，不能刷新旧组截止。
6. 新鲜完整库存、增长预留、30秒RAM及原有业务/性能/资源门，不能复用过去GO。原四项批准及本次失败都不等于新资源准入。

## 当前硬编码依赖

- `INPUT-IDENTITY.json`：原ledger bytes/SHA与64912/5848/14640初始余额；`plans/budget.json`：原base、2787转拨、11853保护及74547累计；新组需要独立准确输入。
- `plans/diagnostic-plan.json`的nonce是`executor/build_bindings.py`生成所有静态模板的nonce源，须为新组重新派生，不能只修改运行manifest。
- `executor/financial_provider.py`：INITIAL、validate_grant、from_packet、_state、_transfer及proof中的原余额、2787、原grant/base均为固定值；需要本次有限新组的精确校验。
- `executor/admit.py`、`executor/resource_policy.py`、`executor/host_controller.py`、`executor/build_session_review.py`及`runs/recovery-20261107/bootstrap_host_derived.py`：仍要求原2787转拨/原session授权链。
- `executor/derived_authorization.py`：原grant、identity全等、预算及nonce不变和文件差分白名单都将拒绝新base/预算/session；任何后续调整必须准确绑定新的真实增量决定及有限差分，不能放宽成通用管理员或任意预算入口。
- `runs/recovery-20261107/assemble_recovery.py`：只会生成本次旧grant派生材料，不能原样用于新组。provision及管理员helper现有9635组截止、180/220/230控制无需因此放宽。

## 发布状态

此前只读`git ls-remote`已确认两个远端仍为：

- yang0w0/ict-industry-education-innovation，noooow：`56ab00493a20b373c959d0f7fc1b95864b3013c5`。
- ch15-55/ai-semantic-cache-gateway，main：`bdd0cfcab1bf21fbc3c89c19c11091b32f431aa9`。

未提交或推送最终版本。当前工程候选仍NOT_ACCEPTED，正式性能NOT_RUN，项目尚未完成。
