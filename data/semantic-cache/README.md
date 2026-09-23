# ECHO-32 Acceptance Dataset

`echo32-acceptance.jsonl` 是小型、脱敏的独立 holdout，用于验证 ECHO-32 的 shadow/enforce 决策；不得用来训练 Embedding 或重排模型。

每行是 JSON。`phase: "seed"` 先让网关建立 profile；只有 `phase: "query"` 进入验收分母。`expected_l3_hit: true` 表示经人工标注允许复用，`false` 是必须回源的 hard negative。数据覆盖缓存层差异、版本、数字与否定变化。

正式运行结果由 `tools/semantic-eval` 写入仓库外制品目录；本目录不保存实际提示词、回答、密钥或实验输出。
