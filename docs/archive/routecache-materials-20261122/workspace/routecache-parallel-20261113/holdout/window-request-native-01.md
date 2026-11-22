# Native v7 generalization correctness window

REQUESTED，尚未获窗口；RELEASED 或 ETA 不授权启动。

已离线完成 native/plan-v1/：继承 control-profiles-v7/FROZEN.json 中已冻结 G0 / guard-only，生产源码 ZIP 3abed1fb949873c15c65d8723bb68ab4a32b4589538a53fee2d79bfc4706f8f3、同一网关二进制 a5fe0bc09ae6a2456d6fb9dba8425e332b7c4288ae23e7ad925d154e80c5673b；完整有效 seed/readonly 配置、隔离差异和候选绑定已保存。没有等待“最优参数”这一额外前提：本批仅测这两个原已冻结设置，不采用新配置、不响应本轮反馈改源码。

申请一个预计12–15分钟的串行 C1 正确性窗口；15分钟请求发起预算到期即停止继续请求，保留已完成日志并正常清场，实际进程关闭前不按ETA释放窗口。真实 BGE/Reranker CPU4/4、Qdrant、v7 Gateway，两个独立空库，各60种子+576只读查询。不是发压或正式性能验收。闭集准确 origin 固定400ms工作；原 text-independent cyclic judge 原字节继承，绝不接收GT/映射/题号作为决策输入。

私有端口：48090 / 48111 / 48115 / 48181 / 48182 / 48333 / 48334。只在本线 native/runs/ 保存数据库、日志和临时文件；不读取或改写原数据库。依赖文件在首个请求前 SHA 绑定；两臂使用同一组BGE进程。每臂正常排空种子网关后重启 read_only=true，零队列8秒停止门、查询零写入/晋升、终测前后向量库内容一致、origin/judge完整审计均需核验。

准备检查：四项离线契约检查 PASS（完整配置仅guard/集合不同、种子到终测仅readonly不同、命名空间/端口隔离、继承judge字节及驱动AST）。原十项输入/GT/分类器检查及源码短测原件不改变。

完整入口（本命令不构成授权）：

python -B native_run.py --window <实际grant.json> --run native-v7-01
python -B native_evaluate.py --run native-v7-01 --publish

请缓存窗口负责人在既有排期中明确交接本批，grant字段为 state=GRANTED、request=holdout-native-v1、granted_by_thread、recipient/run、真实清场凭据。路由/其他专线已拥有的批次优先，未获本批窗口前本线不启动任何原生服务或请求。
