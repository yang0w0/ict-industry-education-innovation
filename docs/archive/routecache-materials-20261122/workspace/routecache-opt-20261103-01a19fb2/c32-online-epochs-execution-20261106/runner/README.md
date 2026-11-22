# 四臂全网关运行器契约

准备与验证均离线；本目录尚未调用admit/run，未创建性能进程或计费。原P、B正常候选、Mock及453项候选源码身份沿冻结清单；不重跑race。

统一目录为`execution/campaign/a01..a04`，顺序A1/B1/B2/A2，全为G，batch=`batches/c032-gateway`。每个protocol同时提供`kind=G/arm_kind=G/arm_label/configuration/arm_index/data_root/runtime.gateway/runtime.mock`，与reporter一致。normalized配置SHA：A=`a89bdf950543b85c0f7e954acda2fbf4dbabe0506b3c94acbbbc28381becd92a`，B=`99a261122fdd86c6feaa99270ccae317cee97d82e5ed954c723f36967e4074dc`。

保留旧600秒controller的快慢Mock装配、完整缓存、四条真实初始化、原生C32/workers4/processors2/600秒/grace120/cap48000、observer全writer与进程身份、SSE完整性、HIT零回源/MISS真实回源以及snapshot/stop两次实际双节点排空。原13 unique root输入全部保留，增加candidate得到14 unique；继承inventory wrapper自身追加的DG22/B25 alias不删除、不改变物理去重规则。每臂仍做原30秒13.5GiB稳定门、启动原生前12GiB、运行7.5GiB、原磁盘/聚合/单臂门。

B仅在原DG22+P装配结果增加mode/maximum_cells/samples_per_cell三个配置键。A保留原两层固定P配置比较；B绕过的仅这两层**启动后旧固定hash比较**，由新adapter在gateway spawn前验证实际binary argv+SHA、完整实际YAML normalized==冻结A+唯一三字段B差额，并在启动后再核验。其它下层拓扑/缓存/Mock/准入装配代码原样保留；离线测试用实际旧类与真实YAML验证，不使用简化重写的假配置生成器。

observer复制到本suite，只对`rc_native_end_observer/observer.py`做一处字节替换TASK_BASE→本campaign，其余字节和caps/收尾不改；manifest保留源/新SHA与差异证明。native新PID实际加载模块SHA/配置SHA仍由原identity与每UUID全量sidecar gate验证。所有子进程沿用原hidden-console及PID/create_time归属。

## CLI（使用冻结AIPerf venv Python，PYTHONUTF8=1）

- `python runner/run.py prepare`：仅新目录首次装配四protocol与不可变plan；已有prepare拒绝重做。
- `python runner/test_offline.py`：Popen/真实端口bind/网络边界禁止，实际A/B/four-init/Read1Capture初始化契约装配；额外配置篡改、native CLI漂移、预算顺序与自有archive roundtrip测试。只用新建自有临时fixture目录。
- `python runner/run.py freeze`：只允许尚未admission/reservation/dispatch/result时，将准备阶段兼容修订与最终离线验证hash写回plan，旧plan另存`plan-before-freeze-NN.json`；不计费、不启动服务。root preparation-readiness最终绑定此plan和reporter等全部冻结文件。
- `python runner/run.py verify`：核对plan所有launcher/retained依赖SHA、二进制、14 unique roots、四protocol与原生CLI，离线。
- **root最终资源GO后** `python runner/run.py admit`：读取`execution/resource-admission.json`，必须root_admitted=true、scope/当前plan SHA/group2924431086/charged_before61562一致，且root preparation-readiness及全部frozen_artifacts仍一致。在原全局dispatch_guard内创建唯一5200秒group-reservation并写GROUP_RESERVED；该事件没有charged_seconds，不构成双计费，不启动服务。
- `python runner/run.py run 1`，成功后依次2、3、4：只执行指定一个未启动过的arm。每次同一全局锁内先核对组reservation及累计账本61562+(index−1)×1300、前臂完整关闭；再全同规则inventory与原稳定内存/资源门。门通过后先追加1300秒LOAD_CHARGED_BEFORE_ACTIVATION，再启动。失败不自动重试、不得跳臂。
- `python runner/run.py close`：root显式在**verify失败、尚未进入run锁内try/finally**等情况关闭纸面组reservation；只释放未花预留，不撤销任何已计费事件、不启动或终止应用进程。run锁内的资源门/启动/导出/清理失败会自动terminal关闭组reservation并释放真实未花余额。

root会在所有工具/离线检查就绪后，执行授权的16个历史文件归档，再做一次完整库存和30秒稳定资源检查；本运行器不执行这16项历史操作、不替root提前GO。root资源门写的是最终receipt；本目录不会伪造root_admitted。

## 预算和完整失败收尾

单臂1290秒生命周期=180启动+780原生阶段（600发出+120grace+60导出）+330完整异常清理，计费1300秒。组reservation5200秒与charge分开；预计全部成功后累计66762秒。保护14640、C64独立1000保留。实时投影依次2924431086/2321736201/1587462352/853188503字节；active A602694885/B734273849/B734273849/A602694885。192MiB报告预留及原单次归档额外副本已包含，闭合臂不预支未来压缩收益。

原run_arm负责原生子进程异常停止及两节点排空；close_role_stack保留六个服务的原身份、顺序和关闭回执。新`archive_own.py`仅处理四个新closed arm，须六角色关闭及双节点stop前零占用；逐文件LockedFile+SHA往返后替换，恢复映射写`tool-evidence-restore-map.json`。超过原49,152,000字节单source归档临时包络的文件原样保留（不额外制造超预算副本），不丢证据、不拿此当压缩折扣。历史l32fx或任何其它对话路径均被拒。

这些离线fixture的HTTP、log rows和process对象明确是mock；不包装成真实运行证据。真实四初始化内容/SSE/UUID/单次Do、实际加载observer两writer/全部worker/processors、真实原生请求完整性和后台释放仍须每臂原严格全量gate通过。
