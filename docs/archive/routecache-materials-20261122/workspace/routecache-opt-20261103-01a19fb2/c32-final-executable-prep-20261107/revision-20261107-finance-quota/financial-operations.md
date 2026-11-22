# 本组唯一财务入口及控制器交接

本轮仅开发、验证和审阅。真实`workspace/routecache-opt-20261103-01a19fb2\load-ledger.jsonl`未写；没有实际授权记录。APPROVED字符串、模板布尔值、测试授权及本说明都不授予权限。

入口为`executor/financial_provider.py`，串行host通过同进程`FinancialProvider.from_packet(...).ensure_phase(item)`同步调用。它不实现卷、HTTP、服务、压测或通用任务调度。

## 实际授权与绑定

实际使用前，用户须明确决定DECISIONS中的四项。操作人员据真实回复保存不可变授权record，保留原回复文本、origin=explicit_user_message、is_template=false、test_only=false；record绑定本组nonce、r2包seal SHA、原账本SHA、预算计划SHA、provider源码SHA、18卷计划SHA及本组quota提案SHA。phase_fees固定provision230、diag605、六个C321300、两个C64500；initial_balances固定64912/5848/14640/1000，active_reserved=0。

批准记录的实际SHA还必须通过独立CLI参数`--approved-user-decision-sha256`传入，不能从模板自动采用。财务CLI还须`--execute-authorized`，host则须`--execute`。缺回复、缺带外SHA、错session/package/账本/代码/计划或test_only记录均先拒绝。该参数由收到真实用户回复的操作人员提供；程序不能仅凭文件自称origin就证明真实用户已发言。

本轮生成的`UNAPPROVED-user-reply-record.json`为is_template=true且无回复，不能用于真实写入。r1的审批或身份不能移植给r2。

## 明确的调用顺序

1. 批准及完整组资源准入成立后，唯一finance入口为provision一次性转拨2787，按原预算预留/计费230；不得在没有准入时先建盘。CLI `prepare-provision`仅产生财务事实，不执行管理员卷操作。
2. 使用现有精确provision helper完成18卷，保存权威manifest；CLI `complete-provision --outcome PASS --evidence <实际权威manifest>`将provision持久关闭。失败则FAIL，费用保留。未paid及closed PASS时host拒绝进入九阶段。
3. host循环到当前phase时同步调用ensure_phase。provider先持有兼容`dispatch.global.lock`第0字节互斥，再依序提交GROUP_RESERVED、LOAD_CHARGED_BEFORE_ACTIVATION，随后原子发布该phase report/host-resource内的ledger-snapshot.jsonl及precharge-input.json，最后才返回准确path/SHA。
4. host等待此调用完成，再读已发布proof，核snapshot与当前canonical ledger、实际唯一转拨行和当前付款行。校验成功才开始本阶段45秒并行准入及后续工作。没有后台“以后生成”的race，没有提前读取不存在文件，也不预扣其余阶段。
5. 当前phase实际结束后，host同步complete_phase持久写GROUP_RESERVATION_CLOSED。PASS才允许下一phase；FAIL/INTERRUPTED不再新增阶段。end_session之后finally调用close_session，只释放active_reserved中未消费部分；已经LOAD_CHARGED的费用不退，不倒转保护转拨。

同一财务代码使用相同phase/path匹配reserve与close，兼容旧记录键，并额外绑定phase_id/session_nonce/reservation_id。旧reader不认识保护转拨，不能再拿旧常量余额作新组判定；本组余额由新provider完整重放并校验总和86400。

兼容dispatch锁在host实际运行期持续持有，直至end_session和finance close完成；占用则拒绝，不停止其他任务。factory和默认dry-run不取得锁、不修改账本。provision独立管理员步骤只使用已冻结入口，不在finance中另造卷框架或启动业务。

审阅命令（默认只读，输出不表示授权）：

```powershell
<python.exe> -B executor/financial_provider.py inspect --packet runs/final-session-review-r2/finance-packet-review.json
```

仅在已获真实批准及准入后使用：

```powershell
<python.exe> -B executor/financial_provider.py prepare-provision --packet <实际绑定packet.json> --approved-user-decision-sha256 <真实回复record的SHA> --execute-authorized
<python.exe> -B executor/financial_provider.py complete-provision --packet <同组实际packet.json> --approved-user-decision-sha256 <同SHA> --execute-authorized --outcome PASS --evidence local-input/provision-manifest.json
<ordinary-python.exe> -B executor/host_controller.py <四份实际文件及其SHA参数> --approved-user-decision-sha256 <同SHA> --execute
```

实际packet的financial_provider固定ledger_path为上述真实账本，state_root为`workspace/routecache-opt-20261103-01a19fb2\c32-final-control-20261107\finance-a867a926cc5e5d5f98c62edee6f4c205`；普通host输出为该control父目录下`host-control-a867a926cc5e5d5f98c62edee6f4c205`。这两个普通自有目录位于原证据根库存内，计原8MiB子门；不提前创建须全新的backing execution_root，也不要求普通host向BA只读backing父根写入。C:挂载范围、18卷计划及管理员白名单不变，finance不授予额外系统权限。

## 提交、中断与恢复

每个财务事件有确定event_id及previous_ledger_sha256，并先保存不可变intent。新账本是完整旧字节前缀加一条新事件：写同目录独占shadow、flush/fsync、核旧SHA未变后atomic replace。canonical不会接收一条写到一半的JSON行；已有未知尾、外来事件、旧快照或并发改动拒绝而不截断。

替换前中断保留原canonical及shadow；再次处理同一intent能识别未提交。替换后回复前中断，canonical中的event_id已证明提交，不再转拨/收费。半成品shadow和receipt移入带内容SHA的interrupted文件保留，完整凭据只在全写并fsync后发布。既有receipt与新事实冲突时拒绝，不覆盖旧结果。

recover只识别财务事实，不授权业务重跑。已发布/已收费的阶段换了activation_owner时，新的controller不能再次激活；只能记录中断、关闭和释放未消费纸面预留。真实失败费用、旧FAIL/partial、raw字节及恢复链均保留。财务恢复不是增加替补臂或性能重试。

## 预算、容量与证据边界

当前真实余额仍为charged64912、unreserved5848、protected14640、C641000。拟转拨后unreserved8635/protected11853；全部230+605+7800+1000消费后charged74547、unreserved0、C640。没有新增费用或失败退款。

finance状态、intent、临时shadow及账本新增字节合计最多376832字节；普通host控制3276800、探针16384，加authority4718592共8388608字节，仍是原finish64MiB内子门。原112MiB审计包络包含本次源码、r1保全、测试和修订材料，未额外新增。phase snapshot/proof在各自固定report容器，不在卷外再复制九份全账本。

仅本组明确批准26GiB时，条件policy分支才允许27917287424；当前有效门仍25769803776。原32GiB hard、宿主磁盘余量、单臂、内存13.5/12/7.5GiB及业务/性能规则不变。成功临时账本测试不证明真实Windows卷、权限、容量、运行退出或性能通过。
