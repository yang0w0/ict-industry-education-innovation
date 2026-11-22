# 逐文件清单：仅提案，未授权执行

本表每项的source、SHA、大小、使用/引用、恢复和风险均在file-plan.json/CSV中同值保存。gzip目标位于原有库存根内；当前均不存在。

## 1. gateway.stdout.log

- 原位：`workspace/aiperf-baseline-l3-c2-4096-20261103-100101\attempts\c4096-l3-memory\native\gateway.stdout.log`
- 原大小：243,144,225 B；allocated：243,146,752 B。

- 原SHA256：`2595c963ca76ec8e0876aac4929a3b63d3b684293c858d606235d191819ab16d`；FileID：1378888445:562949954114837；nlink=1。

- 使用/引用：未在定向reference-index中发现额外逐文件引用；原SHA256SUMS逐文件匹配；终态 `failed`。process/open-files与前后share0只读probe未见占用；不是永久无写者保证。

- 建议：批准后逐文件无损gzip封存并验证，再替换这一原件；本轮不执行。
- 归档目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v1\01-baseline-2595c963ca76-gateway.stdout.log.gz`

- 预计gzip：7,213,956 B；allocated上包络：7,217,152 B；gzip SHA256：`64a1127a3a1c21478c1682445a45143de910e5904f05df9de0b2ebfc0aaba45a`。

- 净节省：逻辑 235,930,269 B、allocated 235,929,600 B，保守取较小者 **235,929,600 B**；该文件生成阶段临时额外allocated≤7,217,152 B。

- 恢复：停止有关读取后独占新建原路径，流式解压并核对完整长度/SHA；不覆盖已有路径。见restore-map.json。

- 风险：旧plain-path读取器/旧SHA校验需要先恢复；不修改旧脚本、报告和manifest，不将失败状态改成成功。未来执行时若身份、占用、目标或压缩校验不符，保留原件并停下。

## 2. profile_export_raw.jsonl

- 原位：`workspace/aiperf-baseline-l3-c2-4096-20261103-100101\attempts\c0512-l3-heartbeat\artifacts\profile_export_raw.jsonl`
- 原大小：254,295,416 B；allocated：254,296,064 B。

- 原SHA256：`338a53614252fc930a4d332609c356c7986be362e2b12a16c36079d8d680a087`；FileID：1378888445:844424930824438；nlink=1。

- 使用/引用：本轮reference-index中的[0, 1, 2, 3, 4, 5, 6]；原SHA256SUMS逐文件匹配；终态 `failed`。process/open-files与前后share0只读probe未见占用；不是永久无写者保证。

- 建议：批准后逐文件无损gzip封存并验证，再替换这一原件；本轮不执行。
- 归档目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v1\02-baseline-338a53614252-profile_export_raw.jsonl.gz`

- 预计gzip：19,857,225 B；allocated上包络：19,857,408 B；gzip SHA256：`ba66459090e7c8c867b262207b5314a1ac05c2d1ec5ac8ad6ffcfc3ef17f2adc`。

- 净节省：逻辑 234,438,191 B、allocated 234,438,656 B，保守取较小者 **234,438,191 B**；该文件生成阶段临时额外allocated≤19,857,408 B。

- 恢复：停止有关读取后独占新建原路径，流式解压并核对完整长度/SHA；不覆盖已有路径。见restore-map.json。

- 风险：旧plain-path读取器/旧SHA校验需要先恢复；不修改旧脚本、报告和manifest，不将失败状态改成成功。未来执行时若身份、占用、目标或压缩校验不符，保留原件并停下。

## 3. gateway.stdout.log

- 原位：`workspace/aiperf-baseline-l3-c2-4096-20261103-100101\batches\c1024-l3\native\gateway.stdout.log`
- 原大小：237,134,283 B；allocated：237,137,920 B。

- 原SHA256：`0b075907762b4c2c0951153f6c3684edab7e259e47d9b792a3f0f62e905e33d9`；FileID：1378888445:562949954114218；nlink=1。

- 使用/引用：未在定向reference-index中发现额外逐文件引用；原SHA256SUMS逐文件匹配；终态 `complete`。process/open-files与前后share0只读probe未见占用；不是永久无写者保证。

