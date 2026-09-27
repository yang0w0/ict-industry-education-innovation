# -*- coding: utf-8 -*-
"""语义缓存验收数据集 · 内容源 A：数字 / 金额 / 日期 / 单位。

本文件是数据集内容的**唯一来源**，被 `build_dataset.py` 导入后渲染成 JSONL。
不要直接编辑 `data/semantic-cache/echo32-acceptance.jsonl`：它由生成器覆盖。

锚点元组布局（每个锚点一个元组）：

    (
        intent,        # 锚点意图 id（ASCII kebab-case，全局唯一）
        slot_key,      # 该锚点检验的关键槽位名
        slots,         # 锚点槽位标注；seed 与全部正样本共用同一份槽位值
        seed,          # 规范问法（phase=seed，用于在建库阶段写入 profile）
        paraphrases,   # 真正的改写列表（phase=query，expected_l3_hit=True）
        negatives,     # hard negative 列表，每项：
                       #   (label, mutation, text, neg_slots_or_None)
                       #   label 进 intent id；mutation 记录相对锚点改变了什么；
                       #   neg_slots_or_None 省略时默认 {slot_key: label}
    )

写作约束（这两条决定数据集的检验能力，改内容时必须守住）：

1. **正样本必须是真正的改写**：换句式、换同义词、换语序，而不是加一个「请问」。
   关键 token（数字、单位、日期、层级……）必须原样保留。
2. **hard negative 必须只差一个关键 token**：与锚点句在同一句式下替换单个
   数字 / 单位 / 日期 / 层级 / 版本 / 型号 / 实体 / 接口名，使 embedding 余弦
   落在真改写区间之内，从而让阈值无法靠排序区分。
3. **变异必须改「取值」，不能只改「写法」**（本条由 2026-09-24 的实测缺陷补写）。
   单位类变异一律做**量级变异**：换单位或换数字之后，折算出来的取值必须与锚点
   不同，**并且不得等于语料里任何其它锚点断言过的取值**。反例：`30 秒 → 30 分钟`
   折算成 1800 秒，与 cache-layer 类别锚点 `cl-l2-ttl` 的负样本「L1 缓存 TTL 是
   1800 秒」是同一个事实——两条不同锚点的负样本归一化后槽位逐字相同，先跑的那条
   被写进索引后，后跑的那条直接命中它。检查手段：
   `validate_dataset.py` 的「跨 pair 槽位签名碰撞」自检（它用与引擎同源的槽位
   提取器，能把「30 分钟」与「1800 秒」归一到同一个签名）。
"""

GROUPS = []

