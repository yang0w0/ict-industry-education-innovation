# RouteCache中断恢复实际结果：尚未完成

本组正式结果为 **FAIL**。候选仍为 **NOT_ACCEPTED**；diag01、六个C32臂及两个C64臂全部 **NOT_RUN**，未提交或推送最终版本。

已复用966项身份一致的工程源码及原构建、普通单测、核心race、干净副本和B24回退证据；没有重跑旧工程套件。原四项批准、r2 seal、历史失败和WIP保留。

原批准→同范围deadline修复→新seal→九份静态PREP模板的派生绑定已通过。新seal为`b26575942828b9ee2214829c00330885fcfdfc20be302ef82e942f42e4a2e192`。

普通token实测可创建受限挂起子进程，未Resume，随后已终止并核退出。无需新增管理员代理；这不代替真实卷ACL、Job和worker验收。

新鲜完整库存22,927,491,520＋增长预留3,990,953,984＝26,918,445,504字节，小于本组26GiB门27,917,287,424。31个RAM样本跨度30.0226623秒，最低19,862,609,920字节。该GO只用于本次已失败的启动，不能复用。

实际先完成2787秒转拨和provision230秒收费。唯一RunAs未返回：180秒工作截止耗尽，到220秒仍没有HANDLE/PID/exit，普通supervisor随后exit=1；财务阶段及会话均关闭FAIL。230秒费用保留，无退款、重试、替补臂或后续收费。

当前未观察到本组helper、执行/卷目录或provision journal；迟到RunAs仍为 **UNKNOWN**，不能声称UAC取消、管理员子进程已退出或全部运行资源已闭合。详见独立闭合审计（原始记录路径 `FAILED-GROUP-CLOSURE.json`）。

已在独立可用副本`bootstrap_host_runas_fixed.py`修复线程COM初始化/释放及SEE_MASK_NOASYNC，2项fake（6个子情形）通过，未再次实际RunAs。遗漏NOASYNC违反无消息循环线程的调用要求；这尚不能证明本次挂起的因果。[Microsoft调用契约](https://learn.microsoft.com/en-us/windows/win32/api/shellapi/ns-shellapi-shellexecuteinfoa)。修复未覆盖失败封存或历史批准。

| 实际账本 | 秒 |
|---|---:|
| 已消费 | 65142 |
| 未预留 | 8405 |
| 保护 | 11853 |
| C64预留 | 1000 |
| 活跃预留 | 0 |

账本SHA256：`9fad0439257151b47b575c62916035926a0db80c1520d92b8961785393231ff9`。旧113304字节前缀不变，新增五事件唯一且逐行哈希链完整。

| 阶段 | 结果 |
|---|---|
| provision | FAIL：RunAs未返回 |
| diag01 | NOT_RUN |
| c32-p1-d | NOT_RUN |
| c32-p1-g | NOT_RUN |
| c32-p2-g | NOT_RUN |
| c32-p2-d | NOT_RUN |
| c32-p3-d | NOT_RUN |
| c32-p3-g | NOT_RUN |
| c64-d | NOT_RUN |
| c64-g | NOT_RUN |

全部TTFT/TPOT分位、RPS、吞吐、请求分母、HIT/MISS、节点、等待、回源和运行资源均未测，未填零或移植历史成绩；逐项null见机器可读结果（原始记录路径 `FINAL-RECOVERY-RESULT.json`）。TPOT若后续测量仍须注明ms/Mock工作单位和HIT零值。L2为memory，未证明真实Redis互操作；Mock不代表真实模型验收。

两个远端在本轮只读核对时仍为[yang/noooow 56ab0049](https://github.com/yang0w0/ict-industry-education-innovation/commit/56ab00493a20b373c959d0f7fc1b95864b3013c5)和[ch15/main bdd0cfca](https://github.com/ch15-55/ai-semantic-cache-gateway/commit/bdd0cfcab1bf21fbc3c89c19c11091b32f431aa9)。必需验收未通过，因此没有发布最终默认版本。

原组已终态关闭，现入口禁止重启。若以后另行准备一次新组，至少还缺230秒；这是预算核算，尚无新授权或可执行重启入口，不是现在的批准请求。[重启边界与精确缺口](RESTART-BOUNDARY.md)；可复制的下一步准备提示词（原始记录路径 `NEXT-STEP.txt`）。原四项不重问；任何增量决定必须等实现、差分和离线结果可审阅后再提出。

停止依据是冻结失败规则及尚未排除的迟到启动，不是重新请求原有权限。项目尚未完成。