- 建议：批准后逐文件无损gzip封存并验证，再替换这一原件；本轮不执行。
- 归档目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v1\03-baseline-0b075907762b-gateway.stdout.log.gz`

- 预计gzip：7,207,601 B；allocated上包络：7,208,960 B；gzip SHA256：`ca92247baf802c7b634cc9bd6820fef5d59e8b39e426385f66a5918269a31b81`。

- 净节省：逻辑 229,926,682 B、allocated 229,928,960 B，保守取较小者 **229,926,682 B**；该文件生成阶段临时额外allocated≤7,208,960 B。

- 恢复：停止有关读取后独占新建原路径，流式解压并核对完整长度/SHA；不覆盖已有路径。见restore-map.json。

- 风险：旧plain-path读取器/旧SHA校验需要先恢复；不修改旧脚本、报告和manifest，不将失败状态改成成功。未来执行时若身份、占用、目标或压缩校验不符，保留原件并停下。

## 4. profile_export_raw.jsonl

- 原位：`workspace/aiperf-baseline-l3-c2-4096-20261103-100101\batches\c2048-baseline\artifacts\profile_export_raw.jsonl`
- 原大小：236,426,524 B；allocated：236,429,312 B。

- 原SHA256：`9bc3cb2bfc0cdf25b9c80e62424e31696d333ca56f3d64b725218e25374caebc`；FileID：1378888445:844424930825151；nlink=1。

- 使用/引用：本轮reference-index中的[0, 1, 2, 3, 4, 5, 6]；原SHA256SUMS逐文件匹配；终态 `complete`。process/open-files与前后share0只读probe未见占用；不是永久无写者保证。

- 建议：批准后逐文件无损gzip封存并验证，再替换这一原件；本轮不执行。
- 归档目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v1\04-baseline-9bc3cb2bfc0c-profile_export_raw.jsonl.gz`

- 预计gzip：14,530,967 B；allocated上包络：14,532,608 B；gzip SHA256：`a4d8c1b41286e6fceda8f435b9b4f7d12e1c55ab9b24f077765a5a903c69ca82`。

- 净节省：逻辑 221,895,557 B、allocated 221,896,704 B，保守取较小者 **221,895,557 B**；该文件生成阶段临时额外allocated≤14,532,608 B。

- 恢复：停止有关读取后独占新建原路径，流式解压并核对完整长度/SHA；不覆盖已有路径。见restore-map.json。

- 风险：旧plain-path读取器/旧SHA校验需要先恢复；不修改旧脚本、报告和manifest，不将失败状态改成成功。未来执行时若身份、占用、目标或压缩校验不符，保留原件并停下。

## 5. profile_export_raw.jsonl

- 原位：`workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c4096-l3\artifacts\profile_export_raw.jsonl`
- 原大小：237,997,928 B；allocated：237,998,080 B。

- 原SHA256：`5eefdb86368cb8639ea208485a28ce86bec9fc54f5c6b10ca9c0fe1de113c12d`；FileID：1378888445:1407374884250113；nlink=1。

- 使用/引用：本轮reference-index中的[8, 9]；仅本轮SHA及终态window身份；没有旧逐文件seal；终态 `complete`。process/open-files与前后share0只读probe未见占用；不是永久无写者保证。

- 建议：批准后逐文件无损gzip封存并验证，再替换这一原件；本轮不执行。
- 归档目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v1\05-openloop-5eefdb86368c-profile_export_raw.jsonl.gz`

- 预计gzip：16,512,167 B；allocated上包络：16,515,072 B；gzip SHA256：`32315b87b5e66bff88228e848f49548813893323bf4458920c7931e4573fa677`。

- 净节省：逻辑 221,485,761 B、allocated 221,483,008 B，保守取较小者 **221,483,008 B**；该文件生成阶段临时额外allocated≤16,515,072 B。

- 恢复：停止有关读取后独占新建原路径，流式解压并核对完整长度/SHA；不覆盖已有路径。见restore-map.json。

- 风险：旧plain-path读取器/旧SHA校验需要先恢复；不修改旧脚本、报告和manifest，不将失败状态改成成功。未来执行时若身份、占用、目标或压缩校验不符，保留原件并停下。

## 6. profile_export_raw.jsonl

- 原位：`workspace/aiperf-baseline-l3-c2-4096-20261103-100101\batches\c0512-l3\artifacts\profile_export_raw.jsonl`
- 原大小：233,069,862 B；allocated：233,070,592 B。

- 原SHA256：`d135023fb3e2cc71e1a7e1cd254a5f58317233e306d6cb95927e93b5c7461ca4`；FileID：1378888445:4503599628063204；nlink=1。

- 使用/引用：本轮reference-index中的[0, 1, 2, 3, 4, 5, 6]；原SHA256SUMS逐文件匹配；终态 `complete`。process/open-files与前后share0只读probe未见占用；不是永久无写者保证。

- 建议：批准后逐文件无损gzip封存并验证，再替换这一原件；本轮不执行。
- 归档目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v1\06-baseline-d135023fb3e2-profile_export_raw.jsonl.gz`

