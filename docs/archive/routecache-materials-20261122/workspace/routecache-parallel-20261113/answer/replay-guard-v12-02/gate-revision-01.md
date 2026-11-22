# 签前门禁修订

发现：原02执行器仍以PACKAGE-01路径核对新票组包SHA，会误拒新02包；原peer循环也把自有GRANTED无差别当作必须RELEASED。

修订：原字节已在history/pre-gate-revision-01封存。新增只读ticket_preflight.py；实际stage_package_path/hash由未来协调票签入，限定独立cache-lead包，核SHA并解析source/map/receipt、GO请求与runner绑定。未写未来stage SHA进请求或组包，避免自引用。执行器先核helper的receipt摘要再导入。

租约：GO请求固定完整相关清单；外部peer必须当前RELEASED，自有GRANTED由票单独列明并匹配owner/run。未列、额外无关、旧run、错owner和活跃外部均拒绝。路由账本由早先ACTIVE转为RELEASED；快照不构成许可，仍等协调核查真实归还及新票，未启动控制器或Go。

验证：20个纯Python绑定正反控通过，涵盖正确新包、自有GRANTED、全外部释放、旧父包、不同source/map/receipt/request/runner/helper、错误包路径/SHA、命令差异、活跃及被省略peer、错owner/旧run。原始逐例JSON与stdout在gate-validation。三份Python AST通过；不启动子进程、不访问网络，不代表Go或资源运行验收。

保持：891源码/5交付SHA、与01只改测试一文件的关系、两条regex、7文件gofmt、300秒/2核/1536MiB RSS和磁盘/16MiB日志及临时loopback scope全部不变。01失败和归还证据未改。新stage包由组长随后生成，再由协调票签真实path/hash。
