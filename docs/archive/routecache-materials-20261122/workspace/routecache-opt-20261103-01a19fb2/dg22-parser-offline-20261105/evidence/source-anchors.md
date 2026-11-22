只读入口；四臂配置和节点参数已从本轮实际产物提取至 `configuration-anchors.json`，原文SHA在 `input-manifest.json`。不使用旧D④/D⑤参数回填本轮。

|事实|本轮实际证据|
|---|---|
|四臂配置|`workspace/routecache-opt-20261103-01a19fb2\dp30v3\a01` 至 `a04\batches\c030-gateway\configuration-verification.json`，`normalized_config.routing` 与 `normalized_config.cache`；四臂normalized SHA均a89bdf950543b85c0f7e954acda2fbf4dbabe0506b3c94acbbbc28381becd92a|
|真实node argv|各臂 `c030\nt\lifecycle.jsonl` 的 `PROCESS_PREPARED`，role为mock/mock-slow；decoded行号和完整argv已提取|
|真实node参数|各臂 `batches\c030-gateway\native-snapshots\before\mock-status.txt`、`mock-slow-status.txt`；120/240 prefill、8/16基础TPOT及queue/batch参数按实际status保留|
|guard时间锚|各臂 `batches\c030-gateway\native\gateway.stdout.log.gz` 中 `decode_guard_decision.AnchorAt/SelectedAt/SnapshotCompletedAt`；提取的首条非warmup仅作可读例子，不是完整阶段统计|
|实际路由字段|同一原包 `route_strategy`、`route_explain`，及 `route_decision_evidence[].candidate_scores[].selection_strategy`；literal `route_policy` 未公开为UNKNOWN|
|请求/原生映射|`dg22-parser-pair-20261105\interim\after-arm-04\arm-01` 至 `arm-04\requests-with-native-and-proof.csv`，response_request_id/client_uuid/label_id、payload/text SHA|
|共同分母|`dg22-parser-pair-20261105\audit\native-final-review-01\pair-1-common-issued.csv.gz` 与pair-2，对应2102/2037；unmatched文件单列|

冻结DG22源码根：`local-input/routecache-main-integration-20261102-5c07abf`。

|源码入口|已读语义边界|
|---|---|
|`internal\routing\decode_guard.go:134` dgKey|node、prompt/output band、(projected load−1)/occupancy带宽|
|`internal\routing\decode_guard.go:137` dgPhase|SnapshotCompletedAt相对AnchorAt的fit/calibration/evaluation边界|
|`internal\routing\decode_guard.go:307` finishDecodeGuardDecision|首个非warmup决策设置AnchorAt；staged预选可能发生在最终HIT确定前|
|`internal\routing\decode_guard.go:326` ObserveDecodeGuard|完整目标校验、去重、observed_at与selected_at跨界条件、fit/calibration实际接受分支|
|`internal\api\decode_guard.go:17` reportDecodeGuardObservation|完整成功真实回源与单位/source校验；提交记录不包含Observe返回值，submitted不等于accepted|
|`internal\api\server.go:2547`|写入原始route_strategy|
|`internal\api\server.go:4764` recordDecisionEvidence|决策快照、逐candidate score/selection_strategy、日志复制；不会回馈打分|

候选语义point/score/margin与精确backend执行/flush/调度分解缺测时保持UNKNOWN。此入口表不作性能归因。
