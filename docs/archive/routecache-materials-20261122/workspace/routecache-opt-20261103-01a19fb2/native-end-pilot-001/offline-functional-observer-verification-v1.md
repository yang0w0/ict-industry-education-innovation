# 64请求功能性观察器离线复核

仅恢复预先声明的functional观察范围，原checkpoint仍incomplete、0/1，原strict仍false，250秒预扣不退。无重跑、无修改原始证据、无成绩或正式配对。

原独立验证器已只读重跑全部原逻辑，唯一问题仍为`successful_http_peak_differs_from_configured_concurrency:[64]`。本scope预先固定仅64个请求且C1024为上限，真实peak64=min(64,1024)；该兼容性例外不适用于65536/其他scope，其他任一错误都拒绝。64/64完整成功、NEW/REPEAT32:32，HTTP全200、NEW误复用及L1/L2/MERGED0；SSE/usage/响应头-访问日志/真实L3内容来源原门全部保留。

实际四个观察器PID+create_time均匹配native资源记录并已退出；status.service_id逐请求对应原raw metadata.record_processor_id，UUID/session/start及各processor人群计数一致。所有五个后端服务已退出，资源原门、sourcefreeze及原250文件SHA前后全部不变。

覆盖64/64后的Γ_read-marker总计0.034015500秒，均值531492.188ns；同scope read-marker观测均并发46.121084561、峰64。完整HTTP调用返回Γ、connector释放及credit补发时刻仍null；不能将本64scope推成65536或持续1024并发结论。

窄误用测试5项通过。完整原问题、源hash、PID/processor/UUID逐项证明及实际marker门结果见同名JSON；仍待独立复核。
