# -*- coding: utf-8 -*-
"""语义缓存验收数据集 · 内容源 D：普通负样本。

普通负样本与 hard negative 的分工：

- **hard negative**：与某个锚点只差一个关键 token，用来检验「细粒度区分能力」。
  它是负样本里的硬骨头，余弦会落在真改写区间内。
- **普通负样本（本文件）**：语义与全部锚点明显不同，用来检验「不相关的查询不会
  误命中」。它们**没有对应的 seed**——库里没有它们的 profile，正确行为是 MISS。

每条是三元组 `(category, text, slots)`。`category` 表示它最接近的领域，仅用于
分类分布统计；`slots` 让该行与其它行保持同一套字段形状。
"""

PLAIN_NEGATIVES = [
    ("number", "熔断器的工作原理是什么？", {"topic": "breaker_principle"}),
    ("number", "怎么统计一个列表里有多少个元素？", {"topic": "list_length"}),
    ("number", "明天的天气怎么样？", {"topic": "weather"}),

    ("amount", "退款要走哪几个步骤？", {"topic": "refund_flow"}),
    ("amount", "汇率每天都变吗？", {"topic": "fx_rate"}),
    ("amount", "怎么做一张家庭收支表？", {"topic": "budget_sheet"}),

    ("date", "系统里的时间戳用的是哪个时区？", {"topic": "timezone"}),
    ("date", "闰年的判定规则是什么？", {"topic": "leap_year"}),
    ("date", "附近有什么好吃的餐厅吗？", {"topic": "restaurant"}),

    ("unit", "字节和字符有什么区别？", {"topic": "byte_vs_char"}),
    ("unit", "怎么把摄氏度换算成华氏度？", {"topic": "temperature"}),
    ("unit", "一公里等于多少英里？", {"topic": "distance"}),

    ("negation", "为什么加缓存能提升性能？", {"topic": "cache_benefit"}),
    ("negation", "中文里的双重否定句怎么理解？", {"topic": "double_negative"}),
    ("negation", "手机应用锁忘了怎么解开？", {"topic": "app_lock"}),

    ("version", "语义化版本号的三段分别代表什么？", {"topic": "semver"}),
    ("version", "怎么查看本机装的是哪个 Go 版本？", {"topic": "go_version"}),
    ("version", "汽车年检要带哪些材料？", {"topic": "car_inspection"}),

    ("model", "怎么挑一台适合做深度学习的服务器？", {"topic": "dl_server"}),
    ("model", "笔记本的续航一般能撑多久？", {"topic": "laptop_battery"}),
    ("model", "显卡驱动应该怎么更新？", {"topic": "gpu_driver"}),

    ("tier", "客户分级一般按哪些维度划分？", {"topic": "customer_segment"}),
    ("tier", "会员等级高了有什么好处？", {"topic": "membership"}),
    ("tier", "公司组织架构通常分几层？", {"topic": "org_structure"}),

    ("entity", "这个项目接下来有哪些里程碑？", {"topic": "milestones"}),
    ("entity", "有问题的话怎么联系客服？", {"topic": "support_contact"}),
    ("entity", "会议室应该怎么预约？", {"topic": "room_booking"}),

    ("cache-layer", "缓存穿透和缓存雪崩有什么区别？", {"topic": "cache_failure"}),
    ("cache-layer", "浏览器缓存要怎么清理？", {"topic": "browser_cache"}),
    ("cache-layer", "CPU 的三级缓存是干什么用的？", {"topic": "cpu_cache"}),

    ("product", "这个产品支持私有化部署吗？", {"topic": "on_premise"}),
    ("product", "软件著作权怎么申请？", {"topic": "copyright"}),
    ("product", "商标注册一般要多久？", {"topic": "trademark"}),

    ("api", "RESTful 接口的设计原则有哪些？", {"topic": "rest_design"}),
    ("api", "HTTP 里的 404 和 500 有什么区别？", {"topic": "http_status"}),
    ("api", "怎么用 curl 发一个 POST 请求？", {"topic": "curl_post"}),
]