- 预计gzip：17,965,883 B；allocated上包络：17,969,152 B；gzip SHA256：`eeda960ae36e21da4cc784ab7cea06bb7c585043ebf773b49dc6cb52de6601f9`。

- 净节省：逻辑 215,103,979 B、allocated 215,101,440 B，保守取较小者 **215,101,440 B**；该文件生成阶段临时额外allocated≤17,969,152 B。

- 恢复：停止有关读取后独占新建原路径，流式解压并核对完整长度/SHA；不覆盖已有路径。见restore-map.json。

- 风险：旧plain-path读取器/旧SHA校验需要先恢复；不修改旧脚本、报告和manifest，不将失败状态改成成功。未来执行时若身份、占用、目标或压缩校验不符，保留原件并停下。

## 7. profile_export_raw.jsonl

- 原位：`workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c2048-baseline\artifacts\profile_export_raw.jsonl`
- 原大小：227,209,265 B；allocated：227,213,312 B。

- 原SHA256：`d8ca3df2a5ad10448d9e279df0db192e7a46be3c21aa5beda7155fd627a81883`；FileID：1378888445:844424930828210；nlink=1。

- 使用/引用：本轮reference-index中的[8, 9]；仅本轮SHA及终态window身份；没有旧逐文件seal；终态 `complete`。process/open-files与前后share0只读probe未见占用；不是永久无写者保证。

- 建议：批准后逐文件无损gzip封存并验证，再替换这一原件；本轮不执行。
- 归档目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v1\07-openloop-d8ca3df2a5ad-profile_export_raw.jsonl.gz`

- 预计gzip：13,240,877 B；allocated上包络：13,242,368 B；gzip SHA256：`45ea30125de69bef90894f45366e9dd0a2f858304e96dceef8b20010d7913fdf`。

- 净节省：逻辑 213,968,388 B、allocated 213,970,944 B，保守取较小者 **213,968,388 B**；该文件生成阶段临时额外allocated≤13,242,368 B。

- 恢复：停止有关读取后独占新建原路径，流式解压并核对完整长度/SHA；不覆盖已有路径。见restore-map.json。

- 风险：旧plain-path读取器/旧SHA校验需要先恢复；不修改旧脚本、报告和manifest，不将失败状态改成成功。未来执行时若身份、占用、目标或压缩校验不符，保留原件并停下。

## 8. profile_export.jsonl

- 原位：`workspace/aiperf-baseline-l3-c2-4096-20261103-100101\attempts\c0512-l3-heartbeat\artifacts\profile_export.jsonl`
- 原大小：232,858,517 B；allocated：232,861,696 B。

- 原SHA256：`0b71d03612bb47ed33d1fc08c3bab29d32f66694e99e33fcc7e14d663dcd4f1c`；FileID：1378888445:562949954113755；nlink=1。

- 使用/引用：未在定向reference-index中发现额外逐文件引用；原SHA256SUMS逐文件匹配；终态 `failed`。process/open-files与前后share0只读probe未见占用；不是永久无写者保证。

- 建议：批准后逐文件无损gzip封存并验证，再替换这一原件；本轮不执行。
- 归档目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v1\08-baseline-0b71d03612bb-profile_export.jsonl.gz`

- 预计gzip：21,403,175 B；allocated上包络：21,405,696 B；gzip SHA256：`73db2c63fd78fe8b0d8d4bf13129b81d1a09c7cef2241fcfcac8aff673b75702`。

- 净节省：逻辑 211,455,342 B、allocated 211,456,000 B，保守取较小者 **211,455,342 B**；该文件生成阶段临时额外allocated≤21,405,696 B。

- 恢复：停止有关读取后独占新建原路径，流式解压并核对完整长度/SHA；不覆盖已有路径。见restore-map.json。

