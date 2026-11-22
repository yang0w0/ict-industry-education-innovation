# 单Mock D16/D24：首O前独立复核

建议并确认冻结 **24 RPS、单Mock、server capacity200、client128、600s14400条**；16 RPS保留为低负载参考。未有O数据，没有路由优化或收益声明。两档均64暖源后正式独立回放，原始组不改。

| 实际正式观测 | D16 | D24 |
| --- | ---: | ---: |
| 完整成功 | 960/960 | 1440/1440 |
| 首正文TTFT P99 ms | 235.1973 | 1181.5033 |
| NEW窗口TPOT P99 ms/workunit | 11.956148684210525 | 29.503113924050634 |
| 同请求Mock decode wall/N P50/P99 ms | 11.9682/13.7175 | 32.3554/32.5662 |
| header queue wall P50/P99 ms | 0.000/0.000 | 800.316/800.873 |
| header prefill wall P99 ms | 120.868 | 120.884 |
| model queue_rule>0 / =800ms | 3/0 | 1418/1350 |
| decode wall/N≥31.2ms近封顶代理比例 | 0.00% | 93.26% |
| 派发迟到P99/max ms | 0.8806/1.0839 | 0.8654/1.1791 |
| client生命周期并发代理max/时间均值 | 17/11.31 | 69/57.01 |

24档1440条中1350条model queue_rule达到800ms上限。raw header与mock_decode_v1分别保留同请求queue/prefill及完整decode墙钟/N；客户端正文窗口仍用N−1，未相减不同总体P99。5s到达请求分组表见机器回执，它不是事件时刻的压力gauge。

缺测：只有启动前/admin/status与宿主/进程资源采样，没有持续Mock inflight/waiting序列。因此**准确4x封顶时间比例保持null**；93.26%只是decode wall/N≥31.2ms的请求比例，含定时开销，不能冒充精确模型封顶。client grant→terminal并发也含prep/解析/证据，不能当Mock精确inflight或GPU利用率。

D16所有raw均单user消息、无前缀复用；保留base120、最低8ms/单位、首正文8单位、50%真实NEW时，理想每NEW首正文下界184ms。相对本次D16P99的乐观降幅最多21.7678%，是这组条件下的界限。若输入/前缀/参数变化须重算，不能推广到别的协议。

D24是独立D标定得到的稳定高压/队列上限工况，并非四节点分流收益；其高压允许测试缓存减少回源工作的潜在影响。真实命中率、NEW输出、O绝对时延和模型/Qdrant资源仍未知，不由此宣称50/30。源/难例/semantic_unique定义与所有参数须首O前冻结。

下一正式协议保持20..80实际工作单位、max_tokens512、base120/tpot8、queue与batch曲线、每轮各面相同预注册seed和metadata开关。容量200/client128无已观测限制理由，不变更。600s三轮交替是后续真实验收，60s校准不替代。

原plan.phase_policy的prose残留warmup8/formal24/I1..32；显式counts64+960/1440、trace/CSV/control/raw为实际事实。旧文不改，后续新plan须纠正文字。补证按各phase的(queue_wall,prefill_wall,decode_wall,N)完整多重集核对Mock日志与原raw，相符；没有按输出N强行给日志配request ID。

资源：D-only留存约4.7/6.8MB/60s；不是O数据库/模型内存上界。保持新批次动作预算、64MiB收尾、宿主地板，包含全部观察开销。详见D-sensitivity-review.json及d-sensitivity-phasecheck.json。
