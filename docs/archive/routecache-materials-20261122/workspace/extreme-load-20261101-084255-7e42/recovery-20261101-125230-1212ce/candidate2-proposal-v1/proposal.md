离线探索，未冻结、未准入、未运行测试。非空唯一 ID 集与本地缓存必须完全相等，时间按 Qdrant Unix 秒比较；空集、异常、缺失、额外、过期、变更、取消和本地竞态均回退。读取期间本地缓存变更阻止旧 vector snapshot 覆盖。外部同 ID 向量变化、同秒覆盖、跨副本变动不能由 metadata 检测；保留旧向量可能使投机结果更陈旧或浪费算力。安全性依赖同请求真实 Qdrant 搜索与有序完整批次 ID/Question/Evidence/七围栏比对和最终门控，未完成并发及跨副本验证。回退原scroll仍可能超8MiB；保留原配置。须独立审查、测试、资源及性能验证，采用独立候选身份。
定向测试使用未启动的 httptest.Server 仅提供配置 URL；newStage1TestCache 在调用刷新前将向量存储替换成 fake，测试只调用 fake Load/LoadVectors 与本地缓存方法，不调用 embedding、rerank 或 HTTP；测试未运行。
测试 metadata fixture 将 Session 设为空，模拟真实 Qdrant metadata 投影不返回历史会话。
