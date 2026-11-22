# R13 fixtures 无损归档 — 移除原件前确认清单（精确版）

- 生成时间（UTC）：2026-11-08T11:08:04.448795+00:00
- 原件根：`workspace/routecache-opt-20261103-01a19fb2\r13-build\fixtures` — **本轮未删除任何原件，等待你确认**
- 无损归档 ZIP：`workspace/routecache-r13-offline-archive-20261108\fixtures-archive\r13-fixtures-lossless.zip`
- 完整逐文件清单（58,524 条：相对路径 / 字节 / SHA256 / 分类 / 用例）：`workspace/routecache-r13-offline-archive-20261108\fixtures-archive\FIXTURES-ARCHIVE-MANIFEST.json`
- 恢复校验：`workspace/routecache-r13-offline-archive-20261108\fixtures-archive\RESTORE-VERIFICATION.json`
- 空间报告：`workspace/routecache-r13-offline-archive-20261108\fixtures-archive\ARCHIVE-SPACE-REPORT.json`

## 总览

| 项 | 值 |
|---|---|
| 用例数 | 12 |
| 文件数 | 58,524 |
| 目录数（含空目录） | 17,778（空目录 152） |
| 逻辑字节 | 918,977,719 |
| 实际分配字节（扫描器 gate 口径） | 995,270,288 |
| 归档 ZIP 字节 | 193,485,219 |
| 归档自身总占用（ZIP + 清单 + 校验报告） | 213,168,275 |
| 归档位置是否在 17 根之外 | 是（不占 30 GiB 库存门，但占 E 盘实空间） |
| 预计净省实际分配字节（库存门） | 995,270,288 |
| 预计净省磁盘字节（扣除归档占用） | 782,102,013 |
| 恢复校验 | PASS（58,524/58,524 文件、17,778 目录，路径/字节/SHA 全一致） |
| 日志/心跳类文件保全 | 9,695 个 / 264,747,946 B，全部逐字节保留（含在整包副本内） |
| E 盘空闲 / 最低门 | 176,504,123,392 / 38,350,692,352 ✓ |

> `logs` 分类为 0 的含义：每个用例独有的新增路径中没有 `.log/.jsonl/.lock/heartbeat` 文件；日志类文件都位于整包副本内、路径与权威 R13 封包相同，因此归入 `package_copy`。它们**没有**被去重或丢弃，全部随无损 ZIP 保留（下表统计）。

## 分类汇总（四类独有证据全部保留）

| 类别 | 文件数 | 逻辑字节 |
|---|---|---|
| `temporary_ledger` | 12 | 1,739,784 |
| `test_input` | 91 | 225,279 |
| `logs` | 0 | 0 |
| `verification_results` | 20 | 172,894 |
| `lock_state` | 5 | 5 |
| `package_copy` | 58,396 | 916,839,757 |

### 日志/心跳类文件保全明细（按扩展名）

| 扩展名 | 文件数 | 逻辑字节 |
|---|---|---|
| `.jsonl` | 6,187 | 262,422,366 |
| `.log` | 2,208 | 2,324,280 |
| `.lock` | 1,300 | 1,300 |
| **合计** | **9,695** | **264,747,946** |

## 每个用例（逐条列出独有证据）

### `close-live-helper/`

- 合计 2,863 文件 / 29,737,795 逻辑字节；其中整包副本 2,856 个（29,576,754 B），独有证据 7 个
- 临时账本：`close-live-helper/load-ledger.jsonl` — 144,277 B，SHA256 `760975439790cbcecff2f9cb37fa298507cb3b3e071071395e3cf33078541c27`
- 锁/状态：无
- 独有证据逐条（类别 / 字节 / SHA256 前 16 位）：
    - `close-live-helper/load-ledger.jsonl` — temporary_ledger, 144,277 B, `760975439790cbce…`
    - `close-live-helper/c32-final-restart-seal-r13/runs/regression-fixture/APPROVAL-FIXTURE.json` — test_input, 521 B, `3f072ac3f47859e2…`
    - `close-live-helper/c32-final-restart-seal-r13/runs/regression-fixture/DECISION-FIXTURE.json` — test_input, 304 B, `4422c084c7e87add…`
    - `close-live-helper/c32-final-restart-seal-r13/runs/regression-fixture/ENTRY-INDEX-FIXTURE.json` — test_input, 2,324 B, `ec2869c5a48e89e5…`
    - `close-live-helper/c32-final-restart-seal-r13/runs/regression-fixture/FINANCE-PACKET-FIXTURE.json` — test_input, 9,230 B, `ab6416c3503ba47e…`
    - `close-live-helper/c32-final-restart-seal-r13/runs/regression-fixture/GRANT-FIXTURE.json` — test_input, 4,109 B, `ca8d835feeb91280…`
    - `close-live-helper/c32-final-restart-seal-r13/runs/regression-fixture/REPLY-FIXTURE.json` — test_input, 276 B, `448acf3e41669e16…`

