# C30 低内存方案审计

离线重算通过；不构成当前资源入场许可。所有输入只读，未改旧源码/证据、未启动服务或发压。

|历史臂|prearm最后 available GiB|native前 available GiB|runtime采样最低 GiB|前段降幅 GiB|至runtime最低降幅 GiB|
|---|---:|---:|---:|---:|---:|
|1|19.901356|19.226475|16.832531|0.674881|3.068825|
|2|20.124268|19.188808|16.929237|0.935459|3.195030|
|3|20.169952|19.292259|16.897270|0.877693|3.272682|
|4|20.104786|19.286968|16.942863|0.817818|3.161922|

最大前段降幅 0.935459137 GiB（臂2）；最大至运行采样最低点降幅 3.272682190 GiB（臂3）。13.5→12 GiB 的1.5 GiB阶段余量大于历史0.935459 GiB；仍必须在新臂实测native前≥12，不能以旧降幅豁免。

这些是主机 available 的变化，包含其他进程及系统影响，不能称为服务或客户端实际耗用。历史两个启动检查点没有PID RSS；运行采样首点已在AIPerf启动后约9秒。完整PID+creation的RSS峰、同次采样并发RSS和来源身份在JSON中，未把各进程不同时间的峰相加当并发峰。

## 门的适用范围

- `overhead-c64-20261105/run.py:145–180` 的12 GiB native前门和16 GiB连续30秒/末次fresh门属于旧实验注册；旧C30曾复用该门。当前用户明确授权新C30将该campaign门替为13.5 GiB，须仅在新adapter同时替换stable循环及fresh复检，旧源码不动。
- `admission.py:7–12,21–31` 是更广的继承硬限：prestart8 GiB、live7 GiB、额外512 MiB、disk32 GiB、单臂early768 MiB/hard1 GiB、全局early24 GiB/hard32 GiB。没有更广的16 GiB硬门证据；取严后新门为13.5/12/7.5 GiB。
- `acquire_timeout_diagnostic_runner_v4.py:144–177` 实际运行停止条件为live7+0.5=7.5 GiB，并保留库存完整性、全局/单臂early线、disk、240秒外超时和无损日志采集错误门。final审计的live7不替代更严运行7.5。
- `bench.py:28–47` 的全局dispatch锁和PID+creation归属、`native_stack.py:183–190` 的身份核对不变；不得干预MC及其他软件。预算86400秒、保护14640秒、每激活臂250秒、失败照计和库存/磁盘预测均保留。
- reviewed runner只记录host CPU与归属进程CPU，未发现数值化绝对host CPU stop门；保持既有行为及CPU/成功请求≤10%退化验收，不伪造一个新阈值。

## 新注册建议

只注册C30/w4/RP2/60s，B24/DG22/DG22/B24。启动前≥13.5 GiB连续30秒（至少7个5秒间隔样本）并立即fresh复查；服务初始化后、创建AIPerf进程前≥12 GiB；运行≥7.5 GiB，并与后续发现的适用硬门取严。三个阶段均保存host available和owned PID/create_time/role/RSS/CPU；CLI/有效worker/processor身份另验。

先验证C30/4/2在新装载、校验、窗口、恢复、报告中贯通；错误C64/8/4应被拒。不能调用旧C64 activate。不能以减少客户端进程数量预先声称内存收益。资源不足只记录哪道门、实测值和差额，不降门、不关闭MC。

可直接采用的字段与字节值见 [memory-audit.json](memory-audit.json) 的 `registration_recommendation`；源行片段和SHA均封存在同一文件，脚本可只读重跑。