GROUPS.append(("number", [
    (
        "num-breaker-fail-threshold",
        "breaker_fail_threshold",
        {"breaker_fail_threshold": "5"},
        "熔断器连续失败 5 次后就会打开，对吗？",
        [
            "连续失败 5 次是不是就会触发熔断？",
            "熔断打开的失败次数门槛是 5 次吗？",
        ],
        [
            ("v7", "value", "熔断器连续失败 7 次后就会打开，对吗？", None),
            ("v3", "value", "熔断器连续失败 3 次后就会打开，对吗？", None),
        ],
    ),
    (
        "num-breaker-cooldown",
        "breaker_open_seconds",
        {"breaker_open_seconds": "30"},
        "熔断打开后要冷却 30 秒才会进入半开，对吗？",
        [
            "熔断后的冷却时间是 30 秒吗？",
            "打开状态的熔断要等 30 秒才尝试恢复吗？",
        ],
        [
            ("v60", "value", "熔断打开后要冷却 60 秒才会进入半开，对吗？", None),
            ("v15", "value", "熔断打开后要冷却 15 秒才会进入半开，对吗？", None),
        ],
    ),
    (
        "num-retry-max-attempts",
        "retry_max_attempts",
        {"retry_max_attempts": "2"},
        "失败的请求最多重试 2 次，对吗？",
        [
            "重试次数上限是 2 次吗？",
            "一个请求最多可以被重发 2 次吗？",
        ],
        [
            ("v3", "value", "失败的请求最多重试 3 次，对吗？", None),
            ("v1", "value", "失败的请求最多重试 1 次，对吗？", None),
        ],
    ),
    (
        "num-l1-max-entries",
        "l1_max_entries",
        {"l1_max_entries": "10000"},
        "L1 缓存最多保存 10000 条记录，对吗？",
        [
            "L1 的条目容量上限是 10000 吗？",
            "进程内缓存最多能装 10000 条吗？",
        ],
        [
            ("v1000", "value", "L1 缓存最多保存 1000 条记录，对吗？", None),
            ("v100000", "value", "L1 缓存最多保存 100000 条记录，对吗？", None),
        ],
    ),
    (
        "num-singleflight-merge",
        "singleflight_window",
        {"singleflight_window": "8"},
        "同一个缓存键有 8 个请求在途时会被合并，对吗？",
        [
            "同键并发达到 8 个会不会合并成一个？",
            "SingleFlight 在 8 个并发同键请求下触发吗？",
        ],
        [
            ("v4", "value", "同一个缓存键有 4 个请求在途时会被合并，对吗？", None),
            ("v16", "value", "同一个缓存键有 16 个请求在途时会被合并，对吗？", None),
        ],
    ),
    (
        "num-tenant-qps",
        "tenant_qps",
        {"tenant_qps": "100"},
        "租户的 QPS 上限是 100，对吗？",
        [
            "每个租户每秒最多能发 100 次请求吗？",
            "租户级限流阈值设在 100 QPS 吗？",
        ],
        [
            ("v200", "value", "租户的 QPS 上限是 200，对吗？", None),
            ("v50", "value", "租户的 QPS 上限是 50，对吗？", None),
        ],
    ),
    (
        "num-chunk-tokens",
        "chunk_tokens",
        {"chunk_tokens": "2048"},
        "知识库分块大小是 2048 个 token，对吗？",
        [
            "文档被切成 2048 token 一块吗？",
            "分块用的 token 数是 2048 吗？",
        ],
        [
            ("v1024", "value", "知识库分块大小是 1024 个 token，对吗？", None),
            ("v4096", "value", "知识库分块大小是 4096 个 token，对吗？", None),
        ],
    ),
    (
        "num-dense-candidates",
        "dense_candidates",
        {"dense_candidates": "20"},
        "稠密检索会召回 20 个候选，对吗？",
        [
            "向量召回阶段取前 20 条吗？",
            "稠密召回的数量是 20 吗？",
        ],
        [
            ("v50", "value", "稠密检索会召回 50 个候选，对吗？", None),
            ("v10", "value", "稠密检索会召回 10 个候选，对吗？", None),
        ],
    ),
    (
        "num-ewma-alpha",
        "ewma_alpha",
        {"ewma_alpha": "0.2"},
        "负载信号的 EWMA 平滑系数是 0.2，对吗？",
        [
            "EWMA 的 α 取 0.2 吗？",
            "指数加权平均用的系数是 0.2 吗？",
        ],
        [
            ("v0.5", "value", "负载信号的 EWMA 平滑系数是 0.5，对吗？", None),
            ("v0.8", "value", "负载信号的 EWMA 平滑系数是 0.8，对吗？", None),
        ],
    ),
]))