### `close-pid-reused/`

- 合计 5,878 文件 / 99,974,797 逻辑字节；其中整包副本 5,871 个（99,813,399 B），独有证据 7 个
- 临时账本：`close-pid-reused/load-ledger.jsonl` — 144,277 B，SHA256 `760975439790cbcecff2f9cb37fa298507cb3b3e071071395e3cf33078541c27`
- 锁/状态：无
- 独有证据逐条（类别 / 字节 / SHA256 前 16 位）：
    - `close-pid-reused/load-ledger.jsonl` — temporary_ledger, 144,277 B, `760975439790cbce…`
    - `close-pid-reused/c32-final-restart-seal-r13/runs/_fixture_control.json` — test_input, 4 B, `e3566b3a06430868…`
    - `close-pid-reused/c32-final-restart-seal-r13/runs/regression-fixture/DECISION-FIXTURE.json` — test_input, 410 B, `e4c4cba20003df8c…`
    - `close-pid-reused/c32-final-restart-seal-r13/runs/regression-fixture/ENTRY-INDEX-FIXTURE.json` — test_input, 2,316 B, `6604338105e7dcdd…`
    - `close-pid-reused/c32-final-restart-seal-r13/runs/regression-fixture/FINANCE-PACKET-FIXTURE.json` — test_input, 9,451 B, `ab14cb5348be5a54…`
    - `close-pid-reused/c32-final-restart-seal-r13/runs/regression-fixture/GRANT-FIXTURE.json` — test_input, 4,545 B, `28164b6a545256f8…`
    - `close-pid-reused/c32-final-restart-seal-r13/runs/regression-fixture/REPLY-FIXTURE.json` — test_input, 395 B, `6249930b9adeb9ad…`

### `close-positive/`

- 合计 5,879 文件 / 99,974,173 逻辑字节；其中整包副本 5,871 个（99,812,830 B），独有证据 8 个
- 临时账本：`close-positive/load-ledger.jsonl` — 144,277 B，SHA256 `760975439790cbcecff2f9cb37fa298507cb3b3e071071395e3cf33078541c27`
- 锁/状态：`close-positive/dispatch.global.lock`
- 独有证据逐条（类别 / 字节 / SHA256 前 16 位）：
    - `close-positive/dispatch.global.lock` — lock_state, 1 B, `5feceb66ffc86f38…`
    - `close-positive/load-ledger.jsonl` — temporary_ledger, 144,277 B, `760975439790cbce…`
    - `close-positive/c32-final-restart-seal-r13/runs/_fixture_control.json` — test_input, 4 B, `e3566b3a06430868…`
    - `close-positive/c32-final-restart-seal-r13/runs/regression-fixture/DECISION-FIXTURE.json` — test_input, 410 B, `032be33d662aae3e…`
    - `close-positive/c32-final-restart-seal-r13/runs/regression-fixture/ENTRY-INDEX-FIXTURE.json` — test_input, 2,300 B, `bba6373686471b20…`
    - `close-positive/c32-final-restart-seal-r13/runs/regression-fixture/FINANCE-PACKET-FIXTURE.json` — test_input, 9,417 B, `be6c544262eb92db…`
    - `close-positive/c32-final-restart-seal-r13/runs/regression-fixture/GRANT-FIXTURE.json` — test_input, 4,539 B, `0ce4cfb15d21bfdb…`
    - `close-positive/c32-final-restart-seal-r13/runs/regression-fixture/REPLY-FIXTURE.json` — test_input, 395 B, `671822b50a825440…`

### `close-unreadable/`

