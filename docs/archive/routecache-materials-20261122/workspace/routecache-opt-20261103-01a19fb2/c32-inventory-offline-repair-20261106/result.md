# 离线验收PASS，按本轮范围收尾

最小补丁仅在独立修订目录，生产storage_inventory_v5.py、live_inventory_retry_v5.py、inventory_binding_v5.py及旧证据保持原SHA。修正collector默认、optional及祖先身份用例的日志预算为正式8MiB；64KiB仅限合成数据单文件。fixture16MiB与整个交付64MiB分别检查，日志、快照、失败回执及两轮材料均计入，未旁路预算。正常身份负例与专门小日志耗尽负例分开，生产错误优先级和稳定身份门未改。

失败取证先保存实际异常类型、reason、attempts、原始last_snapshot、实际序列化长度及SHA、真实写入/读回回执，再断言；无快照则长度/SHA保持未知。日志读取、持久化或测量证据失败触发停止。v3回归及意外正向异常同样覆盖；tearDown失败保留材料。原上一轮19通过、1失败、34未运行以及缺失快照UNKNOWN原样保留，未补造。

开发第1轮65/65 PASS：原54/54与新增11/11均实际执行，耗时9.109秒；第2轮NOT_RUN（无需使用）。全部用例逐项见CASE-RESULTS.md，原始结果及差分见rounds/r01/bundle-result.json、bundle.log、source.patch、sources/。新祖先身份负例取得预期reason，实际last_snapshot为121996字节并经fsync、SHA及长度读回核验。这个新快照属于本轮，不是旧缺失快照的恢复。

开发通过后已冻结FINAL-SOURCE-FREEZE.json，随后只执行一次正式全范围验收。原16行/14唯一根、排除项venv/tiktoken-cache/uv-cache和物理ID去重保留。静态v3参考5.047秒、v5 5.500秒，比较及持久化另计0.141秒。

单波新增/删除/同名替换/UUID→.deleted全部一次成功，无writer重试。第一次扫描6个动态错误、完整logical/allocated/gate均null，原快照留存；第二次取得全范围errors=[]。两次扫描分别6.422/6.281秒，共用最多3次/45秒门；含采集日志和必要结果持久化12.859秒。历史日志90317字节，小于8MiB。

停写后的v5完整扫描5.453秒，独立v3复算4.703秒；全局5字段及每根5字段精确一致，两个对照间无结果写入。全验收过程33.859秒，各段日志/持久化分列，独立验证未冒充重采集耗时。最终已观察logical=22999024595、allocated=22989545048、gate=22999024595字节；它们是对应扫描时点值，不是连续峰值上界或后续ABBA空间准入。

结论：已满足采集器离线前提，可交给下一阶段资源与真实专项准入；本轮不授权启动下一阶段。真实Qdrant专项NOT_RUN，候选性能NOT_EVALUATED，不能宣称生产GO或性能提升；旧绝对非干扰WinError5反例及方法修订边界仍保留。

账本整SHA仍2192753f80ffbe3aa2b049033d92ff562679822cf7b815a9a6476e71d12dca4f，累计64662秒、未预留6098秒；本轮新增计费及预留均0，保护14640秒和C64预留1000秒不动。未归档、启动服务/压测/ABBA、推送部署或操作MC/其他任务；B24保留。

索引：FINAL-AUDIT.json、CASE-RESULTS.md、evidence-index.json。全部旧失败及67项旧交付证据已复核未变。
