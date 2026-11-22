固定Mock源码计数与实际点采样审计；不是新压测或正式成绩。

| 窗口 | 有效全样本 | 60s发压内采样 | wholeI最小/最大/样本均值 | 间隔中位秒 | 末completed=生成+4 |
|---|---|---|---|---|---|
|matrix-001 C32 direct|43|30|31.0/32.0/31.967|1.063|1047.0=1043+4|
|matrix-001 C32 gateway|43|30|31.0/32.0/31.900|1.066|1047.0=1043+4|
|matrix-w8-001 C64 direct|42|31|63.0/64.0/63.935|1.053|1544.0=1540+4|
|matrix-w8-001 C64 gateway|41|30|63.0/64.0/63.733|1.068|1534.0=1530+4|

mock_running确为whole-request在途原子采样，含queue/prefill/decode，直到handler退出defer释放。completed在DONE后但释放前加1；failed包含入场前错误，rejected又同时计failed，取消可能不进三个终态counter。因此多counter非原子读取不能给精确区间到达数/λ。

Native phase时间由原file formatter的LogRecord.created毫秒墙钟呈现，与原tap三原文一一匹配；tap.create_time是进程创建时间，不是事件时间。按同host UTC+08解释，跨进程偏差/墙钟跳变未测。点样本均值不是时间均值，峰值不是连续峰，采样间隙未覆盖；精确在途/逐请求入口释放/到达率仍null。

四个窗口末completed均等于独立全人口生成请求数+四条prime，仅作闭合一致性。原resource文件未改，不把有限cap投影或本采样当目标达标。
固定NEW真实轨迹、全部REPEAT条件置0：matrix-001 C32 整体线性P99=829.843838ms，同轮DnativeP99×0.5=416.222456ms，差413.621382ms。全NEW真实时间均完整保留；线性法复现同轮D/O原生P99<1e-6ms，但未声称官方定义，闭环负载不会自然保持这条NEW轨迹。
固定NEW真实轨迹、全部REPEAT条件置0：matrix-w8-001 C64 整体线性P99=1182.542420ms，同轮DnativeP99×0.5=592.272643ms，差590.269777ms。全NEW真实时间均完整保留；线性法复现同轮D/O原生P99<1e-6ms，但未声称官方定义，闭环负载不会自然保持这条NEW轨迹。