- 合计 5,879 文件 / 99,974,945 逻辑字节；其中整包副本 5,871 个（99,813,546 B），独有证据 8 个
- 临时账本：`close-unreadable/load-ledger.jsonl` — 144,277 B，SHA256 `760975439790cbcecff2f9cb37fa298507cb3b3e071071395e3cf33078541c27`
- 锁/状态：`close-unreadable/dispatch.global.lock`
- 独有证据逐条（类别 / 字节 / SHA256 前 16 位）：
    - `close-unreadable/dispatch.global.lock` — lock_state, 1 B, `5feceb66ffc86f38…`
    - `close-unreadable/load-ledger.jsonl` — temporary_ledger, 144,277 B, `760975439790cbce…`
    - `close-unreadable/c32-final-restart-seal-r13/runs/_fixture_control.json` — test_input, 4 B, `e3566b3a06430868…`
    - `close-unreadable/c32-final-restart-seal-r13/runs/regression-fixture/DECISION-FIXTURE.json` — test_input, 410 B, `cd72d94ef8ee595a…`
    - `close-unreadable/c32-final-restart-seal-r13/runs/regression-fixture/ENTRY-INDEX-FIXTURE.json` — test_input, 2,316 B, `118d65e2ea1ff7aa…`
    - `close-unreadable/c32-final-restart-seal-r13/runs/regression-fixture/FINANCE-PACKET-FIXTURE.json` — test_input, 9,451 B, `fc412d2bbc581179…`
    - `close-unreadable/c32-final-restart-seal-r13/runs/regression-fixture/GRANT-FIXTURE.json` — test_input, 4,545 B, `27e3dc382f4e4147…`
    - `close-unreadable/c32-final-restart-seal-r13/runs/regression-fixture/REPLY-FIXTURE.json` — test_input, 395 B, `29676bd468f8c1bc…`

### `guard-states/`

- 合计 5,877 文件 / 99,972,386 逻辑字节；其中整包副本 5,870 个（99,811,100 B），独有证据 7 个
- 临时账本：`guard-states/load-ledger.jsonl` — 144,277 B，SHA256 `760975439790cbcecff2f9cb37fa298507cb3b3e071071395e3cf33078541c27`
- 锁/状态：无
- 独有证据逐条（类别 / 字节 / SHA256 前 16 位）：
    - `guard-states/load-ledger.jsonl` — temporary_ledger, 144,277 B, `760975439790cbce…`
    - `guard-states/c32-final-restart-seal-r13/runs/_fixture_control.json` — test_input, 4 B, `e3566b3a06430868…`
    - `guard-states/c32-final-restart-seal-r13/runs/regression-fixture/DECISION-FIXTURE.json` — test_input, 410 B, `b217b148afed6dc6…`
    - `guard-states/c32-final-restart-seal-r13/runs/regression-fixture/ENTRY-INDEX-FIXTURE.json` — test_input, 2,284 B, `f2b8a803f86314b9…`
    - `guard-states/c32-final-restart-seal-r13/runs/regression-fixture/FINANCE-PACKET-FIXTURE.json` — test_input, 9,383 B, `7ada4d4bfc49a9ff…`
    - `guard-states/c32-final-restart-seal-r13/runs/regression-fixture/GRANT-FIXTURE.json` — test_input, 4,533 B, `faa2b2bb7657e552…`
    - `guard-states/c32-final-restart-seal-r13/runs/regression-fixture/REPLY-FIXTURE.json` — test_input, 395 B, `181732581f38cfec…`

### `new-admin-failed/`

