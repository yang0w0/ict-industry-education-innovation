# 单一管理员协调器与逐phase卸载：预算和操作补充

日期：2026-11-07（Asia/Shanghai）。状态：**离线设计补充，真实执行尚未准入**。早期两卷active版本已原样保留于`plans/revision02/`；经本轮明确授权，当前`plans/provision-plan.json`已修为绑定完整布局的v2，不代表已有真实卷、token、完整收尾或性能通过。

## 整组范围与原草案的具体差异

实际布局由`layout/volume-plan.json`绑定：diag01、六个C32臂、两个C64臂，共9个phase、18块互不复用的fixed VHD，每phase各data/report。容量按逐phase清单，不能解释为18块都取255/31MiB：布局总virtual为3630MiB；按现清单4096字节宿主簇条件向上取整，全部backing的增长门合计为**3806404608字节**，实际创建后的EOF/allocation/FileID仍需验收。

旧active的“two NEW”、单组255/31MiB与256/32MiB全局caps已保留在`plans/revision02/provision-plan.json`。新active逐条列出9phase18卷的role、data/report、virtual MiB/bytes、backing/mount名、EOF、条件宿主allocation和增长门，绑定`layout/volume-plan.json`文件SHA；诊断256/32MiB与formal每phase合计768MiB早停/1GiB硬门分开，均未提高。原两卷文字不能当作18卷已经获得管理员执行许可。时间总额不随此细化增加：一次provision230秒覆盖全部18卷的创建、初始化、格式化、挂载、权限/身份绑定及单一管理员入口建立；180秒工作必须共用一个绝对截止，不是每卷180秒。无法在期限完成即FAIL，不追加一轮创建。

## 时间归属与计费

| 项目 | 原有有限生命周期 | 本补充明确纳入的操作 | 费用秒 |
|---|---|---|---:|
| 全部18卷一次准备 | 180工作＋40整组deferred异常收尾一次＋10计费 | 首次管理员入口、完整包/普通controller身份核验、单一协调器建立/注册及全18卷准备，均在180内；40仅供初始化失败或首次后续中止二选一的全部仍attached owned卷收尾；失败产物保留 | 230 |
| diag01专项 | 10卷绑定＋原Qdrant200＋其他五角色共享启动180＋真实功能/读回120＋共同收尾40＋计费10 | 原共同40同时覆盖业务进程/worker、日志stdio、两bitmap helper真实退出及本phase两卷flush/lock/dismount/detach | 560 |
| C32六臂 | 每臂180启动＋780native＋330完整异常清理＋10计费 | 每臂的业务/native/worker退出及本phase两卷处理归属既有330；其中admin phase_stop使用其内部共同40余额，不在330之后另开40 | 7800 |
| C64两臂 | 每臂180启动＋240native＋30 native关闭/双节点排空＋共同40＋计费10 | 本phase两卷及helper处理必须和业务/worker日志释放一起装进该共同40；不借C32的330或另一次卸载窗口 | 1000 |
| 全计划新增 | 一次provision、一个专项、六C32臂、两C64臂，无自动替换 | 不增加业务HTTP或重跑额度 | **9590** |

管理员协调器跨phase存活的CPU/RSS、控制通道和记录开销应纳入各phase的归属资源观测；没有独立的免费管理员服务窗口。每个phase只卸载自己的两卷；不存在正式运行后再次免费卸载18卷的动作。全部九phase成功后，协调器的结束确认及实际退出也必须在末phase原有期限内收口，不能另重置cleanup时钟。若执行器尚不能实现这些共同截止，结论为NO_GO，不能据预算表宣称退出已获保证。

账本核算不变：起点64912/86400秒，未预留5848，保护14640，C64独立1000。默认方案B需明确转拨保护**2742秒**，使未预留可用8590＝230＋560＋7800；C64仍只用其原1000。全部激活后累计**74502**，保护余额**11898**，其他未预留余额0。74502＋11898＝86400。当前未转拨、未新增预留或计费；失败费用不退款。

## provision原40秒的唯一整组异常收尾

