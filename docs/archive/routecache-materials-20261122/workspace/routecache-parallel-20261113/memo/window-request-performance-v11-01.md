# v11原池memo原生pilot4请求（准备完成，尚未授权）

只读绑定 `19aa363e39ae6f3fe3fc8e27f64799022147b7590a0979b9d2974776810680b4` 883源、Gateway `0f3556c2c24f1bcafff311b8a7f4971e8dd419fa230cde2e4acde09fa49ebeaa`、Mock `0d31b83b006b2830c8631bc0b60654cec58813d03de655ce23cbaacc59309490` 及最终唯一E2E通过回执；具体文件与SHA在 `native-plan-v11-03/BINDINGS.json`。旧f26不用。

保持holdout-native、answer、cancel、replicas等已有顺序，之后由缓存负责人另签scope=`memo-native-v11-pilot4-01`。预备包不是票，本轮未启Go/服务/发压。

最小四臂：guard-only/memo-only/Gref/Gref-memo，每臂原池C32/60秒，最少4分钟发压，完整窗口预留15–20分钟。后续确认另票confirm8，最少8分钟发压、预留25–35分钟，与四臂拼为每类三对反转。每臂新鲜私有库/新实例、相同源码/二进制、原池及完整配置。Gref只引用负责人已冻结idle_ratio参考，不调D/L/权重；若换最终候选须重冻完整CFG与SHA。

入口：`python -B native-plan-v11-03/execute.py --execute --ticket <absolute-native-ticket.json> --phase pilot4 --name v11-pilot4-01`。未给--execute时只校验封存并返回VALIDATED_NOT_RUN（本轮已验证）。执行器逐项校验源/二进制/最终E2E/原池/四份配置/支持脚本SHA、私有端口、重负载进程和票据期限；每个新臂前检查期限。独占返还要以真实终态和端口证据为准，不能按ETA。

完整四份CFG SHA与边界/判断在 `ORIGINAL-POOL-IDENTIFIABILITY-v11.md` 和 `native-plan-v11-03/PLAN.json`。只读原池65536条：重复余量46.948242%，但最小重访4000行、前4000条全唯一；先确认实际重访/精确前置/TTL/失效后再判断独立贡献。一次pilot不能证明三对验收或正式40/30。

离线复算：`python -B analyze_v11_native_plan.py native/v11-pilot4-01`；实际RPC前后台分别计数，明确5角色检索服务CPU/成功业务请求，采样缺口/远端lane/停止尾部CPU不伪装成0。Gref未出现负载内删除暴露时不得声称生命周期稳态组合已测。观察器会绕过memo，不在主流量启用。memo保持默认关闭。
