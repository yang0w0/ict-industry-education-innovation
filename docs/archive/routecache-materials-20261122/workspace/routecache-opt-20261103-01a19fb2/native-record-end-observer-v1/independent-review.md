# 原生记录结束观察器独立复核

离线插件复核通过。14项独立测试全部通过，实际官方registry与真实AIPerf模型验证原记录、metric及native raw序列化字节不变；真实五PID并发仅生成四个独立writer，第五令registry永久invalid。None/0、UUID缺失/冲突、取消、三类cap、IO/fsync、构造失败close、旧文件及真实junction均覆盖。历史decorator加载失败、旧源码与日志保留。

仅复制native consumer/parser结束marker。它仍处于response/session asyncwith内，不声称connector释放、OS EOF、HTTP调用返回或credit返回。联合界可使用同scope的read-marker区间、Gamma及并发，但完整HTTP-return Gamma仍null。

原生本地finalize会记录但吞掉插件失败，已执行原方法验证。因此独立controller强制status/registry/完整UUID/资源与SSE门不可省略，native退出0不能证明sidecar完整。33MiB/role、66MiB/pair增量不能扣除原预留；该8192方案不能直接沿用到65536或正式窗口。观察器在已有请求时间戳之后执行，但CPU/同步IO/背压开销仍须实测。

未连接采集器、未发压、未改owner包/原生/venv/io_shim/账本。来源与完整SHA见independent-review.json。
