# DG22两臂独立事件核对

主ET=两节点TTFT及effective TPOT均有效、来源request_path_ewma、数值有限；E与ETL为敏感性口径。common负载仅用原score字段effective_inflight。native分母1541/1562与原tail16/16不变，初始化排除。

|臂|ET可评估|事件 a>0,b=0,final=a|事件后端queue样本|事件原tail成员|记录guard改选|score与guard pre不同 a/b|
|---|---:|---:|---:|---:|---:|---|
|2|1511|0|0（无样本）|0|681|16/9|
|3|1532|0|0（无样本）|0|674|10/5|

E/ET/ETL结果相同：②0/1511、③0/1532；事件queue无样本，不能写成queue=0。所有native score快忙慢闲predicate本身为0，包括guard尚未改选的fit/cal阶段。以同一score predicate比较guard.Original与实际final，事件引入/移除均0；因此不能把此类事件缺席归因于guard。681/674只是本轮上下文记录的原首选→最终选择变化，不是反事实性能增益。

candidate_scores数值在guard之前已形成；selected_by_scheduler/strategy后来描述FINAL。原S1选择只用decode_guard_decision.Original，不从标志或cost argmin猜。score=旧reserved快照+后来逐节点live读，guard另起锁保护采样窗口且projected=live+reserved+1。两者时间/包含本请求口径不同，不混合构造common事件；真实完成可在节点采样间发生，guard也不是全局同时物理状态。源码行和SHA见JSON。

所有记录rejected_candidates=[]，无atomic_reservation_fallback标记；完整tryReserve尝试序列没有独立见证，单列UNKNOWN。只提名②req_1793862377024_540_f8f10af0一条作flags语义代表（不是common事件）：Original=b，final/actual/score-selected=a，实际queue84.705ms，native TTFT346.5167ms。未选b接同请求的结果UNKNOWN。

完整数值、代表上下文与源SHA（原始记录路径 `DG22-INDEPENDENT.json`） · 全量逐请求表（原始记录路径 `requests.csv`）。不改原裁决、账本、冻结源码或runner；无负载与MC操作。