- 风险：旧plain-path读取器/旧SHA校验需要先恢复；不修改旧脚本、报告和manifest，不将失败状态改成成功。未来执行时若身份、占用、目标或压缩校验不符，保留原件并停下。

## 9. profile_export.jsonl

- 原位：`workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c4096-baseline\artifacts\profile_export.jsonl`
- 原大小：236,990,725 B；allocated：236,994,560 B。

- 原SHA256：`5f8406bb1c6f69edef621254fefa2b77656ab400f3e6919a81d71cb392016269`；FileID：1378888445:562949954117878；nlink=1。

- 使用/引用：未在定向reference-index中发现额外逐文件引用；仅本轮SHA及终态window身份；没有旧逐文件seal；终态 `complete`。process/open-files与前后share0只读probe未见占用；不是永久无写者保证。

- 建议：批准后逐文件无损gzip封存并验证，再替换这一原件；本轮不执行。
- 归档目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v1\09-openloop-5f8406bb1c6f-profile_export.jsonl.gz`

- 预计gzip：25,819,248 B；allocated上包络：25,821,184 B；gzip SHA256：`a68ed5a7e7970ed6e8e4ea0b8cf524a606205c927e66ff652d46cfa90e392ddd`。

- 净节省：逻辑 211,171,477 B、allocated 211,173,376 B，保守取较小者 **211,171,477 B**；该文件生成阶段临时额外allocated≤25,821,184 B。

- 恢复：停止有关读取后独占新建原路径，流式解压并核对完整长度/SHA；不覆盖已有路径。见restore-map.json。

- 风险：旧plain-path读取器/旧SHA校验需要先恢复；不修改旧脚本、报告和manifest，不将失败状态改成成功。未来执行时若身份、占用、目标或压缩校验不符，保留原件并停下。

## 10. profile_export.jsonl

- 原位：`workspace/aiperf-baseline-l3-c2-4096-20261103-100101\attempts\c4096-baseline-unbounded\artifacts\profile_export.jsonl`
- 原大小：238,329,687 B；allocated：238,329,856 B。

- 原SHA256：`9430c1450001a3e9bfe5e67c88af2fe8195da49f072592a322057b533c743a97`；FileID：1378888445:562949954114751；nlink=1。

- 使用/引用：未在定向reference-index中发现额外逐文件引用；原SHA256SUMS逐文件匹配；终态 `complete`。process/open-files与前后share0只读probe未见占用；不是永久无写者保证。

- 建议：批准后逐文件无损gzip封存并验证，再替换这一原件；本轮不执行。
- 归档目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v1\10-baseline-9430c1450001-profile_export.jsonl.gz`

- 预计gzip：27,618,706 B；allocated上包络：27,619,328 B；gzip SHA256：`d44c4c4a0d0bdc493c81436ed811f46c35eb2e6692ed76ec14e20d2ce4fff467`。

- 净节省：逻辑 210,710,981 B、allocated 210,710,528 B，保守取较小者 **210,710,528 B**；该文件生成阶段临时额外allocated≤27,619,328 B。

- 恢复：停止有关读取后独占新建原路径，流式解压并核对完整长度/SHA；不覆盖已有路径。见restore-map.json。

- 风险：旧plain-path读取器/旧SHA校验需要先恢复；不修改旧脚本、报告和manifest，不将失败状态改成成功。未来执行时若身份、占用、目标或压缩校验不符，保留原件并停下。

## 11. profile_export.jsonl

- 原位：`workspace/aiperf-baseline-l3-c2-4096-20261103-100101\batches\c4096-baseline\artifacts\profile_export.jsonl`
- 原大小：237,467,262 B；allocated：237,469,696 B。

- 原SHA256：`f3dc51c8ddd94bff041432930f466e9f0be7efba031bfb2a5215580add2cd122`；FileID：1378888445:562949954115080；nlink=1。

- 使用/引用：未在定向reference-index中发现额外逐文件引用；原SHA256SUMS逐文件匹配；终态 `complete`。process/open-files与前后share0只读probe未见占用；不是永久无写者保证。

