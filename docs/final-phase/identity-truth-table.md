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
# B14 后端结构指纹校验器 · 真值表

> 全部用例都走 `b14_identity.py` 里**同一份** `verify()`；没有第二套「只会在自测里通过」的逻辑。
> `want` = 期望的判定；`got` = 实际判定；`verdict` = 两者是否一致。

| 用例 | want | got | verdict | checks | 拒绝理由 |
|---|---|---|---|---|---|
| P1 bge-small 期望=自报结构 | True | True | PASS | `{"structural_present": true, "fingerprint_match": true, "dim_match": true, "n_ctx_match": true}` | — |
| P2 reranker 期望=自报结构 | True | True | PASS | `{"structural_present": true, "fingerprint_match": true, "dim_match": true, "n_ctx_match": true}` | — |
| N1 bge-small 期望 n_embd=768（故意写错） | False | False | PASS | `{"structural_present": true, "fingerprint_match": false, "dim_match": true, "n_ctx_match": true}` | 结构指纹不符：指纹 b06b207e4bbe7968 ≠ 期望 12f5d7e6394cd696；差异字段 n_embd |
| N2 reranker 期望 n_embd=512（故意写错） | False | False | PASS | `{"structural_present": true, "fingerprint_match": false, "dim_match": true, "n_ctx_match": true}` | 结构指纹不符：指纹 94dda10e94f8bd98 ≠ 期望 4f9f0570d3954cae；差异字段 n_embd |
| N3 同名换文件（n_params 被改） | False | False | PASS | `{"structural_present": true, "fingerprint_match": false, "dim_match": true, "n_ctx_match": true}` | 结构指纹不符：指纹 b06b207e4bbe7968 ≠ 期望 35fa3709020e1926；差异字段 n_params |
| N4 探针维度 384 ≠ 自报 n_embd 512 | False | False | PASS | `{"structural_present": true, "fingerprint_match": true, "dim_match": false, "n_ctx_match": true}` | 维度探针不符：实测 384 ≠ 自报 n_embd 512 |
| N5 结构一致但探针缺失 | True | True | PASS | `{"structural_present": true, "fingerprint_match": true, "dim_match": null, "n_ctx_match": true}` | — |
| N6 /v1/models 缺 meta | False | False | PASS | `{"structural_present": false, "fingerprint_match": false, "dim_match": null, "n_ctx_match": null}` | 结构量缺失：n_embd,n_params,n_vocab,ftype（缺字段不得静默当成通过）；结构指纹不符：指纹 41675efb9ffe7901 ≠ 期望 b06b207e4bbe7968；差异字段 n_embd,n_params,n_vocab,ftype,n_ctx_train |

**真值表自证结果：8/8 用例符合期望（**校验器有拒绝能力**）**
