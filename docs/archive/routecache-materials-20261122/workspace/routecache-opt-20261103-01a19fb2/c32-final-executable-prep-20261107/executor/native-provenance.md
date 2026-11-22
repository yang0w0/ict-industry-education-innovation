# 原生请求回放与物理回源验收适配

只读关闭后的本轮证据；不请求服务、不运行历史实验、不改变缓存/调度。输入字段直接兼容`native_observer.validate_native`生成的`normalized-native-requests.jsonl`。

```python
import native_provenance as proof

recovered = proof.recover_payloads(storage_root, qdrant_binding, closure)
closure["payload_sources_complete"] = recovered["payload_sources_complete"]
closure["qdrant_binding"] = qdrant_binding
answer = proof.audit_native_provenance(
    role, request_rows, gateway_rows, mock_rows, actual_four_prime_states,
    recovered, proof.load_grammar(), actual_bound_config, closure,
)
if answer["passed"] is not True:
    # Save the entire failed answer. Do not summarize a passing subset.
    raise RuntimeError(answer["errors"])
accepted_rows = answer["validated_request_rows"]
```

`closure`需包含`closed/all_owned_closed`、所有实际`owned_exits`、三角色（D仅两Mock）的stdout/stderr完整来源SHA、实际`log_coverage`，以及`config_binding={verified,sha256}`。G额外要求Qdrant 1.15.1的`qdrant_binding={version,actual_sha256,expected_sha256}`及完整关闭后payload来源。任何缺失均FAIL，不能用布尔HIT或配置意图代替。

`primes`接受四份现有HTTPdriver状态，至少包括实际`server_request_id/status/raw_request/raw_response/request_sha256/response_sha256`。四份响应须实际完整SSE、有正文/usage、每份物理Do=1且单位吻合。G还须有对应MISS、实际完整生成、`cache_stored`和`cache_leader_complete_unix_ns`日志。

G每条HIT检查三类独立物证：原生完整SSE及可见内容/单位；关闭后payload的内容、七项scope、有效期；在实际`cache_first_write_unix_ns`之前完成的独立真实writer及实际物理Do=0。语义关系只接受冻结有限语料的同一配置事实或精确同问；不把Mock文本当真实配置答案。未知/缺失/冲突来源拒绝通过。所有MISS及D逐条要求Do=1、完成单位和实际节点/peer一致；额外推理、缺行、重复UUID/输入/日志均拒绝。

关闭后payload只作为内容与scope证据。实际HIT读证明使用时存在，先行writer证明来源；不捏造异步profile commit时刻，也不声称请求到达前已经可用或证明反事实MISS机会。未直接观测的selected point ID保持null。LZ4页位置不是Qdrant point ID。关闭后文件恢复也不代替运行期资源/容量证明。

恢复器逐一读取全部`page_*.dat`或其无损gzip版本，拒绝plain/gzip双别名、文件变化、错误版本、截断候选块和解码总量超过1GiB。该上限超出即FAIL，不接受部分恢复结果。有限语法JSON和冻结来源三个源码SHA绑定；不导入旧脚本的全局BASE或执行入口。

输出完整保存`request_verdicts/prime_verdicts/errors`、`validated_request_rows`以及NEW/REPEAT/HIT/MISS/DIRECT/状态/节点分母。致命来源绑定失败仍保留全请求及缓存/状态分母。只有整体passed=true后，才将validated rows交给统计汇总；失败集合不截尾、不补造。

本适配只执行新增假对象夹具：run01 7/7 PASS；补齐重复client UUID、退出角色及致命失败仍留分母后run02 7/7 PASS，原源码和日志保留。没有重算任何旧benchmark。实际新长测、数据库、关闭或性能尚未由这些夹具验收。