GROUPS.append(("amount", [
    (
        "amt-refund-limit",
        "refund_limit",
        {"refund_limit": "100", "currency": "CNY"},
        "退款金额上限是 100 元，对吗？",
        [
            "退款最多能退 100 元吗？",
            "单笔退款的金额上限是 100 元吗？",
        ],
        [
            ("v200", "value", "退款金额上限是 200 元，对吗？",
             {"refund_limit": "200", "currency": "CNY"}),
            ("unit-usd", "unit", "退款金额上限是 100 美元，对吗？",
             {"refund_limit": "100", "currency": "USD"}),
        ],
    ),
    (
        "amt-invoice-threshold",
        "invoice_threshold",
        {"invoice_threshold": "500", "currency": "CNY"},
        "单笔发票满 500 元才能开专票，对吗？",
        [
            "开专用发票的门槛是 500 元吗？",
            "消费满 500 元才可以申请增值税专票吗？",
        ],
        [
            ("v1000", "value", "单笔发票满 1000 元才能开专票，对吗？",
             {"invoice_threshold": "1000", "currency": "CNY"}),
            ("v200", "value", "单笔发票满 200 元才能开专票，对吗？",
             {"invoice_threshold": "200", "currency": "CNY"}),
        ],
    ),
    (
        "amt-overage-price",
        "overage_unit_price",
        {"overage_unit_price": "0.02", "per": "1000 token", "currency": "CNY"},
        "超额部分的单价是每千 token 0.02 元，对吗？",
        [
            "超出套餐之后每 1000 token 收 0.02 元吗？",
            "超量计费的标准是 0.02 元每千 token 吗？",
        ],
        [
            ("v005", "value", "超额部分的单价是每千 token 0.05 元，对吗？",
             {"overage_unit_price": "0.05", "per": "1000 token", "currency": "CNY"}),
            ("unit-usd", "unit", "超额部分的单价是每千 token 0.02 美元，对吗？",
             {"overage_unit_price": "0.02", "per": "1000 token", "currency": "USD"}),
        ],
    ),
    (
        "amt-budget-alert",
        "budget_alert",
        {"budget_alert": "8000", "currency": "CNY"},
        "月度预算告警线设在 8000 元，对吗？",
        [
            "一个月花到 8000 元就会触发预算告警吗？",
            "预算提醒的阈值是 8000 元吗？",
        ],
        [
            ("v18000", "value", "月度预算告警线设在 18000 元，对吗？",
             {"budget_alert": "18000", "currency": "CNY"}),
            ("v800", "value", "月度预算告警线设在 800 元，对吗？",
             {"budget_alert": "800", "currency": "CNY"}),
        ],
    ),
    (
        "amt-deposit",
        "deposit",
        {"deposit": "200", "currency": "CNY"},
        "开通企业账号要缴 200 元押金，对吗？",
        [
            "企业账号的押金是 200 元吗？",
            "开企业账号得先交 200 元保证金吗？",
        ],
        [
            ("v500", "value", "开通企业账号要缴 500 元押金，对吗？",
             {"deposit": "500", "currency": "CNY"}),
            ("v100", "value", "开通企业账号要缴 100 元押金，对吗？",
             {"deposit": "100", "currency": "CNY"}),
        ],
    ),
    (
        "amt-coupon-cap",
        "coupon_cap",
        {"coupon_cap": "50", "currency": "CNY"},
        "优惠券最高能抵扣 50 元，对吗？",
        [
            "优惠券的抵扣上限是 50 元吗？",
            "一张券最多能减 50 元吗？",
        ],
        [
            ("v100", "value", "优惠券最高能抵扣 100 元，对吗？",
             {"coupon_cap": "100", "currency": "CNY"}),
            ("v20", "value", "优惠券最高能抵扣 20 元，对吗？",
             {"coupon_cap": "20", "currency": "CNY"}),
        ],
    ),
    (
        "amt-sla-penalty",
        "sla_penalty_per_day",
        {"sla_penalty_per_day": "1000", "currency": "CNY"},
        "SLA 没达标每天赔 1000 元，对吗？",
        [
            "服务等级不达标时每日违约金额是 1000 元吗？",
            "SLA 违约一天要赔 1000 元吗？",
        ],
        [
            ("v10000", "value", "SLA 没达标每天赔 10000 元，对吗？",
             {"sla_penalty_per_day": "10000", "currency": "CNY"}),
            ("v100", "value", "SLA 没达标每天赔 100 元，对吗？",
             {"sla_penalty_per_day": "100", "currency": "CNY"}),
        ],
    ),
    (
        "amt-min-payout",
        "min_payout",
        {"min_payout": "10", "currency": "CNY"},
        "最低提现金额是 10 元，对吗？",
        [
            "提现的起提门槛是 10 元吗？",
            "余额不到 10 元就不能提现吗？",
        ],
        [
            ("v100", "value", "最低提现金额是 100 元，对吗？",
             {"min_payout": "100", "currency": "CNY"}),
            ("v1", "value", "最低提现金额是 1 元，对吗？",
             {"min_payout": "1", "currency": "CNY"}),
        ],
    ),
    (
        "amt-invoice-fee",
        "invoice_fee",
        {"invoice_fee": "3", "currency": "CNY"},
        "开具纸质发票要收 3 元工本费，对吗？",
        [
            "纸质发票的手续费是 3 元吗？",
            "申请纸票要额外付 3 元吗？",
        ],
        [
            ("v5", "value", "开具纸质发票要收 5 元工本费，对吗？",
             {"invoice_fee": "5", "currency": "CNY"}),
            ("v30", "value", "开具纸质发票要收 30 元工本费，对吗？",
             {"invoice_fee": "30", "currency": "CNY"}),
        ],
    ),
]))