- 合计 5,891 文件 / 100,020,152 逻辑字节；其中整包副本 5,874 个（99,820,984 B），独有证据 17 个
- 临时账本：`new-admin-failed/load-ledger.jsonl` — 148,699 B，SHA256 `5503e4cf38bcbdd2434d7ec58cb2dd6878a4643e87df82d73517e3e251b5fb55`
- 锁/状态：`new-admin-failed/dispatch.global.lock`
- 独有证据逐条（类别 / 字节 / SHA256 前 16 位）：
    - `new-admin-failed/dispatch.global.lock` — lock_state, 1 B, `5feceb66ffc86f38…`
    - `new-admin-failed/load-ledger.jsonl` — temporary_ledger, 148,699 B, `5503e4cf38bcbdd2…`
    - `new-admin-failed/c32-final-control-20261107/finance-b7e4c0a95d31f2687ac40e1b93d5f726/intent-7baadf9973c92178b27d1e9099f1b7497033f73f370d5553d47399306e1d5532.json` — test_input, 1,217 B, `6d51cfbccbc93005…`
    - `new-admin-failed/c32-final-control-20261107/finance-b7e4c0a95d31f2687ac40e1b93d5f726/intent-a2afb66f381495a7674ce1df4a954417960e284c94c8346f5e195b48014c97ba.json` — test_input, 734 B, `989bf586586e75e2…`
    - `new-admin-failed/c32-final-control-20261107/finance-b7e4c0a95d31f2687ac40e1b93d5f726/intent-bb9377050ba6fa5e6b575c5e5d01d1599bbda46774091225ee4328cee1ae818c.json` — test_input, 967 B, `a00df08eeb4496d2…`
    - `new-admin-failed/c32-final-control-20261107/finance-b7e4c0a95d31f2687ac40e1b93d5f726/intent-d390c337d1b6455a013186fd45d3a86fce4bc4556a025a290127f1b75236b6e7.json` — test_input, 1,083 B, `47efba8fa736808a…`
    - `new-admin-failed/c32-final-control-20261107/finance-b7e4c0a95d31f2687ac40e1b93d5f726/intent-f96a0d8dabf27fc87120bce8c9720b7a94663e061e58cac6a524dd4adf221d94.json` — test_input, 1,296 B, `89a295381bf1f430…`
    - `new-admin-failed/c32-final-control-20261107/finance-b7e4c0a95d31f2687ac40e1b93d5f726/provision-receipts/precharge-input.json` — test_input, 2,036 B, `0408b3c2a23e0561…`
    - `new-admin-failed/c32-final-control-20261107/finance-b7e4c0a95d31f2687ac40e1b93d5f726/writer.lock` — test_input, 1 B, `5feceb66ffc86f38…`
    - `new-admin-failed/c32-final-restart-seal-r13/runs/_fixture_control.json` — test_input, 89 B, `73e2c4bdd103aba0…`
    - `new-admin-failed/c32-final-restart-seal-r13/runs/regression-fixture/DECISION-FIXTURE.json` — test_input, 410 B, `29a31b56150a1d9c…`
    - `new-admin-failed/c32-final-restart-seal-r13/runs/regression-fixture/ENTRY-INDEX-FIXTURE.json` — test_input, 2,316 B, `283f88dc21802bbb…`
    - `new-admin-failed/c32-final-restart-seal-r13/runs/regression-fixture/FINANCE-PACKET-FIXTURE.json` — test_input, 9,451 B, `722ecabf46685f09…`
    - `new-admin-failed/c32-final-restart-seal-r13/runs/regression-fixture/GRANT-FIXTURE.json` — test_input, 4,545 B, `645cf8d3c441897c…`
    - `new-admin-failed/c32-final-restart-seal-r13/runs/regression-fixture/REPLY-FIXTURE.json` — test_input, 395 B, `5cfad939772a1c3b…`
    - `new-admin-failed/c32-final-restart-seal-r13/runs/live-b7e4c0a95d31f2687ac40e1b93d5f726/provision/provision-failure-evidence.json` — verification_results, 1,857 B, `f6f3efbf728a4b62…`
    - `new-admin-failed/c32-final-restart-seal-r13/runs/live-b7e4c0a95d31f2687ac40e1b93d5f726/provision/provision-runtime-plan.json` — verification_results, 24,071 B, `fb69125a38f9d144…`

### `new-authority-refused/`

