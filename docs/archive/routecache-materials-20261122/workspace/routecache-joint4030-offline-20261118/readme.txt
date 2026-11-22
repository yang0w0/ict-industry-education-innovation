RouteCache 本地双指标候选（2026-11-18）

当前授权：不开服务器，只在本地修改和验证。先读 SERVER_HOLD.txt。
本候选尚未上传或部署；没有新的真实模型性能结果，不能宣称40/30达标。

1. 网关改动
在原联合首字/TPOT选择之后，新增显式 shared_gpu 映射。
仅当双方首字与请求级TPOT样本有效、新鲜、负载可比，并且替代节点两项成本均不高于原首选时，
同卡节点之间优先已有较多在途请求的节点，减少仅为均分进程负载造成的副本竞争。
不固定主节点，不排队等待，不关闭节点，不新增并发上限；原子准入与容量回退保持。
默认关闭；shadow只观察，enforce应用候选偏好。GPU映射不得从URL猜测。
本地测试覆盖真实Pick、shadow/off、负载改变、未知映射、时效保护、配置隔离和四节点128槽位。
这种偏好仍是待实机验证的启发规则，不是P99或TPOT收益保证。

2. GPU多进程候选
ops内提供MPS启动、归属校验、终止与回滚脚本；保持100%可用线程资源和各节点原生32并发。
它们是既有 local-input/d52-config-20261118 目录的替换件，依赖该目录的私密runtime.json；包内不带凭据或私密运行环境。
脚本不设置GPU计算模式、不固定主副本、不执行服务器开机操作。
toggle_mps.py默认只输出计划；--execute仅允许Linux，并持有与压测相同的锁。
未归属本任务的MPS客户端会使停止操作拒绝执行；保留原runtime配置作回滚。
此前远程试验只观察到启动wave1，四节点MPS就绪尚未确认，随后SSH断连；无MPS性能数据。
下次获准操作服务器后，先核查/恢复runtime-before-mps.json，不能自动延续旧任务。
NVIDIA机制与使用参考：https://docs.nvidia.com/deploy/mps/595/quick-start.html
客户端终止约束：https://docs.nvidia.com/deploy/mps/595/when-to-use-mps.html#client-early-termination

3. 证据与边界
D52上一轮完整14窗口对照已结束：原联合调度TTFT P99改善5.0%–8.2%，回源TPOT改善0.1%–9.3%，未达40/30。
最慢请求集中于开场；四节点每卡均分时TPOT约53ms，单副本承接32并发时约39ms（分片标定仅用于诊断）。
前缀缓存实际块为784 token，本批提示词约179 token，已观察窗口前缀命中增量为0。
不开机不能证明新的性能收益；本地Mock/单测只验证功能、边界与协议，不替代真实C64。

4. 文件
gateway-candidate：Linux/amd64静态候选。
gateway-windows.exe：本地验证二进制。
joint-shadow.json / joint-enforce.json：D52已知四节点GPU映射的配置叠加片段，不是完整生产配置。
apply_joint_config.py：接收完整基线配置并生成新文件，不覆盖原配置、不启动服务；需PyYAML。
source-delta.tar.gz / tracked-changes.patch：当前工作区源码快照；包含此前V1与请求TPOT采集改动，不能全部归因于此次同卡偏好。
build-receipt.json / validation-summary.json / package-manifest.json：构建、验证与哈希证据。
回滚：网关保留旧二进制和配置；MPS使用原runtime备份。GPU身份和实际服务参数必须在下次获准开机后重新确认。
