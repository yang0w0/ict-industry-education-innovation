# 准入回执note模板更正说明

原resource-admission.json的note沿用旧模板：`Stable memory is skipped after an independent storage failure.` 此句不适用于本次实际结果，原回执保持不改。

本次空间门通过：22735435178 + 2924431086 = 25659866264 B，低于24GiB门25769803776 B，余109937512 B。

本次实际执行稳定内存准入：首样本14158188544 B < 要求14495514624 B，缺337326080 B；stable_memory_samples共1条、stable_seconds为0.0，按首样本不达标立即停止，未完成30秒检查。唯一实际失败项prearm_stable_memory。应以原verdict、stable_memory_samples及数值证据为准。

ABBA四臂均NOT_RUN，未预留、未发压、未扣账；本说明不授权重试或追加实验。
