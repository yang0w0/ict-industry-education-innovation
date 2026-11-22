# 新 clone 的 closed_context_free 派生标记

准确字段为 payload.`closed_context_free`，值为 JSON boolean `true`。它只证明原画像没有独立 evidence 或 prior-session，既不证明答案正确，也不授予 HIT。完整任务、输出约束、身份版本、七围栏和其他门仍独立校验。

原 `opt_n10000_v3` 禁止写入。仅主任务新建、完成 exact-copy 证明的 owned clone 可迁移；迁移前后保存独立证据。

逐点唯一可加 true 的谓词（必须从实际 payload 判断）：

```python
eligible = (
    payload.get("entry_kind") == "routecache_semantic"
    and "session" in payload and isinstance(payload["session"], str) and payload["session"] == ""
    and "evidence" in payload and isinstance(payload["evidence"], str) and payload["evidence"] == ""
)
```

不能把缺字段、null、非字符串或未加载投影当空。无需 Question 非空或已经识别 task：标记只表示上下文状态，reader 会另行验证问题。不要依靠“slot 有完整关系”“模型/租户相同”或旧 marker 值来猜 context。已有 marker 非 true 的记录须在审计中列出原值；只有上述真实字段独立满足时才能据证覆盖，不以 marker 自证。

仅对 eligible 的明确 point ID 设置 `{ "closed_context_free": true }`，不得改 Question、slots、scope、ID、TTL、答案、向量或任何其他 payload。使用主任务现有的原生 payload 更新工具，等待操作完成后，逐点证明：ID集合不变、payload去掉该字段前后相等、f32向量逐元素原样相等。记录 eligible/跳过各原因/已存在true/旧marker冲突数量；异常记录不推断。

v4 reader 行为：原 payload 两字段均显式空字符串时，无 marker 也能确认；新的轻量 marker 可让不读取 Session 正文的预测快照携带同一证明。实际已加载 session 非空或类型冲突优先拒绝；evidence必须实际为空字符串。未知 context 即便 stored slots 已有 v4 投影，也会恢复 raw view 并标记关系歧义，不能复用旧投影绕过前提。

`bank-context-proof.json` 已用三个只读 metadata/count 请求证明原银行 30000/30000 的 session/evidence 都是实际空字符串；未读取问题或向量、未写原银行。新 clone 仍须执行自己的迁移前后证明。新 seed 由 v4 writer 自动产生该 boolean。