- 合计 5,893 文件 / 100,050,760 逻辑字节；其中整包副本 5,874 个（99,824,446 B），独有证据 19 个
- 临时账本：`new-authority-refused/load-ledger.jsonl` — 148,724 B，SHA256 `2ef1d30219403ad01739bef4ff371fb614cd43a923c5cb5bf6fb77981677cb8c`
- 锁/状态：`new-authority-refused/dispatch.global.lock`
- 独有证据逐条（类别 / 字节 / SHA256 前 16 位）：
    - `new-authority-refused/dispatch.global.lock` — lock_state, 1 B, `5feceb66ffc86f38…`
    - `new-authority-refused/load-ledger.jsonl` — temporary_ledger, 148,724 B, `2ef1d30219403ad0…`
    - `new-authority-refused/c32-final-control-20261107/finance-b7e4c0a95d31f2687ac40e1b93d5f726/intent-7baadf9973c92178b27d1e9099f1b7497033f73f370d5553d47399306e1d5532.json` — test_input, 1,222 B, `69571bc85a3efdce…`
    - `new-authority-refused/c32-final-control-20261107/finance-b7e4c0a95d31f2687ac40e1b93d5f726/intent-a2afb66f381495a7674ce1df4a954417960e284c94c8346f5e195b48014c97ba.json` — test_input, 734 B, `10c9ac083bf9d588…`
    - `new-authority-refused/c32-final-control-20261107/finance-b7e4c0a95d31f2687ac40e1b93d5f726/intent-bb9377050ba6fa5e6b575c5e5d01d1599bbda46774091225ee4328cee1ae818c.json` — test_input, 972 B, `48852dbc73d83e8b…`
    - `new-authority-refused/c32-final-control-20261107/finance-b7e4c0a95d31f2687ac40e1b93d5f726/intent-d390c337d1b6455a013186fd45d3a86fce4bc4556a025a290127f1b75236b6e7.json` — test_input, 1,088 B, `4aec634e7367596d…`
    - `new-authority-refused/c32-final-control-20261107/finance-b7e4c0a95d31f2687ac40e1b93d5f726/intent-f96a0d8dabf27fc87120bce8c9720b7a94663e061e58cac6a524dd4adf221d94.json` — test_input, 1,306 B, `ed938e482ac8cb9d…`
    - `new-authority-refused/c32-final-control-20261107/finance-b7e4c0a95d31f2687ac40e1b93d5f726/provision-receipts/precharge-input.json` — test_input, 2,061 B, `d39b56b6397ba3a3…`
    - `new-authority-refused/c32-final-control-20261107/finance-b7e4c0a95d31f2687ac40e1b93d5f726/writer.lock` — test_input, 1 B, `5feceb66ffc86f38…`
    - `new-authority-refused/c32-final-restart-seal-r13/runs/_fixture_control.json` — test_input, 77 B, `4d6b592e0425295e…`
    - `new-authority-refused/c32-final-restart-seal-r13/runs/regression-fixture/DECISION-FIXTURE.json` — test_input, 410 B, `c6973a3f2a99369a…`
    - `new-authority-refused/c32-final-restart-seal-r13/runs/regression-fixture/ENTRY-INDEX-FIXTURE.json` — test_input, 2,356 B, `88b865a4c347b7b0…`
    - `new-authority-refused/c32-final-restart-seal-r13/runs/regression-fixture/FINANCE-PACKET-FIXTURE.json` — test_input, 9,536 B, `d5b501d7dc86d73b…`
    - `new-authority-refused/c32-final-restart-seal-r13/runs/regression-fixture/GRANT-FIXTURE.json` — test_input, 4,560 B, `5167f0510542cb84…`
    - `new-authority-refused/c32-final-restart-seal-r13/runs/regression-fixture/REPLY-FIXTURE.json` — test_input, 395 B, `c70226028d178211…`
    - `new-authority-refused/c32-final-restart-seal-r13/runs/fixture-authority-b7e4c0a95d31f2687ac40e1b93d5f726/authority/provision-manifest.json` — verification_results, 13,107 B, `904d1f19c5fa61a8…`
    - `new-authority-refused/c32-final-restart-seal-r13/runs/live-b7e4c0a95d31f2687ac40e1b93d5f726/provision/provision-failure-evidence.json` — verification_results, 1,988 B, `2d20de6dfc8ad110…`
    - `new-authority-refused/c32-final-restart-seal-r13/runs/live-b7e4c0a95d31f2687ac40e1b93d5f726/provision/provision-runtime-plan.json` — verification_results, 24,176 B, `4ea17ac6691ea7ff…`
    - `new-authority-refused/c32-final-restart-seal-r13/volume/runs/b7e4c0a95d31f2687ac40e1b93d5f726/volume-manifest.json` — verification_results, 13,600 B, `2048d9ae51e123a1…`

### `new-r12/`

- 合计 2,862 文件 / 29,733,510 逻辑字节；其中整包副本 2,855 个（29,572,759 B），独有证据 7 个
- 临时账本：`new-r12/load-ledger.jsonl` — 144,277 B，SHA256 `760975439790cbcecff2f9cb37fa298507cb3b3e071071395e3cf33078541c27`
- 锁/状态：无
- 独有证据逐条（类别 / 字节 / SHA256 前 16 位）：
    - `new-r12/load-ledger.jsonl` — temporary_ledger, 144,277 B, `760975439790cbce…`
    - `new-r12/c32-final-restart-seal-r13/runs/regression-fixture/APPROVAL-FIXTURE.json` — test_input, 511 B, `9010b4bc21796a31…`
    - `new-r12/c32-final-restart-seal-r13/runs/regression-fixture/DECISION-FIXTURE.json` — test_input, 304 B, `b0e0e8fe3dc941d3…`
    - `new-r12/c32-final-restart-seal-r13/runs/regression-fixture/ENTRY-INDEX-FIXTURE.json` — test_input, 2,244 B, `df78dcc10089e5e5…`
    - `new-r12/c32-final-restart-seal-r13/runs/regression-fixture/FINANCE-PACKET-FIXTURE.json` — test_input, 9,060 B, `d21b2851183320d6…`
    - `new-r12/c32-final-restart-seal-r13/runs/regression-fixture/GRANT-FIXTURE.json` — test_input, 4,079 B, `fab3fc96c92a1ea6…`
    - `new-r12/c32-final-restart-seal-r13/runs/regression-fixture/REPLY-FIXTURE.json` — test_input, 276 B, `3eee0d30e7ee1722…`