初始一次准备成功后18卷都可能attached。若diag01失败，只卸该phase两卷会遗留16块未用卷。provision原已计费40秒因此明确为一次全组deferred异常收尾额度：初始化失败时立即使用；初始化成功时保留，首次后续中止时使用。两种触发互斥，整计划最多claim一次，不临时再加40秒，不按卷重置截止。

正常每phase自己的两卷仍归该phase原cleanup期限。首次异常后，单一协调器使用provision的剩余一次40秒，按完整18卷manifest核每卷exact identity和实际attached状态，只处理仍attached的owned卷（包含未用16卷），已成功卸载的不重复处理。本异常窗口不得延长失败phase自身deadline、让未退出writer冒充退出或进行真实业务重跑；writer/helper未退出的卷保留FAIL/attached。超过共同40秒同样保留具体未完成清单，不force-detach、不免费补卸。全部九phase成功时18卷均已由各phase卸载，这40秒可未用但不退款；末phase协调器实际退出仍在末phase原期限内。

此机制在预算数学上新增缺口0秒，但实现必须记录唯一claim、触发、绝对截止、全部18卷及剩余attached状态，严格fail closed。尚无真实执行证据，不能仅凭这段安排标记退出或卸载PASS。`budget.json`数字和字节不变，当前适用provision/layout/budget身份见`plans/ACTIVE-PLAN-BINDING.json`。

## phase_stop共同40秒的必要次序

1. 先锁存首错或正常结束原因，记录唯一cleanup截止。业务服务、native及受限worker停止，待各自实际Popen/PID/create-time退出，关闭全部卷内stdout/stderr和继承句柄；等待与错误处置均消耗同一余额。
2. 保留覆盖最后实际API端点的完整受保护样本，向两bitmap helper各发一次停止标记；核真实OS退出码、PID创建身份、在途调用/输出线程状态。finish行不是实际进程退出证明。
3. 只在所有本phase写入者和卷句柄拥有者实际退出后，对该phase的data/report各执行flush、lock、dismount、detach。每个动作及其有界独占helper均接收共同剩余时间，不按操作另给40秒。
4. 保存每项实际结果和原始错误。lock/dismount/detach未完成则保留`FAIL/attached/closure UNKNOWN`及原backing；不得强制跳过busy handle后写成功，也不得另开免费补卸窗口。下一phase不能把失败掩盖为通过。

所有同步OS调用均须置于可由普通控制入口按共享deadline收口的独占helper/协调器边界。超过截止仍未退出时必须保留unexited/attached状态和失败；不能把daemon、Terminate请求、超时返回或API调用已发起当作实际成功。清理失败后的手工恢复若确需另一次授权或资源，应另记未完成条件，不能藏入本次完成记录。

## 现代码核对与预算结论

历史补充形成时的代码快照（不是当前实现验收结论）：`volume/admin_coordinator.py`已从`min(session_deadline,last_api_end_ns+40s)`导出phase_stop截止并传给`stop_helpers`。但该快照的`admin_native.detach_exact(phase)`及`detach.detach_phase`仍在同步flush/lock/unmount/detach路径中，未显式接收同一deadline；其有界执行边界尚需 owning implementation 收口。此处是**执行准入缺口**，不是已经验证的时间保证；本文件不修改实现，也不据此启动真实操作。

在“共同40包含上述全部操作、超期失败且不追加”的预注册规则下，数学上没有遗漏必须独立收费的teardown，因此本补充新增预算缺口为**0秒**，默认转拨仍为2742秒。若实际设计必须在phase结束后另跑独立卸载/提升helper，或重置任一停止时钟，则违反该前提；应先一次性列出其确定生命周期和真实差额再决定，不能先少报并在实跑后补账。

18份backing和失败/附着产物始终保留并计入完整库存；detach不释放文件库存，不删除DB，不覆盖或复用其他phase。原23份归档及恢复映射不受本补充影响。真实卷/token/ACL/停止、资源准入及最终性能仍由实际回执决定，离线文档不补成PASS。