- 建议：批准后逐文件无损gzip封存并验证，再替换这一原件；本轮不执行。
- 归档目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v1\11-baseline-f3dc51c8ddd9-profile_export.jsonl.gz`

- 预计gzip：27,556,778 B；allocated上包络：27,557,888 B；gzip SHA256：`23ab17dd1c3a59bfd04576326f7b305c6a5776e5cb57ab3c37d7ed40c37d4a42`。

- 净节省：逻辑 209,910,484 B、allocated 209,911,808 B，保守取较小者 **209,910,484 B**；该文件生成阶段临时额外allocated≤27,557,888 B。

- 恢复：停止有关读取后独占新建原路径，流式解压并核对完整长度/SHA；不覆盖已有路径。见restore-map.json。

- 风险：旧plain-path读取器/旧SHA校验需要先恢复；不修改旧脚本、报告和manifest，不将失败状态改成成功。未来执行时若身份、占用、目标或压缩校验不符，保留原件并停下。

## 12. profile_export.jsonl

- 原位：`workspace/aiperf-baseline-l3-c2-4096-20261103-100101\batches\c0512-l3\artifacts\profile_export.jsonl`
- 原大小：210,466,719 B；allocated：210,468,864 B。

- 原SHA256：`f02e4f72b47b436c0adad1dd9cbab8b40f238bef370738856f63808a0d74cfd4`；FileID：1378888445:562949954114046；nlink=1。

- 使用/引用：未在定向reference-index中发现额外逐文件引用；原SHA256SUMS逐文件匹配；终态 `complete`。process/open-files与前后share0只读probe未见占用；不是永久无写者保证。

- 建议：批准后逐文件无损gzip封存并验证，再替换这一原件；本轮不执行。
- 归档目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v1\12-baseline-f02e4f72b47b-profile_export.jsonl.gz`

- 预计gzip：19,286,463 B；allocated上包络：19,288,064 B；gzip SHA256：`95da0ff2af1963bb1b80e22bafec54cbe8d48adb5fb7d03e64c79cec608b3996`。

- 净节省：逻辑 191,180,256 B、allocated 191,180,800 B，保守取较小者 **191,180,256 B**；该文件生成阶段临时额外allocated≤19,288,064 B。

- 恢复：停止有关读取后独占新建原路径，流式解压并核对完整长度/SHA；不覆盖已有路径。见restore-map.json。

- 风险：旧plain-path读取器/旧SHA校验需要先恢复；不修改旧脚本、报告和manifest，不将失败状态改成成功。未来执行时若身份、占用、目标或压缩校验不符，保留原件并停下。

## 13. gateway.stdout.log

- 原位：`workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c4096-l3\native\gateway.stdout.log`
- 原大小：134,975,780 B；allocated：134,979,584 B。

- 原SHA256：`e504b464ef89fa5fc93e9a0c1e0e777aed6b0d4df65671d4f57e042f8bc4e94d`；FileID：1378888445:562949954117984；nlink=1。

- 使用/引用：未在定向reference-index中发现额外逐文件引用；仅本轮SHA及终态window身份；没有旧逐文件seal；终态 `complete`。process/open-files与前后share0只读probe未见占用；不是永久无写者保证。

- 建议：批准后逐文件无损gzip封存并验证，再替换这一原件；本轮不执行。
- 归档目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v1\13-openloop-e504b464ef89-gateway.stdout.log.gz`

- 预计gzip：5,740,106 B；allocated上包络：5,742,592 B；gzip SHA256：`33943040c1849b82898d3764bb669ec8df1cb5218b977a9346605f29a0b8973a`。

- 净节省：逻辑 129,235,674 B、allocated 129,236,992 B，保守取较小者 **129,235,674 B**；该文件生成阶段临时额外allocated≤5,742,592 B。

- 恢复：停止有关读取后独占新建原路径，流式解压并核对完整长度/SHA；不覆盖已有路径。见restore-map.json。

- 风险：旧plain-path读取器/旧SHA校验需要先恢复；不修改旧脚本、报告和manifest，不将失败状态改成成功。未来执行时若身份、占用、目标或压缩校验不符，保留原件并停下。

## 14. gateway.stdout.log

- 原位：`workspace/aiperf-baseline-l3-c2-4096-20261103-100101\attempts\c0512-l3-heartbeat\native\gateway.stdout.log`
- 原大小：132,175,834 B；allocated：132,177,920 B。

- 原SHA256：`c8b2ae8d435cb82c16efab48b9e81bc8a2258ad7b5b4c57f9eea21e0c0136df0`；FileID：1378888445:562949954113645；nlink=1。

- 使用/引用：未在定向reference-index中发现额外逐文件引用；原SHA256SUMS逐文件匹配；终态 `failed`。process/open-files与前后share0只读probe未见占用；不是永久无写者保证。

- 建议：批准后逐文件无损gzip封存并验证，再替换这一原件；本轮不执行。
- 归档目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v1\14-baseline-c8b2ae8d435c-gateway.stdout.log.gz`