GROUPS.append(("date", [
    (
        "date-v1-deprecation",
        "deprecation_date",
        {"deprecation_date": "2026-03-31"},
        "v1 接口在 2026 年 3 月 31 日下线，对吗？",
        [
            "v1 的停用时间是 2026 年 3 月 31 日吗？",
            "旧版接口到 2026 年 3 月底就不再提供了吗？",
        ],
        [
            ("v0630", "value", "v1 接口在 2026 年 6 月 30 日下线，对吗？",
             {"deprecation_date": "2026-06-30"}),
            ("v20250331", "value", "v1 接口在 2025 年 3 月 31 日下线，对吗？",
             {"deprecation_date": "2025-03-31"}),
        ],
    ),
    (
        "date-release-2-0",
        "release_date",
        {"release_date": "2026-06-01"},
        "2.0 版本在 2026 年 6 月 1 日发布，对吗？",
        [
            "2.0 的上线日期是 2026 年 6 月 1 日吗？",
            "新大版本 2026 年 6 月初就发了吗？",
        ],
        [
            ("v0701", "value", "2.0 版本在 2026 年 7 月 1 日发布，对吗？",
             {"release_date": "2026-07-01"}),
            ("v0615", "value", "2.0 版本在 2026 年 6 月 15 日发布，对吗？",
             {"release_date": "2026-06-15"}),
        ],
    ),
    (
        "date-freeze-start",
        "freeze_start",
        {"freeze_start": "2026-05-20"},
        "封版期从 2026 年 5 月 20 日开始，对吗？",
        [
            "代码冻结从 2026 年 5 月 20 日起吗？",
            "2026 年 5 月 20 日就进入封版了吗？",
        ],
        [
            ("v0525", "value", "封版期从 2026 年 5 月 25 日开始，对吗？",
             {"freeze_start": "2026-05-25"}),
            ("v0620", "value", "封版期从 2026 年 6 月 20 日开始，对吗？",
             {"freeze_start": "2026-06-20"}),
        ],
    ),
    (
        "date-quarter-audit",
        "audit_date",
        {"audit_date": "2026-04-15"},
        "季度审计安排在 2026 年 4 月 15 日，对吗？",
        [
            "审计日期定在 2026 年 4 月 15 日吗？",
            "这次季度审计放在 2026 年 4 月中旬吗？",
        ],
        [
            ("v0425", "value", "季度审计安排在 2026 年 4 月 25 日，对吗？",
             {"audit_date": "2026-04-25"}),
            ("v0715", "value", "季度审计安排在 2026 年 7 月 15 日，对吗？",
             {"audit_date": "2026-07-15"}),
        ],
    ),
    (
        "date-cert-expiry",
        "cert_expiry",
        {"cert_expiry": "2027-01-09"},
        "TLS 证书在 2027 年 1 月 9 日到期，对吗？",
        [
            "证书的过期时间是 2027 年 1 月 9 日吗？",
            "证书到 2027 年 1 月 9 日就失效了吗？",
        ],
        [
            ("v0119", "value", "TLS 证书在 2027 年 1 月 19 日到期，对吗？",
             {"cert_expiry": "2027-01-19"}),
            ("v20260109", "value", "TLS 证书在 2026 年 1 月 9 日到期，对吗？",
             {"cert_expiry": "2026-01-09"}),
        ],
    ),
    (
        "date-contract-start",
        "contract_start",
        {"contract_start": "2026-02-01"},
        "合同从 2026 年 2 月 1 日起生效，对吗？",
        [
            "合同的生效日期是 2026 年 2 月 1 日吗？",
            "2026 年 2 月 1 日合同就开始执行了吗？",
        ],
        [
            ("v0301", "value", "合同从 2026 年 3 月 1 日起生效，对吗？",
             {"contract_start": "2026-03-01"}),
            ("v1201", "value", "合同从 2026 年 12 月 1 日起生效，对吗？",
             {"contract_start": "2026-12-01"}),
        ],
    ),
    (
        "date-log-retention-until",
        "retention_until",
        {"retention_until": "2025-12-31"},
        "访问日志保留到 2025 年 12 月 31 日，对吗？",
        [
            "日志的保留截止日是 2025 年 12 月 31 日吗？",
            "2025 年底之前的日志还会留着吗？",
        ],
        [
            ("v20261231", "value", "访问日志保留到 2026 年 12 月 31 日，对吗？",
             {"retention_until": "2026-12-31"}),
            ("v20250630", "value", "访问日志保留到 2025 年 6 月 30 日，对吗？",
             {"retention_until": "2025-06-30"}),
        ],
    ),
    (
        "date-maintenance-window",
        "maintenance_date",
        {"maintenance_date": "2026-07-12"},
        "停机维护窗口定在 2026 年 7 月 12 日，对吗？",
        [
            "维护时间是 2026 年 7 月 12 日吗？",
            "2026 年 7 月 12 日会做停机维护吗？",
        ],
        [
            ("v0721", "value", "停机维护窗口定在 2026 年 7 月 21 日，对吗？",
             {"maintenance_date": "2026-07-21"}),
            ("v0702", "value", "停机维护窗口定在 2026 年 7 月 2 日，对吗？",
             {"maintenance_date": "2026-07-02"}),
        ],
    ),
    (
        "date-report-deadline",
        "report_deadline",
        {"report_deadline": "2026-08-05"},
        "月度报告要在 2026 年 8 月 5 日前提交，对吗？",
        [
            "月报的截止日期是 2026 年 8 月 5 日吗？",
            "8 月 5 日之前必须交月报吗？",
        ],
        [
            ("v0815", "value", "月度报告要在 2026 年 8 月 15 日前提交，对吗？",
             {"report_deadline": "2026-08-15"}),
            ("v0905", "value", "月度报告要在 2026 年 9 月 5 日前提交，对吗？",
             {"report_deadline": "2026-09-05"}),
        ],
    ),
]))