### `new-r13/`

- 合计 2,864 文件 / 29,760,237 逻辑字节；其中整包副本 2,856 个（29,597,163 B），独有证据 8 个
- 临时账本：`new-r13/load-ledger.jsonl` — 144,277 B，SHA256 `760975439790cbcecff2f9cb37fa298507cb3b3e071071395e3cf33078541c27`
- 锁/状态：无
- 独有证据逐条（类别 / 字节 / SHA256 前 16 位）：
    - `new-r13/load-ledger.jsonl` — temporary_ledger, 144,277 B, `760975439790cbce…`
    - `new-r13/c32-final-restart-seal-r13/runs/regression-fixture/DECISION-FIXTURE.json` — test_input, 422 B, `32d062cacee7cd1a…`
    - `new-r13/c32-final-restart-seal-r13/runs/regression-fixture/ENTRY-INDEX-FIXTURE.json` — test_input, 2,244 B, `4022a979de932f31…`
    - `new-r13/c32-final-restart-seal-r13/runs/regression-fixture/FINANCE-PACKET-FIXTURE.json` — test_input, 9,253 B, `db075fcc8baced16…`
    - `new-r13/c32-final-restart-seal-r13/runs/regression-fixture/GRANT-FIXTURE.json` — test_input, 4,513 B, `746db952c483b8a0…`
    - `new-r13/c32-final-restart-seal-r13/runs/regression-fixture/REPLY-FIXTURE.json` — test_input, 412 B, `030082c96ade26db…`
    - `new-r13/c32-final-restart-seal-r13/runs/live-b7e4c0a95d31f2687ac40e1b93d5f726/provision/composition-evidence.json` — verification_results, 1,742 B, `435ab138d808e7bd…`
    - `new-r13/c32-final-restart-seal-r13/runs/live-b7e4c0a95d31f2687ac40e1b93d5f726/runtime/diag01-handoff-evidence.json` — verification_results, 211 B, `fc0d9dcaa57d590a…`

### `new-success/`

