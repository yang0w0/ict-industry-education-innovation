# 最小路线判定：CONTRACT_CONFLICT / BLOCKED

必要子目录枚举本身仍阻碍合法祖先UUID目录轮转。路线立即STOP，条件步骤2为NOT_RUN；不写v5、不扩实验、不做全库存或性能优化。

已冻结5个case，每个不同私有目录、writer仅一次os.rename，无重试或延迟重试。前3个对照先运行，决定性child-directory枚举case最后运行；结果如下。

| case | 观察方持有对象 | writer结果 | 原WinError |
| --- | --- | --- | --- |
| 01-nohandle | 无handle | 成功 | None |
| 02-target-self-enum | target_directory_enumeration_control | 成功 | None |
| 03-parent-root-enum | parent_directory_enumeration_control | 成功 | None |
| 04-child-file | ordinary_file_metadata | 失败 | 5 |
| 05-child-directory-enum | necessary_child_directory_enumeration | 失败 | 5 |

核心case在持有前取得volume/target身份见证并关闭其余helper handles。随后仅保持一个share7 child-directory枚举handle，真实调用GetFileInformationByHandleEx 20/19并读到FileID128/EOF/AllocationSize同record；writer期间普通file handles为0。没有用普通file metadata反例替代必要目录枚举反例。

实际enum返回1个record；API调用记录：`[{'info_class': 20, 'success': True, 'winerror': 0}, {'info_class': 19, 'success': False, 'winerror': 18}]`。

| 关键事件 | sequence | monotonic_ns | PID | native TID |
| --- | ---: | ---: | ---: | ---: |
| held | 4 | 322698407602800 | 23124 | 25132 |
| writer_start | 5 | 322698407900200 | 23124 | 65428 |
| attempt_done | 6 | 322698408478400 | 23124 | 65428 |
| close | 7 | 322698408536400 | 23124 | 25132 |
| closed | 8 | 322698408598300 | 23124 | 25132 |

WinError5原结果：`PermissionError(13, '拒绝访问。')`。attempt_done先于close，原始尝试在handle仍持有时完成并失败；未先关闭再补一次writer尝试。全部fixtures原样保留，target前后FileID一致。

无handle、目标目录自身enum、parent-root enum成功是对照，不推翻必要child-directory enum的失败。普通child-file句柄Win5仅复现旧现象。此结果没有证明任何新采集路线可用。

原始执行命令（各prepare/execute只调用一次；现目录有exclusive marker，会拒绝重复运行）：

```powershell
python -B 'workspace/routecache-opt-20261103-01a19fb2\c32-inventory-route-feasibility-20261106\probe_minimal02.py' prepare
python -B 'workspace/routecache-opt-20261103-01a19fb2\c32-inventory-route-feasibility-20261106\probe_minimal02.py' execute
```

首轮probe_minimal.py在writer创建前因event日志参数kind名称冲突退出，writer尝试0；原source/PREREGISTRATION/probe-result及fixture保留。harness-repair02.json说明仅修logger参数名和新02输出路径；02仍是同5个固定case，没有挑选OS结果。首轮harness失败不是OS反例。

机制/契约决定点：若继续要求普通Win32必要枚举同时满足严格零writer可观察失败，本反例已构成冲突；必须另行明确观察机制或writer契约的选择。当前授权不支持放宽身份/reparse保护、暂停writer、改权限/系统环境或扩展到volume/MFT机制。

Qdrant/GW/AIPerf/ABBA及formal步骤2全部NOT_RUN；无归档、源删除、服务启动、账本写入、新计费或新预留。账本整份SHA前后相同。原始events和对象/record事实见probe-result02.json；新suite总量最近记录144719 B，远低于预注册1MiB。