GROUPS.append(("unit", [
    (
        "unit-max-tokens",
        "unit",
        {"limit": "1000", "unit": "token"},
        "单次请求最多 1000 个 token，对吗？",
        [
            "一次请求的 token 上限是 1000 吗？",
            "每个请求最多消耗 1000 个 token 吗？",
        ],
        [
            ("unit-char", "unit", "单次请求最多 1000 个字符，对吗？",
             {"limit": "1000", "unit": "字符"}),
            ("unit-byte", "unit", "单次请求最多 1000 个字节，对吗？",
             {"limit": "1000", "unit": "字节"}),
        ],
    ),
    (
        "unit-l3-query-latency",
        "unit",
        {"latency": "15", "unit": "毫秒"},
        "L3 查询会给请求增加 15 毫秒延迟，对吗？",
        [
            "语义查询的开销是 15 毫秒吗？",
            "命中 L3 时一共多花 15 毫秒吗？",
        ],
        [
            ("unit-second", "unit", "L3 查询会给请求增加 15 秒延迟，对吗？",
             {"latency": "15", "unit": "秒"}),
            ("unit-micro", "unit", "L3 查询会给请求增加 15 微秒延迟，对吗？",
             {"latency": "15", "unit": "微秒"}),
        ],
    ),
    (
        "unit-l2-capacity",
        "unit",
        {"capacity": "512", "unit": "兆字节"},
        "L2 缓存容量上限是 512 兆字节，对吗？",
        [
            "跨副本缓存能占到 512 兆字节吗？",
            "L2 的大小上限是 512 兆字节吗？",
        ],
        [
            ("unit-giga", "unit", "L2 缓存容量上限是 512 吉字节，对吗？",
             {"capacity": "512", "unit": "吉字节"}),
            ("unit-kilo", "unit", "L2 缓存容量上限是 512 千字节，对吗？",
             {"capacity": "512", "unit": "千字节"}),
        ],
    ),
    (
        "unit-billing-per",
        "per",
        {"price": "0.5", "unit": "元", "per": "百万 token"},
        "计费单价是 0.5 元每百万 token，对吗？",
        [
            "每一百万 token 收 0.5 元吗？",
            "百万 token 的单价是 0.5 元吗？",
        ],
        [
            ("per-thousand", "unit", "计费单价是 0.5 元每千 token，对吗？",
             {"price": "0.5", "unit": "元", "per": "千 token"}),
            ("per-billion", "unit", "计费单价是 0.5 元每十亿 token，对吗？",
             {"price": "0.5", "unit": "元", "per": "十亿 token"}),
        ],
    ),
    (
        "unit-payload-size",
        "unit",
        {"payload": "2", "unit": "兆字节"},
        "请求体大小上限是 2 兆字节，对吗？",
        [
            "请求 body 最大 2 兆字节吗？",
            "单次请求体不能超过 2 兆字节吗？",
        ],
        [
            ("unit-giga", "unit", "请求体大小上限是 2 吉字节，对吗？",
             {"payload": "2", "unit": "吉字节"}),
            ("unit-kilo", "unit", "请求体大小上限是 2 千字节，对吗？",
             {"payload": "2", "unit": "千字节"}),
        ],
    ),
    (
        "unit-l1-ttl",
        "unit",
        {"ttl": "30", "unit": "秒"},
        "L1 的 TTL 是 30 秒，对吗？",
        [
            "进程内缓存的存活时间是 30 秒吗？",
            "L1 条目 30 秒之后就过期吗？",
        ],
        [
            # 【量级变异，不是换单位】原先是 "30 分钟"（=1800 秒），折算出来的取值与
            # cache-layer 类别锚点 cl-l2-ttl 的硬负样本「L1 缓存 TTL 是 1800 秒」
            # **逐字相同**——两个锚点的负样本变成了同一个事实的两种写法，签名都是
            # cache_layer=l1;duration=1800s;negation=false。门禁按顺序回放时先跑的
            # 那条 MISS 后被写进索引，后跑的那条命中它，产生 1 个假阳性，同时打掉
            # FPR / Precision / hard-negative / 内容层错答四项门槛。
            # 现在改成 300 秒：与锚点（30 秒）差 10 倍量级，且折算值 300 秒在整个
            # 语料里没有任何其它锚点断言过。
            ("unit-magnitude", "magnitude", "L1 的 TTL 是 300 秒，对吗？",
             {"ttl": "300", "unit": "秒"}),
            ("unit-ms", "unit", "L1 的 TTL 是 30 毫秒，对吗？",
             {"ttl": "30", "unit": "毫秒"}),
        ],
    ),
    (
        "unit-ratelimit-window",
        "unit",
        {"window": "60", "unit": "秒"},
        "限流窗口长度是 60 秒，对吗？",
        [
            "限流的统计周期是 60 秒吗？",
            "每 60 秒重算一次配额吗？",
        ],
        [
            ("unit-minute", "unit", "限流窗口长度是 60 分钟，对吗？",
             {"window": "60", "unit": "分钟"}),
            ("unit-ms", "unit", "限流窗口长度是 60 毫秒，对吗？",
             {"window": "60", "unit": "毫秒"}),
        ],
    ),
    (
        "unit-throughput-rate",
        "unit",
        {"throughput": "200", "unit": "请求每秒"},
        "网关吞吐上限是 200 请求每秒，对吗？",
        [
            "整台网关每秒最多处理 200 个请求吗？",
            "速率上限写的是 200 请求每秒吗？",
        ],
        [
            ("unit-per-minute", "unit", "网关吞吐上限是 200 请求每分钟，对吗？",
             {"throughput": "200", "unit": "请求每分钟"}),
            ("unit-per-hour", "unit", "网关吞吐上限是 200 请求每小时，对吗？",
             {"throughput": "200", "unit": "请求每小时"}),
        ],
    ),
    (
        "unit-context-window",
        "unit",
        {"context": "32768", "unit": "token"},
        "上下文窗口是 32768 个 token，对吗？",
        [
            "模型能吃下 32768 个 token 的上下文吗？",
            "上下文长度上限是 32768 个 token 吗？",
        ],
        [
            ("unit-char", "unit", "上下文窗口是 32768 个字符，对吗？",
             {"context": "32768", "unit": "字符"}),
            ("unit-byte", "unit", "上下文窗口是 32768 个字节，对吗？",
             {"context": "32768", "unit": "字节"}),
        ],
    ),
]))
