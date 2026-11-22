# C30报告器准备与验证

- 只写本C30实验目录；不调用任何激活/发压入口，不改封存生产源码。
- 当前报告器路径、窗口、CLI及实际read-marker并发按C30/w4/RP2/60s校验；共享历史文件名含c64仅表示原样复用指标聚合实现，不代表启动旧实验。
- 原生RPS保留AIPerf原值与observation_duration；工作吞吐保留sum工作量/native benchmark_duration；TPOT按全部请求算术均值。原生JSON/CSV字段完整保留，阶段不相减总体P99。
- 最初在系统Python执行test-report.py：6项通过，加载共享bench依赖的一项报ModuleNotFoundError: No module named 'ruamel'。原输出在工具转录，本文不是补造raw log。未安装或修改依赖，改用既有AIPerf venv后7项通过，补充真实guardphase/最终choice fixture后8项通过，日志report-tests.log；加入worker PID+creation/raw service ID/RP registry交叉证明后9项通过，日志report-tests-identity.log。
- 后处理失败只从原数据修复，默认输出已存在时拒绝覆盖；可用同一脚本的 --output-dir 指向本实验目录下新的恢复子目录，无需重发业务请求。
- 无原生数据时不生成假指标；UNKNOWN不通过。原race环境错误沿用封存证据，报告脚本不将其改记为通过。