- 合计 5,893 文件 / 100,048,154 逻辑字节；其中整包副本 5,874 个（99,823,418 B），独有证据 19 个
- 临时账本：`new-success/load-ledger.jsonl` — 148,106 B，SHA256 `4231511e352996a8162d666dc863601b37c72d187af745cd2c8e9145e9d54487`
- 锁/状态：`new-success/dispatch.global.lock`
- 独有证据逐条（类别 / 字节 / SHA256 前 16 位）：
    - `new-success/dispatch.global.lock` — lock_state, 1 B, `5feceb66ffc86f38…`
    - `new-success/load-ledger.jsonl` — temporary_ledger, 148,106 B, `4231511e352996a8…`
    - `new-success/c32-final-control-20261107/finance-b7e4c0a95d31f2687ac40e1b93d5f726/intent-7baadf9973c92178b27d1e9099f1b7497033f73f370d5553d47399306e1d5532.json` — test_input, 1,212 B, `73fdc1a3ff9d73f3…`
    - `new-success/c32-final-control-20261107/finance-b7e4c0a95d31f2687ac40e1b93d5f726/intent-bb9377050ba6fa5e6b575c5e5d01d1599bbda46774091225ee4328cee1ae818c.json` — test_input, 962 B, `9425fe58d42dd4a2…`
    - `new-success/c32-final-control-20261107/finance-b7e4c0a95d31f2687ac40e1b93d5f726/intent-d390c337d1b6455a013186fd45d3a86fce4bc4556a025a290127f1b75236b6e7.json` — test_input, 1,077 B, `945c951f6da0d478…`
    - `new-success/c32-final-control-20261107/finance-b7e4c0a95d31f2687ac40e1b93d5f726/intent-f96a0d8dabf27fc87120bce8c9720b7a94663e061e58cac6a524dd4adf221d94.json` — test_input, 1,278 B, `29f4252e9930c378…`
    - `new-success/c32-final-control-20261107/finance-b7e4c0a95d31f2687ac40e1b93d5f726/provision-receipts/precharge-input.json` — test_input, 2,011 B, `589c29b69fc1aba6…`
    - `new-success/c32-final-control-20261107/finance-b7e4c0a95d31f2687ac40e1b93d5f726/writer.lock` — test_input, 1 B, `5feceb66ffc86f38…`
    - `new-success/c32-final-restart-seal-r13/runs/_fixture_control.json` — test_input, 77 B, `4a67531a1df4d327…`
    - `new-success/c32-final-restart-seal-r13/runs/regression-fixture/DECISION-FIXTURE.json` — test_input, 410 B, `b3524cc0111b7bfb…`
    - `new-success/c32-final-restart-seal-r13/runs/regression-fixture/ENTRY-INDEX-FIXTURE.json` — test_input, 2,276 B, `fe110a95810fc657…`
    - `new-success/c32-final-restart-seal-r13/runs/regression-fixture/FINANCE-PACKET-FIXTURE.json` — test_input, 9,366 B, `1f211ceb58f20385…`
    - `new-success/c32-final-restart-seal-r13/runs/regression-fixture/GRANT-FIXTURE.json` — test_input, 4,530 B, `6ad499b39be3c4b0…`
    - `new-success/c32-final-restart-seal-r13/runs/regression-fixture/REPLY-FIXTURE.json` — test_input, 395 B, `bab23c0e82b8b709…`
    - `new-success/c32-final-restart-seal-r13/runs/fixture-authority-b7e4c0a95d31f2687ac40e1b93d5f726/authority/provision-manifest.json` — verification_results, 12,917 B, `a151f7f1cc6d1f4e…`
    - `new-success/c32-final-restart-seal-r13/runs/live-b7e4c0a95d31f2687ac40e1b93d5f726/provision/provision-runtime-plan.json` — verification_results, 23,966 B, `2ec47b2620293af4…`
    - `new-success/c32-final-restart-seal-r13/runs/live-b7e4c0a95d31f2687ac40e1b93d5f726/provision/provision-success-evidence.json` — verification_results, 2,475 B, `80ee20747b1279d3…`
    - `new-success/c32-final-restart-seal-r13/runs/live-b7e4c0a95d31f2687ac40e1b93d5f726/runtime/diag01-start-boundary.json` — verification_results, 266 B, `3c85d003f37a861e…`
    - `new-success/c32-final-restart-seal-r13/volume/runs/b7e4c0a95d31f2687ac40e1b93d5f726/volume-manifest.json` — verification_results, 13,410 B, `71f4d601c93493d8…`

### `old-r12/`

- 合计 2,868 文件 / 29,756,300 逻辑字节；其中整包副本 2,854 个（29,560,284 B），独有证据 14 个
- 临时账本：`old-r12/load-ledger.jsonl` — 140,039 B，SHA256 `abc24a1fc8a9cc970c3a01bb6c9e62ad38d11b6f3d34f17931eeb7801110c0fa`
- 锁/状态：无
- 独有证据逐条（类别 / 字节 / SHA256 前 16 位）：
    - `old-r12/load-ledger.jsonl` — temporary_ledger, 140,039 B, `abc24a1fc8a9cc97…`
    - `old-r12/c32-final-restart-seal-r12/runs/_fixture_control.json` — test_input, 4 B, `e3566b3a06430868…`
    - `old-r12/c32-final-restart-seal-r12/runs/regression-fixture/DECISION-FIXTURE.json` — test_input, 410 B, `8c7639bb68d9d9e6…`
    - `old-r12/c32-final-restart-seal-r12/runs/regression-fixture/ENTRY-INDEX-FIXTURE.json` — test_input, 2,244 B, `570f9e0b6a88e08f…`
    - `old-r12/c32-final-restart-seal-r12/runs/regression-fixture/FINANCE-PACKET-FIXTURE.json` — test_input, 9,298 B, `e9fa31ecfd1fbaea…`
    - `old-r12/c32-final-restart-seal-r12/runs/regression-fixture/GRANT-FIXTURE.json` — test_input, 4,518 B, `3feb9bc008d3c1be…`
    - `old-r12/c32-final-restart-seal-r12/runs/regression-fixture/REPLY-FIXTURE.json` — test_input, 395 B, `7faf4daa297e5014…`
    - `old-r12/c32-final-restart-seal-r12/runs/actual-approval/APPROVAL-RECEIPT.json` — verification_results, 2,018 B, `9ad30071b6b87640…`
    - `old-r12/c32-final-restart-seal-r12/runs/actual-approval/INCREMENT-DECISION-R12.json` — verification_results, 6,017 B, `e7ae63eed2c1a2df…`
    - `old-r12/c32-final-restart-seal-r12/runs/actual-approval/actual-user-decision-record.json` — verification_results, 6,853 B, `6a15562529a40d2c…`
    - `old-r12/c32-final-restart-seal-r12/runs/actual-approval/actual-user-reply.json` — verification_results, 2,249 B, `caf48aa63870fc82…`
    - `old-r12/c32-final-restart-seal-r12/runs/actual-approval/approval.json` — verification_results, 2,832 B, `9c4d79a69940a1fe…`
    - `old-r12/c32-final-restart-seal-r12/runs/actual-approval/entry-index.json` — verification_results, 1,993 B, `1ed620aff0b39427…`
    - `old-r12/c32-final-restart-seal-r12/runs/actual-approval/finance-packet.json` — verification_results, 17,146 B, `5341a8baeca2cba4…`

