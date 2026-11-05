<!--
  本目录是「最终收口阶段」的交付文档与证据报告（入库副本）。
  为遵守仓库跨设备路径规范（AGENTS.md 铁律 7 / docs/governance/path-and-naming-standard.md），
  入库副本做了**声明式路径替换**；逐字原件保留在实验工作区（不在仓库内）。占位符含义：
      <WORKSPACE>  本机项目工作区根目录
      <HOME>       本机用户目录
      <MODELS>     GGUF 模型所在目录
      <ABS>        其它本机绝对路径前缀
  只替换路径前缀文本；**数字、结论、判据、代码行号一律未改**。
-->
# 后端结构指纹 · 实测真值表（打真实在跑的服务）

> 全部走 `b14_identity.py` 的同一份 `verify()`；`--expect-json` 用的是按端口分键的 `backend-identity-expected.json`（运行器用的同一个文件）。

| 用例 | 说明 | 目标 | 期望文件 | 附加 | exit | accepted | 期望 | 判定 |
|---|---|---|---|---|---|---|---|---|
| T1 | 9102 = bge-small（配置正确） | 127.0.0.1:9102 | backend-identity-expected.json | `--probe-embedding-url http://127.0.0.1:9102/v1/embeddings` | 0 | True | True | PASS |
| T2 | 9103 = reranker（配置正确） | 127.0.0.1:9103 | backend-identity-expected.json | `—` | 0 | True | None | （无期望） |
| T3 | 9102 期望维度**故意写错**为 768（真实 512） | 127.0.0.1:9102 | backend-identity-expected-WRONG.json | `--probe-embedding-url http://127.0.0.1:9102/v1/embeddings` | 1 | False | False | PASS |
| T4 | 9102 结构对但探针维度写错（384） | 127.0.0.1:9102 | backend-identity-expected.json | `--probe-dim 384` | 1 | False | False | PASS |
| T5 | 9103 期望维度**故意写错**为 512（真实 768） | 127.0.0.1:9103 | backend-identity-expected-WRONG.json | `—` | 1 | False | False | PASS |

## 逐例证据

### T1 — 9102 = bge-small（配置正确）

- 服务自报 `GET /v1/models` 的 `id`（**名字只作人读证据，不参与判定**）：`<WORKSPACE>\tools\l3\_real\..\models\bge-small-zh-v1.5-f16.gguf`
- 结构量（**参与判定**）：`{"n_embd": 512, "n_params": 23691264, "n_vocab": 21128, "ftype": "F16", "n_ctx_train": 512}`
- 实测指纹：`b06b207e4bbe7968de759fbbdd6f67b10b83af6a1fb8d18edb0ed075202a8204`
- 期望指纹：`b06b207e4bbe7968de759fbbdd6f67b10b83af6a1fb8d18edb0ed075202a8204`
- checks：`{"structural_present": true, "fingerprint_match": true, "dim_match": true, "n_ctx_match": true}`
- 拒绝理由：—

### T2 — 9103 = reranker（配置正确）

- 服务自报 `GET /v1/models` 的 `id`（**名字只作人读证据，不参与判定**）：`<WORKSPACE>\tools\l3\_real\..\models\bge-reranker-base-q4_k_m.gguf`
- 结构量（**参与判定**）：`{"n_embd": 768, "n_params": 278042881, "n_vocab": 250002, "ftype": "Q4_K - Medium", "n_ctx_train": 512}`
- 实测指纹：`94dda10e94f8bd98bc684f00b013c37e0e40a512f184e8b57c3c583cdfd311f2`
- 期望指纹：`94dda10e94f8bd98bc684f00b013c37e0e40a512f184e8b57c3c583cdfd311f2`
- checks：`{"structural_present": true, "fingerprint_match": true, "dim_match": null, "n_ctx_match": true}`
- 拒绝理由：—

### T3 — 9102 期望维度**故意写错**为 768（真实 512）

- 服务自报 `GET /v1/models` 的 `id`（**名字只作人读证据，不参与判定**）：`<WORKSPACE>\tools\l3\_real\..\models\bge-small-zh-v1.5-f16.gguf`
- 结构量（**参与判定**）：`{"n_embd": 512, "n_params": 23691264, "n_vocab": 21128, "ftype": "F16", "n_ctx_train": 512}`
- 实测指纹：`b06b207e4bbe7968de759fbbdd6f67b10b83af6a1fb8d18edb0ed075202a8204`
- 期望指纹：`12f5d7e6394cd6965c12dcd3180fe1dc39a9dfbec84545c56fc4c6ae05431972`
- checks：`{"structural_present": true, "fingerprint_match": false, "dim_match": true, "n_ctx_match": true}`
- 拒绝理由：结构指纹不符：指纹 b06b207e4bbe7968 ≠ 期望 12f5d7e6394cd696；差异字段 n_embd

### T4 — 9102 结构对但探针维度写错（384）

- 服务自报 `GET /v1/models` 的 `id`（**名字只作人读证据，不参与判定**）：`<WORKSPACE>\tools\l3\_real\..\models\bge-small-zh-v1.5-f16.gguf`
- 结构量（**参与判定**）：`{"n_embd": 512, "n_params": 23691264, "n_vocab": 21128, "ftype": "F16", "n_ctx_train": 512}`
- 实测指纹：`b06b207e4bbe7968de759fbbdd6f67b10b83af6a1fb8d18edb0ed075202a8204`
- 期望指纹：`b06b207e4bbe7968de759fbbdd6f67b10b83af6a1fb8d18edb0ed075202a8204`
- checks：`{"structural_present": true, "fingerprint_match": true, "dim_match": false, "n_ctx_match": true}`
- 拒绝理由：维度探针不符：实测 384 ≠ 自报 n_embd 512

### T5 — 9103 期望维度**故意写错**为 512（真实 768）

- 服务自报 `GET /v1/models` 的 `id`（**名字只作人读证据，不参与判定**）：`<WORKSPACE>\tools\l3\_real\..\models\bge-reranker-base-q4_k_m.gguf`
- 结构量（**参与判定**）：`{"n_embd": 768, "n_params": 278042881, "n_vocab": 250002, "ftype": "Q4_K - Medium", "n_ctx_train": 512}`
- 实测指纹：`94dda10e94f8bd98bc684f00b013c37e0e40a512f184e8b57c3c583cdfd311f2`
- 期望指纹：`4f9f0570d3954cae34980f3a57af766a46aa243b9597c31136f49cc05f6515ae`
- checks：`{"structural_present": true, "fingerprint_match": false, "dim_match": null, "n_ctx_match": true}`
- 拒绝理由：结构指纹不符：指纹 94dda10e94f8bd98 ≠ 期望 4f9f0570d3954cae；差异字段 n_embd

