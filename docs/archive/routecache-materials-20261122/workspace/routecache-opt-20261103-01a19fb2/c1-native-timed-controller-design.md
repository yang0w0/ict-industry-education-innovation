# C1 原生600秒控制器最小设计

仅设计，未实现运行入口、未准入或预扣。新薄控制器复用现stack、bounded capture、inventory、observerv2、gatev2和关闭函数；不修改冻结旧模块全局、Go、venv、AIPerf发压或统计。

固定C1/workers1/processors4；原生duration600、grace120、cap6000、request120、NOTICE，D/O串行且各用独立缓存与同四预置。每臂outer900+10预扣910。初始矩阵仅exploratory，不能直接计正式。

先从现65536唯一语料冻结独立矩阵manifest、固定seed无放回NEW事实/顺序、REPEAT自然改写关系和严格交替母序列。冻结长度分布、参数、原ID到新ordinal映射、意图/text hash、文件SHA；两臂同源。cap6000保证原生不能发超过有限池，提前触cap无效，不循环NEW。此设计没有生成新输入。

分母来自原生全量计数。NOTICE sending-complete的sent为登记issued credits，源代码先增计数再调用router，不等同独立HTTPstart。complete的completed包含非cancel错误返回，errors是其子集，cancel另计；不能拿successful request_count代替分母。已离线验证真实nativecounter“发3/完成2/其中错1/取消1”和官方NOTICE formatter。

每臂有效等式：0<sent<6000，completed=sent、cancel/errors=0；native completed_request_count、全raw、全scalar/trace UUID和sidecar UUID均等于sent。单轮单turn无DAG/virtual输入要求metadata.session_num唯一0..sent−1，逐项对应新master和clientUUID/start_perf；否则保留缺口判无效。先证明全人群，再核全部HTTP状态、SSE、usage、输出及Gateway头/访问日志。无效窗仍报告全部native和record差异，不能删除失败来强行等式成立。

phase600证据使用原生配置、count未触cap、无其他stop、非cancel完整结束和同scope NOTICE事件及源码perf时钟。直接phase时点可得则保存；原benchmark_duration或末响应可能含drain，不能替代600秒。实际issued/completed NEW/REPEAT数量及偏差全部保留，不先宣偏差≤1，不补发或删奇尾。首末creditissued/HTTPstart/末正文/readmarker/总墙时分列，时钟残差保留符号。

本地原生全部PID/create_time及observer writer闭包后，quiescent/sourcefreeze成立，再调用gatev2。closure解析的registry SHA必须与gate同源SHA相等。期望UUID/start来自native全issued映射及原raw，不由sidecar自列。marker是SSE-loop后、HTTP asyncwith退出前，Γ/实际占用沿用该scope；完整HTTPreturn继续未知。0<markerpeak<=1，报告mean和持续情况，不要求peak等于配置。

资源forecast重新包含新顺序输入、NOTICE日志、完整两臂DB/raw/trace/snapshots/33MiB每臂sidecar及原audit112/finish64，不机械挪旧8192预测。C1最坏单PID6000在8192内；C4起新容量独审。任何资源/计时/错误/close/source/coverage失败均无效，保留原证据和预扣，不自动延长或重跑。完成两臂后才做完整配对报告，报告全部实际数量、输入构成、TTFT分位、全量TPOT算术均值、NEW窗口、Mock交付与新生成、错误和资源。

实现前离线fixtures覆盖变量人群、missing/duplicate/cap/odd-tail、原生错误取消计数、缺NOTICE、源/closure/registry/marker缺口与资源预扣；整体独审和root fresh准入后才能运行。