### `quota-gate-negative/`

- 合计 5,877 文件 / 99,974,510 逻辑字节；其中整包副本 5,870 个（99,813,074 B），独有证据 7 个
- 临时账本：`quota-gate-negative/load-ledger.jsonl` — 144,277 B，SHA256 `760975439790cbcecff2f9cb37fa298507cb3b3e071071395e3cf33078541c27`
- 锁/状态：无
- 独有证据逐条（类别 / 字节 / SHA256 前 16 位）：
    - `quota-gate-negative/load-ledger.jsonl` — temporary_ledger, 144,277 B, `760975439790cbce…`
    - `quota-gate-negative/c32-final-restart-seal-r13/runs/_fixture_control.json` — test_input, 4 B, `e3566b3a06430868…`
    - `quota-gate-negative/c32-final-restart-seal-r13/runs/regression-fixture/DECISION-FIXTURE.json` — test_input, 410 B, `42c7d5ee9ff45103…`
    - `quota-gate-negative/c32-final-restart-seal-r13/runs/regression-fixture/ENTRY-INDEX-FIXTURE.json` — test_input, 2,340 B, `3cbd7c699df51ce1…`
    - `quota-gate-negative/c32-final-restart-seal-r13/runs/regression-fixture/FINANCE-PACKET-FIXTURE.json` — test_input, 9,502 B, `9e207b1371fb662d…`
    - `quota-gate-negative/c32-final-restart-seal-r13/runs/regression-fixture/GRANT-FIXTURE.json` — test_input, 4,508 B, `e9d39f74c49fccad…`
    - `quota-gate-negative/c32-final-restart-seal-r13/runs/regression-fixture/REPLY-FIXTURE.json` — test_input, 395 B, `3c0fa3991efedbe9…`

## 拟移除的精确路径（**等待确认，本轮不执行**）

仅以下 12 个用例目录（或其共同父目录 `r13-build/fixtures`）会被移除：

- `workspace/routecache-opt-20261103-01a19fb2\r13-build\fixtures\close-live-helper`
- `workspace/routecache-opt-20261103-01a19fb2\r13-build\fixtures\close-pid-reused`
- `workspace/routecache-opt-20261103-01a19fb2\r13-build\fixtures\close-positive`
- `workspace/routecache-opt-20261103-01a19fb2\r13-build\fixtures\close-unreadable`
- `workspace/routecache-opt-20261103-01a19fb2\r13-build\fixtures\guard-states`
- `workspace/routecache-opt-20261103-01a19fb2\r13-build\fixtures\new-admin-failed`
- `workspace/routecache-opt-20261103-01a19fb2\r13-build\fixtures\new-authority-refused`
- `workspace/routecache-opt-20261103-01a19fb2\r13-build\fixtures\new-r12`
- `workspace/routecache-opt-20261103-01a19fb2\r13-build\fixtures\new-r13`
- `workspace/routecache-opt-20261103-01a19fb2\r13-build\fixtures\new-success`
- `workspace/routecache-opt-20261103-01a19fb2\r13-build\fixtures\old-r12`
- `workspace/routecache-opt-20261103-01a19fb2\r13-build\fixtures\quota-gate-negative`

**不在移除范围**：`r13-build` 下的脚本/报告/清单/回执、`c32-final-restart-seal-r13/runs` 下 R13 的 marker、实际批准、账本、失败日志与全部封包材料，R10/R12 的 18 个留存 VHD 与 18 个挂载点，以及归档区（17 根之外）的全部文件。

> 归档为无损 ZIP（含 152 个空目录）。已落盘恢复到隔离目录并逐文件核对路径、字节与 SHA256，全部一致；校验后仅删除本次生成的临时恢复副本。**移除原件需你明确回复确认**；确认前原件一直保留。
