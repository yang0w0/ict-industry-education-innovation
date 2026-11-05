# 2026-10-30 统一发布文件清单

本次一个完整提交；原项目目标 `origin/noooow`，个人仓库目标 `semantic-cache/main`。署名 ch15-55 <3371920569@qq.com>。

范围：已完成的评审部署、L3 正确性修正及验收、loadgen 诊断旁路、请求审计及历史报告、本轮预算中止的性能探针工具与证据索引。历史诊断工具仅发布，不在本轮追加异常复现。

性能正式六轮未运行；不得标为性能验收通过。共享模型、二进制、运行日志、运行配置、存储及本机路径不纳入。未知标记 `.qdrant-initialized` 保留在工作区。

## 文件

- `.github/workflows/repository-hygiene.yml`
- `AGENTS.md`
- `CHANGELOG.md`
- `README.md`
- `config/config.review.yaml`
- `deploy/Dockerfile`
- `deploy/README.md`
- `deploy/docker-compose.review.yml`
- `deploy/docker-compose.yml`
- `deploy/start.ps1`
- `deploy/start.sh`
- `docs/INTERFACES.md`
- `docs/experiments/ac-direct-vs-delivery-20261030.md`
- `docs/experiments/gateway-a1-timeline-attribution-20261030.md`
- `docs/experiments/gateway-anomaly-trace-20261030.md`
- `docs/experiments/gateway-log-output-control-20261030.md`
- `docs/experiments/gateway-log-output-control-v2-20261030.md`
- `docs/experiments/l3-acceptance-repro-20261030.md`
- `docs/experiments/l3-semantic-performance-20261030.evidence.json`
- `docs/experiments/l3-semantic-performance-20261030.md`
- `docs/interfaces/cache.md`
- `docs/interfaces/config.md`
- `docs/interfaces/deploy.md`
- `docs/interfaces/mock-backend.md`
- `docs/interfaces/tests.md`
- `docs/interfaces/tooling.md`
- `docs/operations/deployment-and-usage.md`
- `docs/operations/visualization-handoff.md`
- `internal/cache/semantic.go`
- `internal/cache/semantic_applicability.go`
- `internal/cache/semantic_applicability_test.go`
- `internal/cache/semantic_negation_window_test.go`
- `tests/l3-acceptance/README.md`
- `tests/l3-acceptance/cases/eval-frozen-20261030.json`
- `tests/l3-acceptance/cases/eval-new-20261030.json`
- `tests/l3-acceptance/cases/functional-cases.json`
- `tests/l3-acceptance/l3harness.py`
- `tests/l3-acceptance/run_eval_matrix.py`
- `tests/l3-acceptance/run_functional.py`
- `tests/l3-acceptance/semantic_perf.py`
- `tests/l3-acceptance/test_l3_statistics.py`
- `tests/l3-acceptance/test_l3harness.py`
- `tests/l3-acceptance/test_semantic_perf.py`
- `tests/review-smoke.ps1`
- `tests/tail-opt/analyze_a1_timeline_attribution.py`
- `tests/tail-opt/analyze_ac_comparison.py`
- `tests/tail-opt/analyze_gateway_output_control.py`
- `tests/tail-opt/analyze_runtime_reproduction.py`
- `tests/tail-opt/analyze_runtime_trace.py`
- `tests/tail-opt/analyze_trace_evidence.py`
- `tests/tail-opt/anomaly_trace_trigger.py`
- `tests/tail-opt/diagnose_gateway_runtime.py`
- `tests/tail-opt/run_attribution.py`
- `tests/tail-opt/run_gateway_anomaly_trace.py`
- `tests/tail-opt/run_gateway_diagnosis.py`
- `tests/tail-opt/run_gateway_output_control.py`
- `tests/tail-opt/runtime_evidence.py`
- `tests/tail-opt/smoke_runtime_trace.py`
- `tests/tail-opt/test_a1_timeline_attribution.py`
- `tests/tail-opt/test_anomaly_trace_trigger.py`
- `tests/tail-opt/test_gateway_output_control.py`
- `tests/tail-opt/test_identity_audit.py`
- `tests/tail-opt/test_runtime_reproduction_analysis.py`
- `tests/tail-opt/test_runtime_runner.py`
- `tests/tail-opt/validate_anomaly_trace_toolchain.py`
- `tools/loadgen/diagnostic_events.go`
- `tools/loadgen/diagnostic_events_test.go`
- `tools/loadgen/live.go`
- `tools/loadgen/main.go`
- `tools/loadgen/protocol.go`

本清单自身一并提交；本地和远端最终 SHA 在交付回复中按实际查询记录，不通过二次空提交回填。
