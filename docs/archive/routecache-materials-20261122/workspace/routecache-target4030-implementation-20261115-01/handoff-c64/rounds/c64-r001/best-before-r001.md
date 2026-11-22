# 当前采用版本与C64最佳

当前真正保留的是3a05工程候选，未部署、未在C64验证；不是已通过性能/质量验收的最优版本。

```json
{
  "binary": "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe",
  "binary_sha256": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
  "source_receipt": "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\receipt.json",
  "source_receipt_sha256": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
  "tracked_patch": "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\tracked-wip.patch",
  "tracked_patch_sha256": "36e1f6621fb5d460e54da00bce83b546cf351c769aefe61416d5bff519a04689",
  "git_head": "85b2e336eadc37357fab9badd4b4b2b4d658287c",
  "uncommitted_wip_preserved": true,
  "deployment": "NOT_DEPLOYED",
  "identity_scope": "ENGINEERING_SOURCE_BINARY_ANCHOR_ONLY",
  "complete_c64_candidate_id": "NOT_MEASURED",
  "c64_config_sha256": "NOT_MEASURED",
  "c64_runtime_sha256": "NOT_MEASURED",
  "c64_affinity_sha256": "NOT_MEASURED",
  "c64_protocol_sha256": "NOT_MEASURED",
  "config_selection": "C64_NOT_MEASURED",
  "anchor": {
    "threads": 16,
    "slots": 16,
    "optimality": "NOT_PROVEN"
  },
  "flags": {
    "coalesce_profiles": false,
    "canonical_rerank_order": false
  },
  "new_flags_on_benefit": "NOT_MEASURED",
  "config_hashes": {
    "cache02": {
      "C32_ISO_CACHE_t16_s16_ABBA_W1_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
      "C32_ISO_CACHE_t16_s16_ABBA_W2_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C32_ISO_CACHE_t16_s16_ABBA_W3_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C32_ISO_CACHE_t16_s16_ABBA_W4_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
      "C32_ISO_CACHE_t16_s16_BAAB_W1_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C32_ISO_CACHE_t16_s16_BAAB_W2_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
      "C32_ISO_CACHE_t16_s16_BAAB_W3_A": "365da971ce807fb8b3a8fb24268f9d69765b632c4758995c9fbecbbb05fcf271",
      "C32_ISO_CACHE_t16_s16_BAAB_W4_B": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C128_FULL_CACHE_t16_s16_ABBA_W1_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
      "C128_FULL_CACHE_t16_s16_ABBA_W2_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "C128_FULL_CACHE_t16_s16_ABBA_W3_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "C128_FULL_CACHE_t16_s16_ABBA_W4_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
      "C128_FULL_CACHE_t16_s16_BAAB_W1_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "C128_FULL_CACHE_t16_s16_BAAB_W2_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
      "C128_FULL_CACHE_t16_s16_BAAB_W3_A": "4f3e21dd1ba419abdf44821926cbcc0912fcaf41ac25e76b0f8530e7058d9aaa",
      "C128_FULL_CACHE_t16_s16_BAAB_W4_B": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
    },
    "cpu01": {
      "C32_ISO_CACHE_t08_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C128_FULL_CACHE_t08_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "C32_ISO_CACHE_t12_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C128_FULL_CACHE_t12_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "C32_ISO_CACHE_t16_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C128_FULL_CACHE_t16_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
    },
    "slots01": {
      "C32_ISO_CACHE_t16_s04_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C128_FULL_CACHE_t16_s04_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "C32_ISO_CACHE_t16_s08_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C128_FULL_CACHE_t16_s08_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57",
      "C32_ISO_CACHE_t16_s16_S_W1_S": "1c95cdc128a6aa4e3156613f0688e85d522bb339bbdb8bce84d16433b88ad1ca",
      "C128_FULL_CACHE_t16_s16_S_W1_S": "e5e8ef09cae97b0e0b516e0fb11aa12a71e9fafc6f3e2bb9be61fc13eae15b57"
    },
    "diag01": {
      "DIAG_C32_ISO_CACHE_B": "e76d6e8461d9aa2f7b13085e56d07128ed9b13a3d9dea9f75a9c6073870bfabf",
      "DIAG_C128_FULL_CACHE_B": "faaf7ce275a5bfb65cf28044e588fda3af537cd3ccdbc3fc74db54a134070b13"
    }
  }
}
```

3a05只是源码/二进制工程anchor，不是完整C64 candidate ID。64并发配置、runtime、affinity、protocol的SHA尚未freeze，因此完整C64候选身份NOT_MEASURED；不能仅凭bin hash代表完整版本。

C64 P99最佳：NOT_MEASURED；C64 TPOT最佳：NOT_MEASURED；是否同一版本：NOT_MEASURED；累计改善与两项目标剩余差距：NOT_MEASURED。禁止拼接版本最佳或累计相加历史百分比。

仍生效：保留source-seal中的原始WIP及本轮M8正确性/计算复用观测、M11发送前裁决与旧attempt释放、M4反馈时间戳/本地计数交接、M7聚合TTL、M3生命周期测试、M0/M12显式开关映射。配置依据是完整seal/patch/config hashes，不能只看git HEAD。

撤销/覆盖：没有证据证明线程或槽位筛选胜者被正式采用；16/16只保留anchor。CPU绑核修复是实验工具变化，不自动更改网关部署默认。两个新flag均false，ON收益NOT_MEASURED。其他未记录撤销内容UNKNOWN，不猜测。

当前质量：5289 REPEAT实际返回含290 HIT/L3均不满足配置事实答案质量，状态FAIL_FACTUAL_ANSWER_QUALITY；不是错配率。缓存来源匹配UNKNOWN_NO_NATIVE_POINT_ID_BINDING，真实生成模型NOT_RUN。

恢复：保留原checkout全部未提交WIP；核source-seal/receipt.json与tracked-wip.patch、untracked副本、当前binary SHA/config hashes。不要reset/clean/覆盖；hash改变必须追查新build并隔离旧成绩。