- 预计gzip：4,750,714 B；allocated上包络：4,751,360 B；gzip SHA256：`ddebcf955269c5ff9bae9103fd0bbce6595b644c8311a61e33c9978d49ad4c32`。

- 净节省：逻辑 127,425,120 B、allocated 127,426,560 B，保守取较小者 **127,425,120 B**；该文件生成阶段临时额外allocated≤4,751,360 B。

- 恢复：停止有关读取后独占新建原路径，流式解压并核对完整长度/SHA；不覆盖已有路径。见restore-map.json。

- 风险：旧plain-path读取器/旧SHA校验需要先恢复；不修改旧脚本、报告和manifest，不将失败状态改成成功。未来执行时若身份、占用、目标或压缩校验不符，保留原件并停下。

## 15. profile_export_raw.jsonl

- 原位：`workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c2048-l3\artifacts\profile_export_raw.jsonl`
- 原大小：134,429,761 B；allocated：134,430,720 B。

- 原SHA256：`b0e42e056e369f1b05782dcf73bba1ad7d913c67462d072652f96120c0315990`；FileID：1378888445:2814749767802943；nlink=1。

- 使用/引用：本轮reference-index中的[8, 9]；仅本轮SHA及终态window身份；没有旧逐文件seal；终态 `complete`。process/open-files与前后share0只读probe未见占用；不是永久无写者保证。

- 建议：批准后逐文件无损gzip封存并验证，再替换这一原件；本轮不执行。
- 归档目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v1\15-openloop-b0e42e056e36-profile_export_raw.jsonl.gz`

- 预计gzip：9,235,487 B；allocated上包络：9,236,480 B；gzip SHA256：`3f56ad9738793919b21b7d777eb48baa58b11926447003ccf5fa251571060fb6`。

- 净节省：逻辑 125,194,274 B、allocated 125,194,240 B，保守取较小者 **125,194,240 B**；该文件生成阶段临时额外allocated≤9,236,480 B。

- 恢复：停止有关读取后独占新建原路径，流式解压并核对完整长度/SHA；不覆盖已有路径。见restore-map.json。

- 风险：旧plain-path读取器/旧SHA校验需要先恢复；不修改旧脚本、报告和manifest，不将失败状态改成成功。未来执行时若身份、占用、目标或压缩校验不符，保留原件并停下。

## 16. gateway.stdout.log

- 原位：`workspace/aiperf-baseline-l3-c2-4096-20261103-100101\batches\c0512-l3\native\gateway.stdout.log`
- 原大小：121,955,045 B；allocated：121,958,400 B。

- 原SHA256：`d62c987bbd4f05cb4ddbe35e5b2daf51c0ee8682143b3b892bc073c207828cec`；FileID：1378888445:562949954113936；nlink=1。

- 使用/引用：未在定向reference-index中发现额外逐文件引用；原SHA256SUMS逐文件匹配；终态 `complete`。process/open-files与前后share0只读probe未见占用；不是永久无写者保证。

- 建议：批准后逐文件无损gzip封存并验证，再替换这一原件；本轮不执行。
- 归档目标：`workspace/routecache-opt-20261103-01a19fb2\evidence-archives\online-epochs-space-v1\16-baseline-d62c987bbd4f-gateway.stdout.log.gz`

- 预计gzip：4,397,923 B；allocated上包络：4,399,104 B；gzip SHA256：`05168ff67c5a24f9f6a84f8a9e3659712ed54fe09c8b02ae8dcf90d7ce9bf0a8`。

- 净节省：逻辑 117,557,122 B、allocated 117,559,296 B，保守取较小者 **117,557,122 B**；该文件生成阶段临时额外allocated≤4,399,104 B。

- 恢复：停止有关读取后独占新建原路径，流式解压并核对完整长度/SHA；不覆盖已有路径。见restore-map.json。

- 风险：旧plain-path读取器/旧SHA校验需要先恢复；不修改旧脚本、报告和manifest，不将失败状态改成成功。未来执行时若身份、占用、目标或压缩校验不符，保留原件并停下。
