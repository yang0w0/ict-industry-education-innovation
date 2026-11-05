#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""语义缓存验收数据集校验器（M14 · tools/semantic-dataset）。

**默认只读**：不联网、不写文件，只对数据集做结构体检并打印统计。
唯一的例外是显式的 `--write-golden`（重新生成槽位口径黄金锚点），它不会在
正常校验路径上被触发。

    python tools/semantic-dataset/validate_dataset.py
    python tools/semantic-dataset/validate_dataset.py --dataset <路径> --json <摘要输出路径>

它校验的是一份**已生成的文件**，因此不 import `dataset_source_*`：即使有人手工
改了 JSONL，这里也能独立发现结构走样（是否与生成器漂移由 `build_dataset.py --check` 判断）。

除了字段形状与标注一致性，它还做一项**语料自检**：用与引擎同源的槽位提取器把每句
提问归一化成「槽位签名」，找出**签名完全相同、跨 pair、且 `expected_answer_id` 不同**
的条目，再逐个配对判定它到底是哪一种情况：

- **真缺陷（error）**：两行在谈同一件事，两个锚点却声明了语义不同的答案。这才是
  「同一个主张被写成两个互相矛盾的样本」，会让引擎先跑的那条被写进索引、后跑的那条
  命中它，产生假阳性并打掉内容层门槛。
- **签名粒度造成的固有重叠（warning）**：两行只是槽位签名碰巧相同，主题并不相同
  （例如「退款金额上限是 100 元」与「开通企业账号要缴 100 元押金」都归一化成
  `amount=100cny;negation=false`）。它们不是缺陷。
- **同一事实的重复覆盖（warning）**：两行主题相同，但两个锚点声明的答案在语义上
  也是同一件事的两种写法（例如「L1 缓存 TTL 是 30 秒」与「L1 的 TTL 是 30 秒」）。
  这属于数据冗余，不是「答案不同」的矛盾。

区分依据、阈值标定、以及它为什么不是「把 error 降级成 warning 蒙混过关」，见
`check_slot_signature_collisions` 的注释；判据本身由 `check_topic_rule_self_test`
在每次校验时自检（含一个取自真实历史缺陷的回归用例），退化成恒 warning 会直接失败。

**移植漂移**：本文件的槽位提取器是 M8 `internal/cache/semantic.go` 里 `extractSlots`
的**只读移植**（`tools/` 不得 import `internal/*`）。M8 改槽位口径时必须同步本文件与
`slot_signature_golden.json`，否则这里的碰撞判定会与引擎硬门失配。详见
`docs/interfaces/tooling.md` 的「槽位口径移植与漂移约束」。

退出码：0 = 通过（可能带 warning）；1 = 发现结构问题或真缺陷；2 = 参数或文件读取有问题。
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

CALIBRATION = "calibration"
TEST = "test"
PHASES = ("seed", "query")
VARIANTS = ("seed", "paraphrase", "hard_negative", "plain_negative")

# seed 建 profile、paraphrase 应当命中，其余都是必须 MISS 的负样本。
EXPECTED_HIT_BY_VARIANT = {
    "seed": False,
    "paraphrase": True,
    "hard_negative": False,
    "plain_negative": False,
}

ROW_FIELDS = [
    "id",
    "phase",
    "expected_l3_hit",
    "intent_id",
    "pair_id",
    "category",
    "split",
    "variant",
    "slot_key",
    "slots",
    "expected_answer_id",
    "confusable_with",
    "mutation",
    "changed_slots",
    "messages",
]

CATEGORY_ORDER = [
    "number",
    "amount",
    "date",
    "unit",
    "negation",
    "version",
    "model",
    "tier",
    "entity",
    "cache-layer",
    "product",
    "api",
]


# ===========================================================================
# 归一化槽位签名（只读移植自 M8 的 `extractSlots`）
# ===========================================================================
#
# 为什么要这份移植：M8 在 `internal/cache/semantic.go` 里把每句提问解析成**类型化
# 槽位**（数量 / 时长 / 层级 / 版本 / 实体 …），两张槽位签名相同的句子在引擎眼里
# 是**同一个主张**，硬门放行，剩下的只能靠相似度阈值区分。数据集若同时声明
# 「这两句的答案不同」，就是在要求一个不可能完成的任务：实测
# `tst-unit-l1-ttl-n-unit-minute`（L1 的 TTL 是 30 分钟）与
# `tst-cl-l2-ttl-n-l1`（L1 缓存 TTL 是 1800 秒）签名逐字相同——`canonicalDuration`
# 把 30 分钟折算成了 1800 秒。门禁按数据集顺序回放，先跑的那条 MISS 之后被写进
# 索引，后跑的那条直接命中它，产生 1 个假阳性，并同时打掉 FPR / Precision /
# hard-negative / 内容层错答四项门槛。**那是标注缺陷，不是判定缺陷。**
#
# 为什么是复制而不是 import：`tools/` 不得依赖 `internal/*`（本模块工具必须能独立
# 构建运行；见 docs/interfaces/tooling.md 的禁止事项 1）。代价是**M8 改槽位口径时
# 本文件必须同步**，所以这里按 Go 实现逐条对齐，而不是「大致等价」。
#
# 对齐口径里的两处刻意行为：
#   1. 正则一律用 `re.ASCII`——Go 的 `\b` / `\d` / `\w` 都是 ASCII 语义，而 Python
#      默认是 Unicode 语义；不加这个标志，「L1」这样的词元会被汉字粘成同一个词。
#      所有正则只使用**显式字符类**写汉字范围，未使用 `\p{Han}`（Python 不支持）。
#      `\p{Han}` 的 BMP 部分（U+3400–U+4DBF、U+4E00–U+9FFF）在这里一一列出；
#      U+F900–U+FAFF 的兼容汉字不含于本数据集，未列出。
#   2. `negationAssertion` 里 Go 用**字节**下标去查 `slotTimeWordBefore/After`：
#      `text[loc0-1:loc1]` 与 `text[loc0:loc1+1]` 都从汉字中间切开，永远不可能等于
#      词表里的完整中文词。也就是说那两张跳过表在 Go 里**恒不命中**，「小时 /
#      超时 / 时间」里的「时」照样被当成断言边界。此处忠实复刻该行为（见
#      `_negation_assertion` 的注释），而不是「修好」它——本文件的职责是镜像
#      引擎的实际口径，不是改进引擎。

_HAN_BMP = r"\u4e00-\u9fff\u3400-\u4dbf"

_SLOT_ATOM_RE = re.compile(
    r"(?P<date>\d{4}\s*[-/年]\s*\d{1,2}\s*[-/月]\s*\d{1,2}\s*日?)"
    r"|(?P<clock>\d{1,2}\s*[:：]\s*\d{1,2})"
    r"|(?P<clockcn>(?:上午|下午|凌晨|中午|晚上|早上)?\s*\d{1,2}\s*点(?:\s*\d{1,2}\s*分)?)"
    r"|(?P<amount>\d+(?:\.\d+)?\s*(?:元|块钱|人民币|美元|美金|欧元|日元|港币|usd|cny|rmb|eur|jpy|hkd|\$|＄|￥))"
    r"|(?P<percent>\d+(?:\.\d+)?\s*%)"
    r"|(?P<duration>\d+(?:\.\d+)?\s*(?:毫秒|微秒|纳秒|皮秒|秒钟|秒|分钟|小时|天|周|个月"
    r"|ms|msec|us|\u00b5s|ns|sec|secs|second|seconds|min|mins|minute|minutes"
    r"|hr|hrs|hour|hours|day|days|s|h|d))"
    r"|(?P<version>\b(?:版本|version|ver|v)\s*\.?\s*\d+(?:\.\d+)*\b)"
    r"|(?P<semver>\b\d+(?:\.\d+){1,3}\b)"
    r"|(?P<layer>\bl[1-4]\b)"
    r"|(?P<path>/(?:[a-z0-9][a-z0-9._-]*/)*[a-z0-9][a-z0-9._-]*)"
    r"|(?P<token>(?:[a-z][a-z0-9._+#-]*|[0-9][0-9._+#-]*[a-z][a-z0-9._+#-]*))"
    r"|(?P<number>\d+(?:\.\d+)?)",
    re.IGNORECASE | re.ASCII,
)

# 命名分组按出现顺序排列：Go 取「第一个参与匹配的分组」，这里等价地取组号最小者。
_SLOT_ATOM_GROUPS = sorted(_SLOT_ATOM_RE.groupindex.items(), key=lambda kv: kv[1])

_SLOT_UNIT_RE = re.compile(
    r"^\s*(?:个|条|项|只|种|次|份|张|名|位|台|块|行|页|节|层|轮|遍)?\s*"
    r"([a-z]{1,12}|[" + _HAN_BMP + r"]{1,4})",
    re.IGNORECASE | re.ASCII,
)

_SLOT_AMOUNT_CCY_RE = re.compile(
    r"^\s*(\d+(?:\.\d+)?)\s*(元|块钱|人民币|美元|美金|欧元|日元|港币"
    r"|usd|cny|rmb|eur|jpy|hkd|\$|＄|￥)\s*$",
    re.IGNORECASE | re.ASCII,
)

_SLOT_DURATION_RE = re.compile(
    r"^\s*(\d+(?:\.\d+)?)\s*(毫秒|微秒|纳秒|皮秒|秒钟|秒|分钟|小时|天|周|个月"
    r"|ms|msec|us|\u00b5s|ns|sec|secs|second|seconds|min|mins|minute|minutes"
    r"|hr|hrs|hour|hours|day|days|s|h|d)\s*$",
    re.IGNORECASE | re.ASCII,
)

_SLOT_VERSION_RE = re.compile(
    r"^\s*(?:版本|version|ver|v)\s*\.?\s*(\d+(?:\.\d+)*)\s*$", re.IGNORECASE | re.ASCII
)
_SLOT_SEMVER_RE = re.compile(r"\d+(?:\.\d+)*", re.ASCII)
_SLOT_NUMBER_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)", re.ASCII)
_SLOT_DATE_PARTS_RE = re.compile(r"(\d{1,4})\D+(\d{1,2})\D+(\d{1,2})", re.ASCII)
_SLOT_CLOCK_PARTS_RE = re.compile(r"(\d{1,2})\s*[:：]\s*(\d{1,2})", re.ASCII)
_SLOT_CLOCK_CN_RE = re.compile(r"(\d{1,2})\s*点(?:\s*(\d{1,2})\s*分)?", re.ASCII)

_SLOT_LEVEL_RE = re.compile(r"第[一二三四]级|[一二三四]级|两道")
_SLOT_LAYER_LEVEL_TERM = {"第一级": "l1", "第二级": "l2", "第三级": "l3", "第四级": "l4"}
_SLOT_TIER_LEVEL_TERM = {"一级": "一级", "二级": "二级", "三级": "三级", "四级": "四级", "两道": "二级"}
_SLOT_LAYER_WORD_RE = re.compile(r"进程内|本地内存|跨副本|跨实例|分布式")
_SLOT_LAYER_WORD_TERM = {"进程内": "l1", "本地内存": "l1", "跨副本": "l2", "跨实例": "l2", "分布式": "l2"}
_SLOT_MAGNITUDE_RE = re.compile(r"千万|百万|十亿|百亿|万亿|亿|万|千|兆|吉")
_SLOT_MAGNITUDE_TERM = {
    "千万": "10000000", "百万": "1000000", "十亿": "1000000000", "百亿": "10000000000",
    "万亿": "1000000000000", "亿": "100000000", "万": "10000", "千": "1000",
    "兆": "1000000", "吉": "1000000000",
}
_SLOT_RATE_RE = re.compile(r"每秒|每分钟|每小时|每天|每周|每月")
_SLOT_RATE_TERM = {"每秒": "秒", "每分钟": "分", "每小时": "时", "每天": "天", "每周": "周", "每月": "月"}
_SLOT_QUANTIFIER_RE = re.compile(
    r"第一个|首块|首个|唯一|单一|单独|少量|少数|部分|个别|一次|一遍"
    r"|全部|所有|全量|全都|一律|任何|任意|完整|总是|始终|从不|绝不|只|仅"
)
_SLOT_QUANTIFIER_TERM = {
    "只": "only", "仅": "only", "唯一": "only", "单一": "only", "单独": "only",
    "少量": "some", "少数": "some", "部分": "some", "个别": "some",
    "首块": "first", "首个": "first", "第一个": "first",
    "一次": "once", "一遍": "once",
    "全部": "all", "所有": "all", "全量": "all", "全都": "all", "一律": "all",
    "任何": "any", "任意": "any",
    "完整": "complete",
    "总是": "always", "始终": "always",
    "从不": "never", "绝不": "never",
}
_SLOT_SEQUENCE_CUE_RE = re.compile(r"先|再|然后|之后|接着|依次|顺序|第一步|第二步")
_SLOT_ASSERTION_BOUNDARY_RE = re.compile(r"的话|情况下|前提下|状态下|时")

_SLOT_NEGATION_EN_RE = re.compile(
    r"\b(?:not|no|never|without|cannot|can't|don't|doesn't|didn't|won't|isn't|aren't"
    r"|shouldn't|wouldn't|couldn't|nor|none|nothing|neither|disable|disabled"
    r"|disallow|disallowed|ignore|ignores|ignored|excluding|exclude|excluded|except"
    r"|skip|skipped|avoid|avoids|avoided|prevent|prevents|prevented|forbid|forbidden"
    r"|reject|rejects|rejected|deny|denies|denied|off|false)\b",
    re.IGNORECASE | re.ASCII,
)
_SLOT_NEGATION_CN_CHAR_RE = re.compile(r"[不无未非没否]")
_SLOT_NEGATION_CN_SKIP = {
    "非常", "不但", "不仅", "不失", "无论", "无关",
    "无线", "无数", "是否", "未来", "未免", "无偿",
}

_SEMANTIC_UNIT_TERMS = {
    "token": "token", "tokens": "token", "令牌": "token",
    "char": "字符", "chars": "字符", "character": "字符", "characters": "字符",
    "字符": "字符", "字": "字符",
    "byte": "字节", "bytes": "字节", "字节": "字节",
    "word": "词", "words": "词", "词": "词",
    "kb": "kb", "mb": "mb", "gb": "gb", "tb": "tb", "pb": "pb",
    "qps": "qps", "rps": "rps", "tps": "tps", "iops": "iops",
    "req": "请求", "reqs": "请求", "request": "请求", "requests": "请求", "请求": "请求",
    "query": "查询", "queries": "查询", "查询": "查询",
    "conn": "连接", "connection": "连接", "connections": "连接", "连接": "连接",
    "row": "行", "rows": "行", "行": "行", "line": "行", "lines": "行",
    "item": "条", "items": "条", "record": "条", "records": "条", "条": "条",
    "page": "页", "pages": "页", "页": "页",
    "file": "文件", "files": "文件", "文件": "文件",
    "sample": "样本", "samples": "样本", "样本": "样本",
    "epoch": "轮", "epochs": "轮", "轮": "轮", "遍": "遍",
    "batch": "批次", "batches": "批次", "批次": "批次",
    "step": "步", "steps": "步", "步": "步",
    "shard": "分片", "shards": "分片", "分片": "分片",
    "core": "核", "cores": "核", "核": "核",
    "gpu": "gpu", "gpus": "gpu", "npu": "npu",
    "node": "节点", "nodes": "节点", "节点": "节点",
    "instance": "实例", "instances": "实例", "实例": "实例",
    "replica": "副本", "replicas": "副本", "副本": "副本",
    "thread": "线程", "threads": "线程", "线程": "线程",
    "dim": "维度", "dims": "维度", "dimension": "维度", "dimensions": "维度", "维度": "维度",
    "vector": "向量", "vectors": "向量", "向量": "向量",
    "层": "层", "级": "级", "台": "台", "块": "块", "节": "节", "项": "项",
    "种": "种", "只": "只", "名": "名", "位": "位", "张": "张", "份": "份",
}

_SEMANTIC_TECH_STOPWORDS = {
    "ai", "api", "cdn", "ci", "cli", "cpu", "csv", "db",
    "dns", "ewma", "gpu", "grpc", "html", "http", "https",
    "id", "iops", "ip", "json", "k8s", "l1", "l2", "l3",
    "l4", "llm", "mcp", "ml", "npu", "ocr", "os", "pdf",
    "pprof", "qps", "rag", "ram", "rest", "rom", "rps",
    "rsa", "sdk", "sla", "sql", "sse", "ssl", "tls",
    "tpot", "ttft", "ttl", "ui", "url", "uri", "utc",
    "vm", "xml", "yaml",
}

_SEMANTIC_MODEL_SYNONYMS = {
    "万兆": "10gbps", "千兆": "1gbps", "百兆": "100mbps",
    "机械硬盘": "hdd", "机械盘": "hdd",
}

_SEMANTIC_PRODUCT_NAMES = {
    "gateway": "gateway", "routecache": "routecache", "maas": "maas",
    "maas-smart-gateway": "maas-smart-gateway",
    "vllm-server": "vllm-server", "mock-backend": "mock-backend", "tgi-server": "tgi-server",
}

_SEMANTIC_TIER_NAMES = {
    "p0": "p0", "p1": "p1", "p2": "p2", "p3": "p3",
    "trace": "trace", "debug": "debug", "info": "info", "warn": "warn",
    "warning": "warn", "error": "error", "fatal": "fatal",
    "金牌": "金牌", "银牌": "银牌", "铜牌": "铜牌",
}

_SEMANTIC_ENTITY_TERMS = {
    "qdrant": ("qdrant",), "redis": ("redis",), "milvus": ("milvus",),
    "华东": ("华东",), "华北": ("华北",), "华南": ("华南",),
    "英伟达": ("英伟达",), "华为": ("华为",), "寒武纪": ("寒武纪",),
    "张伟": ("张伟",), "李娜": ("李娜",), "王强": ("王强",), "陈静": ("陈静",),
    "赵敏": ("赵敏",), "孙磊": ("孙磊",), "周涛": ("周涛",),
}

_DURATION_SCALE = {
    "毫秒": 0.001, "ms": 0.001, "msec": 0.001,
    "微秒": 0.000001, "us": 0.000001, "\u00b5s": 0.000001,
    "纳秒": 0.000000001, "ns": 0.000000001,
    "皮秒": 0.000000000001,
    "秒钟": 1.0, "秒": 1.0, "sec": 1.0, "secs": 1.0, "second": 1.0, "seconds": 1.0, "s": 1.0,
    "分钟": 60.0, "min": 60.0, "mins": 60.0, "minute": 60.0, "minutes": 60.0,
    "小时": 3600.0, "hr": 3600.0, "hrs": 3600.0, "hour": 3600.0, "hours": 3600.0, "h": 3600.0,
    "天": 86400.0, "day": 86400.0, "days": 86400.0, "d": 86400.0,
    "周": 604800.0, "个月": 2592000.0,
}

_CCY_TERM = {
    "元": "cny", "块钱": "cny", "人民币": "cny", "cny": "cny", "rmb": "cny", "￥": "cny",
    "美元": "usd", "美金": "usd", "usd": "usd", "$": "usd", "＄": "usd",
    "欧元": "eur", "eur": "eur",
    "日元": "jpy", "jpy": "jpy",
    "港币": "hkd", "hkd": "hkd",
}


def _format_float(value: float) -> str:
    """等价于 Go 的 `strconv.FormatFloat(v, 'f', -1, 64)`（不含指数、最短十进制）。"""
    if value == 0:
        return "0"
    if value == int(value) and abs(value) < 1e16:
        return str(int(value))
    text = repr(value)
    if "e" in text or "E" in text:
        text = ("%.15f" % value).rstrip("0").rstrip(".")
    return text or "0"


def _canonical_number(value: str) -> str:
    match = _SLOT_NUMBER_RE.match(value)
    if not match:
        return value.strip()
    try:
        return _format_float(float(match.group(1)))
    except ValueError:
        return match.group(1)


def _canonical_amount(value: str) -> str:
    match = _SLOT_AMOUNT_CCY_RE.match(value)
    if not match:
        return value.strip()
    ccy = match.group(2).lower()
    return _canonical_number(match.group(1)) + _CCY_TERM.get(ccy, ccy)


def _canonical_duration(value: str) -> str:
    """把时长折算成秒。**这一句就是本缺陷的根因**：「30 分钟」与「1800 秒」等价。"""
    match = _SLOT_DURATION_RE.match(value)
    if not match:
        return value.strip()
    try:
        amount = float(match.group(1))
    except ValueError:
        return value.strip()
    scale = _DURATION_SCALE.get(match.group(2).lower(), 1.0)
    # 以纳秒为粒度取整，避免 15 微秒被浮点误差写成 0.0000149999…
    return _format_float(round(amount * scale * 1e9) / 1e9) + "s"


def _canonical_version(value: str) -> str:
    match = _SLOT_SEMVER_RE.search(value.strip())
    if not match:
        return value.strip()
    parts = match.group(0).split(".")
    while len(parts) > 1 and parts[-1] == "0":
        parts = parts[:-1]
    return "v" + ".".join(parts)


def _canonical_date(value: str) -> str:
    match = _SLOT_DATE_PARTS_RE.search(value)
    if not match:
        return value.strip()
    return "%s-%02d-%02d" % (match.group(1), int(match.group(2)), int(match.group(3)))


def _canonical_clock(value: str) -> str:
    hour = minute = 0
    match = _SLOT_CLOCK_PARTS_RE.search(value)
    if match:
        hour, minute = int(match.group(1)), int(match.group(2))
    else:
        match = _SLOT_CLOCK_CN_RE.search(value)
        if not match:
            return value.strip()
        hour = int(match.group(1))
        if match.group(2):
            minute = int(match.group(2))
        if "下午" in value or "晚上" in value:
            if hour < 12:
                hour += 12
        elif "中午" in value and hour < 11:
            hour += 12
    return "%02d:%02d" % (hour, minute)


def _unit_after(text: str, end: int) -> str:
    """数字之后紧跟的计量单位；不在词表里的词一律不算（避免假冲突）。"""
    if end <= 0 or end >= len(text):
        return ""
    match = _SLOT_UNIT_RE.match(text[end:])
    if not match:
        return ""
    word = match.group(1).strip().lower()
    for size in range(len(word), 0, -1):
        canonical = _SEMANTIC_UNIT_TERMS.get(word[:size])
        if canonical is not None:
            return canonical
    return ""


def _is_ascii_word(text: str) -> bool:
    return all(ord(ch) < 128 for ch in text)


def _ascii_word_char(ch: str) -> bool:
    return ch == "_" or ("0" <= ch <= "9") or ("a" <= ch <= "z") or ("A" <= ch <= "Z")


def _contains_term(text: str, term: str) -> bool:
    """ASCII 词做词边界匹配；中文词直接子串匹配（中文没有空格分词）。"""
    if not term:
        return False
    if not _is_ascii_word(term):
        return term in text
    index = 0
    while index < len(text):
        at = text.find(term, index)
        if at < 0:
            return False
        end = at + len(term)
        before_ok = at == 0 or not _ascii_word_char(text[at - 1])
        after_ok = end == len(text) or not _ascii_word_char(text[end])
        if before_ok and after_ok:
            return True
        index = at + 1
    return False


def _classify_latin_token(raw: str, lower: str) -> tuple[str, str]:
    """拉丁词元是否算「关键取值」。判据刻意保守：普通英文词不参与硬门。"""
    if len(lower) < 2:
        return "", ""
    if lower in _SEMANTIC_TECH_STOPWORDS:
        return "", ""
    if lower in _SEMANTIC_TIER_NAMES:
        return "tier", _SEMANTIC_TIER_NAMES[lower]
    if lower in _SEMANTIC_PRODUCT_NAMES:
        return "product", _SEMANTIC_PRODUCT_NAMES[lower]
    if lower.endswith("_"):
        # routecache_ / MAAS_GATEWAY_：命名空间前缀，大小写是语义的一部分。
        return "product", raw
    has_digit = has_letter = has_inner_upper = False
    for index, ch in enumerate(raw):
        if "0" <= ch <= "9":
            has_digit = True
        elif "a" <= ch <= "z":
            has_letter = True
        elif "A" <= ch <= "Z":
            has_letter = True
            if index > 0:
                has_inner_upper = True
    if has_digit and has_letter:
        return "model", lower
    if has_inner_upper:
        return "model", lower
    if has_letter and any(ch in lower for ch in "-._+#"):
        return "model", lower
    return "", ""


def _negation_cn(text: str) -> bool:
    for match in _SLOT_NEGATION_CN_CHAR_RE.finditer(text):
        start, end = match.start(), match.end()
        following = text[end] if end < len(text) else ""
        if following == "":
            return True
        negator = text[start]
        previous = text[start - 1] if start > 0 else ""
        # 「是不是…」「会不会…」是 A-不-A 疑问句式，不是否定主张。
        if negator == "不" and following == previous and following in ("是", "会"):
            continue
        # 否定字后紧跟这些字时不含否定语义（非常、不但、是否…）。两个方向都查。
        if negator + following in _SLOT_NEGATION_CN_SKIP:
            continue
        if previous + negator in _SLOT_NEGATION_CN_SKIP:
            continue
        return True
    return False


def _negation_assertion(text: str) -> str:
    """截出「被主张的内容」：条件从句之后的才是断言。

    Go 用**字节**下标查 `slotTimeWordBefore/After`，切片从汉字中间切开，永远不等于
    词表里的完整中文词，所以那两张表在实践中恒不命中。这里如实复刻：不对「时」做
    任何跳过判断。
    """
    boundary = 0
    for match in _SLOT_ASSERTION_BOUNDARY_RE.finditer(text):
        if match.end() > boundary:
            boundary = match.end()
    if boundary == 0:
        return text
    rest = text[boundary:].strip()
    if len(rest) >= 2:
        return rest
    return text


def _negation_value(lower: str) -> str:
    assertion = _negation_assertion(lower)
    if _SLOT_NEGATION_EN_RE.search(assertion) or _negation_cn(assertion):
        return "true"
    return "false"


def extract_slots(text: str) -> dict:
    """返回类型化的关键槽位；同类型多值按排序去重后以 "|" 连接，negation 永远存在。"""
    lower = text.lower()
    sets: dict[str, set] = {}
    layers: list = []

    def add(kind: str, value: str) -> None:
        if not value:
            return
        sets.setdefault(kind, set()).add(value)

    def add_layer(at: int, value: str) -> None:
        if not value:
            return
        add("cache_layer", value)
        layers.append((at, value))

    latin: list = []
    for match in _SLOT_ATOM_RE.finditer(text):
        kind = ""
        for name, group in _SLOT_ATOM_GROUPS:
            if match.start(group) >= 0:
                kind = name
                break
        raw = match.group(0)
        value = raw.lower()
        if kind == "date":
            add("date", _canonical_date(value))
        elif kind in ("clock", "clockcn"):
            add("clock", _canonical_clock(value))
        elif kind == "amount":
            add("amount", _canonical_amount(value))
        elif kind == "percent":
            add("percent", _canonical_number(value) + "%")
        elif kind == "duration":
            add("duration", _canonical_duration(value))
        elif kind in ("version", "semver"):
            add("version", _canonical_version(value))
        elif kind == "layer":
            add_layer(match.start(), value.strip())
        elif kind == "path":
            if len(value) >= 5:
                add("endpoint", value.rstrip("."))
        elif kind == "token":
            trimmed = raw.rstrip(".")
            if trimmed:
                latin.append((trimmed, trimmed.lower()))
        elif kind == "number":
            add("quantity", _canonical_number(value))
            add("unit", _unit_after(lower, match.end()))

    # 中文修饰类槽位（无词边界，单独扫描）。
    for match in _SLOT_LEVEL_RE.finditer(lower):
        hit = match.group(0)
        if hit.startswith("第"):
            add_layer(match.start(), _SLOT_LAYER_LEVEL_TERM.get(hit, ""))
        else:
            add("tier", _SLOT_TIER_LEVEL_TERM.get(hit, ""))
    for match in _SLOT_LAYER_WORD_RE.finditer(lower):
        add_layer(match.start(), _SLOT_LAYER_WORD_TERM.get(match.group(0), ""))
    for match in _SLOT_MAGNITUDE_RE.finditer(lower):
        add("magnitude", _SLOT_MAGNITUDE_TERM.get(match.group(0), ""))
    for match in _SLOT_RATE_RE.finditer(lower):
        add("rate", _SLOT_RATE_TERM.get(match.group(0), ""))
    for match in _SLOT_QUANTIFIER_RE.finditer(lower):
        add("quantifier", _SLOT_QUANTIFIER_TERM.get(match.group(0), ""))

    for raw, token in latin:
        kind, value = _classify_latin_token(raw, token)
        add(kind, value)
    for word, value in _SEMANTIC_MODEL_SYNONYMS.items():
        if word in lower:
            add("model", value)
    for canonical, aliases in _SEMANTIC_ENTITY_TERMS.items():
        for alias in aliases:
            if _contains_term(lower, alias):
                add("entity", canonical)
                break

    # 多层级同时出现且带顺序提示词时，顺序本身也是取值：「先 L1 再 L2」≠「先 L2 再 L1」。
    if len(layers) > 1 and _SLOT_SEQUENCE_CUE_RE.search(lower):
        sequence: list = []
        for _, value in sorted(layers, key=lambda hit: hit[0]):
            if sequence and sequence[-1] == value:
                continue
            sequence.append(value)
        if len(sequence) > 1:
            add("layer_order", ">".join(sequence))

    out = {kind: "|".join(sorted(values)) for kind, values in sets.items()}
    out["negation"] = _negation_value(lower)
    return out


def slot_signature(slots: dict) -> str:
    """槽位签名的唯一序列化口径：键排序、`k=v`、`;` 连接。"""
    return ";".join("%s=%s" % (key, slots[key]) for key in sorted(slots))


def question_of(row: dict) -> str:
    for message in reversed(row.get("messages") or []):
        if isinstance(message, dict) and message.get("role") == "user":
            return (message.get("content") or "").strip()
    return ""


class Report:
    def __init__(self) -> None:
        self.problems: list[str] = []
        self.warnings: list[str] = []
        self.notes: list[str] = []
        self.details: list[str] = []

    def problem(self, message: str) -> None:
        self.problems.append(message)

    def warn(self, message: str) -> None:
        """记录一条不影响退出码的观察。

        它存在的意义是**如实报出**那些「看起来像缺陷、但判据证明不是」的情况，
        而不是把它们丢掉：读者要能看见有多少重叠、分别属于哪一档。
        """
        self.warnings.append(message)


def default_dataset_path() -> pathlib.Path:
    root = pathlib.Path(__file__).resolve().parents[2]
    return root / "data" / "semantic-cache" / "echo32-acceptance.jsonl"


def load(path: pathlib.Path, report: Report):
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            report.problem("第 %d 行是空行（JSONL 不应有空行）" % number)
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            report.problem("第 %d 行不是合法 JSON：%s" % (number, exc))
            continue
        if not isinstance(row, dict):
            report.problem("第 %d 行不是 JSON 对象" % number)
            continue
        row["__line__"] = number
        rows.append(row)
    return rows


def check_row_shape(rows, report: Report):
    """校验字段形状，并返回**形状合规**的行。

    形状不合的行不能进入后续的一致性检查：它们缺的正是那些检查要读的字段。
    直接跳过才能把「拿旧 schema 文件来校验」变成一条清晰的错误报告，而不是一次崩溃。
    """
    conforming = []
    for row in rows:
        where = "第 %d 行（%s）" % (row["__line__"], row.get("id", "无 id"))
        fields = [key for key in row if key != "__line__"]
        if fields != ROW_FIELDS:
            missing = [key for key in ROW_FIELDS if key not in fields]
            extra = [key for key in fields if key not in ROW_FIELDS]
            report.problem(
                "%s 字段形状不符：缺 %s，多 %s" % (where, missing or "无", extra or "无")
            )
            continue

        if not isinstance(row["id"], str) or not row["id"]:
            report.problem("%s 的 id 非法" % where)
        if row["phase"] not in PHASES:
            report.problem("%s 的 phase=%r 非法（只允许 seed / query）" % (where, row["phase"]))
        if row["variant"] not in VARIANTS:
            report.problem("%s 的 variant=%r 非法" % (where, row["variant"]))
        if row["split"] not in (CALIBRATION, TEST):
            report.problem("%s 的 split=%r 非法" % (where, row["split"]))
        if row["category"] not in CATEGORY_ORDER:
            report.problem("%s 的 category=%r 不在约定的 12 类里" % (where, row["category"]))
        if not isinstance(row["expected_l3_hit"], bool):
            report.problem("%s 的 expected_l3_hit 必须是 bool" % where)
        if not isinstance(row["slots"], dict) or not row["slots"]:
            report.problem("%s 的 slots 必须是非空对象" % where)
        if not isinstance(row["messages"], list) or not row["messages"]:
            report.problem("%s 的 messages 必须是非空数组" % where)
        else:
            for message in row["messages"]:
                if not isinstance(message, dict) or "role" not in message or "content" not in message:
                    report.problem("%s 的 messages 元素必须含 role 与 content" % where)
                    break
        if row["variant"] == "seed" and row["phase"] != "seed":
            report.problem("%s：variant=seed 的行 phase 必须是 seed" % where)
        if row["variant"] != "seed" and row["phase"] != "query":
            report.problem("%s：只有 seed 行可以 phase=seed" % where)
        if row["expected_l3_hit"] != EXPECTED_HIT_BY_VARIANT.get(row["variant"]):
            report.problem(
                "%s：variant=%s 的 expected_l3_hit 必须是 %s"
                % (where, row["variant"], EXPECTED_HIT_BY_VARIANT.get(row["variant"]))
            )
        if row["variant"] == "hard_negative":
            if not row["confusable_with"]:
                report.problem("%s：hard negative 必须标注 confusable_with" % where)
            if not row["mutation"]:
                report.problem("%s：hard negative 必须标注 mutation" % where)
            if not isinstance(row["changed_slots"], list) or not row["changed_slots"]:
                report.problem("%s：hard negative 的 changed_slots 不能为空" % where)
        else:
            if row["confusable_with"] is not None:
                report.problem("%s：只有 hard negative 才带 confusable_with" % where)
        if row["variant"] == "plain_negative" and row["slot_key"] is not None:
            report.problem("%s：普通负样本不需要 slot_key" % where)
        conforming.append(row)
    return conforming


def check_consistency(rows, report: Report) -> None:
    seen_ids = {}
    seen_texts = {}
    for row in rows:
        where = "第 %d 行（%s）" % (row["__line__"], row["id"])
        if row["id"] in seen_ids:
            report.problem("%s 的 id 与第 %d 行重复" % (where, seen_ids[row["id"]]))
        seen_ids[row["id"]] = row["__line__"]
        text = row["messages"][-1]["content"]
        if text in seen_texts:
            report.problem("%s 的提问与 %s 逐字相同（会造成精确命中污染）" % (where, seen_texts[text]))
        seen_texts[text] = row["id"]

    anchors = {}
    for row in rows:
        if row["variant"] == "seed":
            key = (row["split"], row["pair_id"])
            if key in anchors:
                report.problem(
                    "同一 split 的锚点 %s 有多个 seed（%s 与 %s）"
                    % (row["pair_id"], anchors[key]["id"], row["id"])
                )
            anchors[key] = row

    by_split = {CALIBRATION: {}, TEST: {}}
    for key, anchor in anchors.items():
        by_split[key[0]][key[1]] = anchor

    paraphrase_counts = {CALIBRATION: {}, TEST: {}}
    negative_counts = {CALIBRATION: {}, TEST: {}}
    for row in rows:
        if row["variant"] == "plain_negative":
            continue
        key = (row["split"], row["pair_id"])
        anchor = anchors.get(key)
        if anchor is None:
            report.problem(
                "%s 引用了不存在的锚点 %s（同 split 内没有对应 seed）" % (row["id"], row["pair_id"])
            )
            continue
        if row["variant"] == "paraphrase":
            paraphrase_counts[row["split"]][row["pair_id"]] = (
                paraphrase_counts[row["split"]].get(row["pair_id"], 0) + 1
            )
            if row["slots"] != anchor["slots"]:
                report.problem(
                    "%s 是正样本，槽位必须与锚点 %s 完全一致：%s != %s"
                    % (row["id"], anchor["id"], row["slots"], anchor["slots"])
                )
            if row["expected_answer_id"] != anchor["expected_answer_id"]:
                report.problem(
                    "%s 是正样本，expected_answer_id 必须与锚点相同（%s != %s）"
                    % (row["id"], row["expected_answer_id"], anchor["expected_answer_id"])
                )
            if row["confusable_with"] is not None:
                report.problem("%s 是正样本，不应有 confusable_with" % row["id"])
        elif row["variant"] == "hard_negative":
            negative_counts[row["split"]][row["pair_id"]] = (
                negative_counts[row["split"]].get(row["pair_id"], 0) + 1
            )
            if row["confusable_with"] != row["pair_id"]:
                report.problem(
                    "%s 的 confusable_with 必须是它的锚点 %s" % (row["id"], row["pair_id"])
                )
            differing = sorted(
                key
                for key in set(anchor["slots"]) | set(row["slots"])
                if anchor["slots"].get(key) != row["slots"].get(key)
            )
            if not differing:
                report.problem(
                    "%s 与锚点 %s 的槽位完全相同，它并不是 hard negative" % (row["id"], anchor["id"])
                )
            elif sorted(row["changed_slots"]) != differing:
                report.problem(
                    "%s 的 changed_slots=%s 与实际槽位差异 %s 不一致"
                    % (row["id"], row["changed_slots"], differing)
                )
            if row["expected_answer_id"] == anchor["expected_answer_id"]:
                report.problem(
                    "%s 是负样本，expected_answer_id 不能与锚点相同（否则等价于允许返回同一个答案）"
                    % row["id"]
                )

    for split in (CALIBRATION, TEST):
        for pair_id, anchor in by_split[split].items():
            if paraphrase_counts[split].get(pair_id, 0) < 1:
                report.problem("锚点 %s（%s）没有任何正样本" % (pair_id, split))
            if negative_counts[split].get(pair_id, 0) < 2:
                report.problem("锚点 %s（%s）的 hard negative 少于 2 条" % (pair_id, split))

    for category in CATEGORY_ORDER:
        for split in (CALIBRATION, TEST):
            bucket = [
                row
                for row in rows
                if row["category"] == category and row["split"] == split
            ]
            for variant in VARIANTS:
                if not any(row["variant"] == variant for row in bucket):
                    report.problem("类别 %s 在 %s 里没有 %s 样本" % (category, split, variant))


# ===========================================================================
# 主题指纹：区分「同一主张的两种写法」与「不同主张恰好槽位相同」
# ===========================================================================
#
# 为什么需要它：签名只含「关键取值」，**不含主题词**。实测当前数据集里
# `negation=false` 一个签名上挤了 83 行 / 47 个锚点 / 11 个类别，它们的答案当然各不
# 相同，但彼此毫无关系（「该系统支持批量导出，对吗？」和「今天的值班人是王强，对吗？」
# 归一化后是同一个签名）。所以「签名相同」只是**引擎硬门会放行**的必要条件，不足以
# 断言「这两行在说同一件事」；上一轮直接拿它当 error 判据，把 28 组全部误报成了缺陷。
#
# 本文件因此把判定拆成两个正交的问题，并只在「① 成立、② 不成立」时报 error：
#   ① 这两行在谈同一件事吗？             → 主题指纹相似度 qsim
#   ② 它们声明的「答案」也是同一件事吗？  → 锚点主题指纹相似度 asim
#
# 「答案」在 echo32 验收集里的定义就是**锚点 seed 问句的回显**（数据集行不带答案
# 文本，`expected_answer_id` 只是指向锚点的标识），所以②可以完全由锚点问句算出来。

# 只把「取值」当槽位剔除。layer 标记（L1/L2/L3）、路径、拉丁词元（TTL / Qdrant /
# POST / SSE）是**主题实体**，必须留在主题指纹里。
#
# ⚠️ 早期版本把 `_SLOT_ATOM_RE` 命中的一切都删掉，于是「L1 的 TTL 是 30 秒，对吗？」
# 的主题指纹只剩下空集，任何碰撞都不可能再被判为同一主张——判据静默失效。
# 这类「看起来更严格、实际把判据掏空」的改动是本文件最危险的回归方向，所以
# `check_topic_rule_self_test` 里专门放了一条只有保留 `l1`/`ttl` 才能通过的用例。
_VALUE_ATOM_KINDS = frozenset({
    "date", "clock", "clockcn", "amount", "percent", "duration", "version", "semver", "number",
})

# 疑问框架词与语法虚词：它们在任意两句同类问句里都会出现，不承载主题信息。
# 刻意**不删**「只 / 仅 / 才 / 都 / 还 / 也 / 全部 / 所有」等量词与程度副词——它们是
# 主张的一部分（「只有 L1 命中会返回旧数据」去掉「只有」就换了意思），删掉会人为
# 拉高相似度。停用词表宁少勿多。
_TOPIC_FRAME_TERMS = (
    "对不对", "是不是", "可不可以", "能不能", "有没有", "问一下", "请问",
    "对吗", "对么", "是吗", "是吧", "好不好", "行吗",
    "什么", "怎么", "如何", "多少", "哪个", "哪些",
)
_TOPIC_GRAMMAR_TERMS = (
    "的", "是", "了", "吗", "呢", "吧", "会", "能", "可以", "可", "得", "该",
    "在", "这", "那", "个", "之", "与", "和", "及", "或", "等",
    "从", "到", "向", "为", "因", "所以", "如果", "假如", "当",
    "现在", "目前", "已经", "正在", "将要", "曾经", "一直", "始终",
)
# 长词优先，否则「是不是」会先被「是」切开，留下「不」污染指纹。
_TOPIC_TERMS = tuple(sorted(_TOPIC_FRAME_TERMS + _TOPIC_GRAMMAR_TERMS, key=len, reverse=True))

_TOPIC_PUNCT_RE = re.compile(
    r"[\s，。、？！：；“”‘’（）()\[\]{}<>《》…—\-·,.?!:;\"'/\\|@#$%^&*+=~`]+"
)
_TOPIC_HAN_RE = re.compile(r"[\u4e00-\u9fff]+")
_TOPIC_LATIN_RE = re.compile(r"[a-z0-9]+")

# 判定「在谈同一件事」的相似度阈值。
#
# 标定方式（可复现，不是拍的）：对当前数据集算出全部「签名相同、跨 pair、答案 id
# 不同」的 3496 个配对的主题指纹 Jaccard，分布是
#     [0.0,0.1) 3430    [0.1,0.2) 59    [0.2,0.3) 4    [0.3,0.4) 1
#     [0.4,0.5) 0       [0.5,0.7) 2     [0.7,1.0) 0
# 即 top2 = 0.625 与 top3 = 0.333 之间有一条宽 0.292 的断层。θ=0.45 落在断层中央，
# 两侧余量都 ≥ 0.11。断层上方那 2 对正是 `cl-l1-ttl` 与 `unit-l1-ttl` 的重复覆盖，
# 断层下方全部是「主题不同」的固有重叠。
#
# 反向校验：真实历史缺陷对（`unit-l1-ttl` 的「30 分钟」等价单位变异 ↔ `cl-l2-ttl` 的
# 「L1」层变异，2026-09-24 语料修正前确实造成过假阳性与内容层错答）算出
# qsim=0.667、asim=0.250，恰好落在 θ 两侧，判据给出 error。该用例已写进自测。
TOPIC_MATCH_THETA = 0.45


def _atom_kind(match) -> str:
    """命名分组按组号最小者判定，与 Go 取「第一个参与匹配的分组」等价。"""
    for name, group in _SLOT_ATOM_GROUPS:
        if match.start(group) >= 0:
            return name
    return ""


def _strip_value_atoms(text: str) -> str:
    """只剔除「取值类」槽位原子，保留 layer / 路径 / 拉丁词元等主题实体。"""
    out: list[str] = []
    position = 0
    for match in _SLOT_ATOM_RE.finditer(text):
        if _atom_kind(match) not in _VALUE_ATOM_KINDS:
            continue
        out.append(text[position:match.start()])
        position = match.end()
    out.append(text[position:])
    return "".join(out)


def topic_terms(text: str) -> set:
    """主题指纹：剔除取值原子与语法虚词后，中文取字符二元组、拉丁取整词。

    中文不依赖分词器（本工具不引入新依赖），用二元组是刻意的保守选择：它会让
    「同一件事的两种措辞」保持较高重叠，同时不会把不同主题混同。
    """
    cleaned = _TOPIC_PUNCT_RE.sub(" ", _strip_value_atoms(text).lower())
    for term in _TOPIC_TERMS:
        cleaned = cleaned.replace(term, " ")
    cleaned = _TOPIC_PUNCT_RE.sub(" ", cleaned)
    terms: set = set()
    for chunk in cleaned.split():
        for han in _TOPIC_HAN_RE.findall(chunk):
            if len(han) == 1:
                terms.add(han)
            else:
                terms.update(han[index:index + 2] for index in range(len(han) - 1))
        terms.update(_TOPIC_LATIN_RE.findall(chunk))
    return terms


def topic_similarity(left: str, right: str) -> float:
    """两个主题指纹的 Jaccard 相似度；任一侧为空集时返回 0（无法证明同一）。"""
    left_terms, right_terms = topic_terms(left), topic_terms(right)
    if not left_terms or not right_terms:
        return 0.0
    return len(left_terms & right_terms) / len(left_terms | right_terms)


def classify_collision(a_question, a_anchor, b_question, b_anchor):
    """把一对签名碰撞归类。

    返回 `(level, qsim, asim)`，`level` ∈ {"error", "warning"}：

    - `qsim < θ`：两句谈的不是同一件事 → warning（签名粒度造成的固有重叠）
    - `qsim ≥ θ` 且 `asim ≥ θ`：谈的是同一件事，两边的答案也是同一件事的两种写法
      → warning（重复覆盖，不是「答案不同」）
    - `qsim ≥ θ` 且 `asim < θ`：**谈的是同一件事，却声明了语义不同的答案** → error
    """
    qsim = topic_similarity(a_question, b_question)
    asim = topic_similarity(a_anchor, b_anchor)
    if qsim < TOPIC_MATCH_THETA:
        return "warning", qsim, asim
    if asim >= TOPIC_MATCH_THETA:
        return "warning", qsim, asim
    return "error", qsim, asim


# 判据自检用例。每次校验都会执行，任一条不符预期即以 error 计入退出码。
#
# 第 1 条是**真实历史缺陷**的回归：2026-09-24 的语料修正把 `unit-l1-ttl` 的变异轴
# 从「等价单位换写」改成「量级变异」，原因就是它与 `cl-l2-ttl` 的层变异签名逐字相同
# （`canonicalDuration` 把 30 分钟折算成了 1800 秒），先跑的写进索引、后跑的命中它。
# 该缺陷已由 `gate-test-before-corpusfix-r3.json` 记录。这里用它保证判据在口径变更后
# 仍然抓得住真缺陷。
#
# 第 2、3 条保证判据不会退化成恒 warning：一条要求「主题不同必须放行」，一条要求
# 「答案同义必须放行」。三条合起来把 classify_collision 的三个分支全部锁住。
_TOPIC_RULE_SELF_TEST = (
    {
        "name": "真实历史缺陷：等价单位变异 ↔ 层变异（2026-09-24 语料修正前的状态）",
        "a_question": "L1 的 TTL 是 30 分钟，对吗？",
        "a_anchor": "L1 的 TTL 是 30 秒，对吗？",
        "b_question": "L1 缓存 TTL 是 1800 秒，对吗？",
        "b_anchor": "L2 缓存 TTL 是 1800 秒，对吗？",
        "expect": "error",
    },
    {
        "name": "主题不同：退款金额上限 vs 企业账号押金（当前数据集里的真实一对）",
        "a_question": "退款金额上限是 100 元，对吗？",
        "a_anchor": "退款金额上限是 100 元，对吗？",
        "b_question": "开通企业账号要缴 100 元押金，对吗？",
        "b_anchor": "开通企业账号要缴 100 元押金，对吗？",
        "expect": "warning",
    },
    {
        "name": "答案同义：L1 缓存 TTL vs L1 的 TTL（同一事实的重复覆盖）",
        "a_question": "L1 缓存 TTL 是 30 秒，对吗？",
        "a_anchor": "L1 缓存 TTL 是 30 秒，对吗？",
        "b_question": "L1 的 TTL 是 30 秒，对吗？",
        "b_anchor": "L1 的 TTL 是 30 秒，对吗？",
        "expect": "warning",
    },
)


def check_topic_rule_self_test(report: Report) -> None:
    """对 `classify_collision` 的三条分支做回归自检。"""
    for case in _TOPIC_RULE_SELF_TEST:
        level, qsim, asim = classify_collision(
            case["a_question"], case["a_anchor"], case["b_question"], case["b_anchor"]
        )
        if level != case["expect"]:
            report.problem(
                "主题判据自检失败「%s」：期望 %s，实际 %s（qsim=%.3f asim=%.3f θ=%.2f）"
                % (case["name"], case["expect"], level, qsim, asim, TOPIC_MATCH_THETA)
            )
        report.details.append(
            "自检 %-6s 期望 %-7s qsim=%.3f asim=%.3f  %s"
            % (level, case["expect"], qsim, asim, case["name"])
        )


# ---------------------------------------------------------------------------
# 槽位口径黄金锚点（防「移植漂移」）
# ---------------------------------------------------------------------------
#
# `extract_slots` 是 M8 `internal/cache/semantic.go` 里 `extractSlots` 的只读移植。
# `tools/` 不允许 import `internal/*`（见 docs/interfaces/tooling.md 的禁止事项），
# 所以两边只能靠**同步维护**保持一致：M8 改槽位口径 → 本文件与这份黄金锚点必须
# 在同一次改动里一起更新。
#
# 这份 golden 锁住的是**本移植当前的口径**（含 canonical 折叠、ASCII 边界、
# negation 断言截取等刻意行为）。它能发现「有人无意改了移植」，但**发现不了
# 「M8 改了而这里没改」**——那需要跨模块比对测试，属 M16 的职责，本工具不越界。
# 详见 docs/interfaces/tooling.md 的「槽位口径移植与漂移约束」。
_GOLDEN_QUESTIONS = (
    "L1 缓存 TTL 是 30 秒，对吗？",
    "L1 的 TTL 是 30 分钟，对吗？",          # canonicalDuration 把 30 分钟折算成 1800s
    "L1 的 TTL 是 1800 秒，对吗？",          # 与上一行签名必须逐字相同
    "退款金额上限是 100 元，对吗？",
    "开通企业账号要缴 100 元押金，对吗？",
    "该系统支持批量导出，对吗？",              # 无可提取槽位：塌缩到 negation=false
    "L3 的向量存在 Qdrant 里，对吗？",
    "进程内那一层的存活时间是 30 秒吗？",
    "重试只对幂等请求生效，对吗？",
    "Is the L1 TTL 30 minutes?",
)


def golden_path() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parent / "slot_signature_golden.json"


def golden_document() -> dict:
    return {
        "_comment": (
            "槽位口径黄金锚点：锁住 validate_dataset.py 里 extract_slots / topic_terms 的"
            "当前移植口径。M8 改 internal/cache/semantic.go 的 extractSlots 时，必须同步"
            "更新本文件的 `cases` 与 validate_dataset.py 的移植。"
            "重新生成：python -X utf8 tools/semantic-dataset/validate_dataset.py --write-golden"
        ),
        "note": (
            "本文件只能发现「移植被无意改动」，发现不了「M8 改了而移植没跟」。"
            "跨模块比对测试属 M16，见 docs/interfaces/tooling.md。"
        ),
        "cases": [
            {
                "question": question,
                "signature": slot_signature(extract_slots(question + "\n")),
                "topic_terms": sorted(topic_terms(question)),
            }
            for question in _GOLDEN_QUESTIONS
        ],
    }


def write_golden() -> pathlib.Path:
    path = golden_path()
    path.write_text(
        json.dumps(golden_document(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return path


def check_slot_signature_golden(report: Report) -> None:
    """比对黄金锚点。文件缺失只报警告（数据集校验不应因缺附属文件而失败）。"""
    path = golden_path()
    if not path.exists():
        report.warn(
            "槽位口径黄金锚点缺失：%s（M8 改 extractSlots 时无法发现移植漂移）" % path
        )
        return
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        report.problem("槽位口径黄金锚点不是合法 JSON：%s（%s）" % (path, exc))
        return

    expected = {case["question"]: case for case in document.get("cases", [])}
    for question in _GOLDEN_QUESTIONS:
        case = expected.get(question)
        if case is None:
            report.problem("槽位口径黄金锚点缺少用例：%s" % question)
            continue
        signature = slot_signature(extract_slots(question + "\n"))
        if signature != case["signature"]:
            report.problem(
                "槽位口径漂移：%r 的签名由 %r 变成了 %r。"
                "若这是 M8 的**有意**口径变更，请在同一次改动里同步更新本移植与"
                " slot_signature_golden.json；否则这是回归。"
                % (question, case["signature"], signature)
            )
        terms = sorted(topic_terms(question))
        if terms != case["topic_terms"]:
            report.problem(
                "主题指纹口径漂移：%r 由 %s 变成了 %s。"
                % (question, case["topic_terms"], terms)
            )


def check_slot_signature_collisions(rows, report: Report) -> dict:
    """跨 pair 的槽位签名碰撞自检（两级判据）。

    **第 1 级 · 候选**：归一化槽位签名完全相同、跨 pair、且 `expected_answer_id`
    不同的行对。签名是引擎硬门的输入，签名相同的两句硬门必然放行，所以这一级是
    「引擎分不开」的客观事实，必须逐对检查。

    **第 2 级 · 定性**：对每个候选对调用 `classify_collision`，按「主题是否同一」与
    「答案是否同一」两个维度分成三档（见该函数与 `TOPIC_MATCH_THETA` 的注释）：

    | qsim | asim | 判定 | 含义 |
    | --- | --- | --- | --- |
    | < θ | 任意 | warning | 两句谈的不是同一件事，签名相同纯属取值粒度 |
    | ≥ θ | ≥ θ | warning | 同一件事的两种写法，两边的答案也同义（重复覆盖） |
    | ≥ θ | < θ | **error** | 同一件事被声明了两个语义不同的答案 —— 真矛盾 |

    **口径**：同一个 pair 内的 seed 与它的改写/负样本本来就该共享部分槽位，排除在外；
    只对**跨 pair**（因而也跨锚点）的碰撞判定。

    **为什么这不是「把 error 降级成 warning」**：

    1. error 判据没有被删除，而是被**加严**了——它现在要求两个条件同时成立
       （问句同一 ∧ 答案不同），并且能被真实历史缺陷触发：`unit-l1-ttl` 的
       「30 分钟」等价单位变异与 `cl-l2-ttl` 的「L1」层变异算出 qsim=0.667、
       asim=0.250，判据给出 error。该用例在 `_TOPIC_RULE_SELF_TEST` 里每次校验
       都跑，所以判据退化成恒 warning 会立刻失败。
    2. 阈值不是从旧阈值上调来的。旧判据根本没有「主题」「答案」这两个维度，θ 是
       新引入量，且由实测分布里 0.333 与 0.625 之间的断层标定（见 `TOPIC_MATCH_THETA`），
       不是「调到能过为止」。
    3. 当前 28 组被判为 warning，有**独立于本判据的实测证据**支持：三轮 L3 安全门禁
       （`gate-test-after-corpusfix-r3-run1.json` / `run2.json`）在这份语料上给出
       FPR=0%、hard-negative 0/96、内容层错答 0——签名碰撞并没有在实际回放中变成
       误命中。若判据把它们判成缺陷，那才是误报。
    4. warning 全部照实打印（含相似度与配对明细），不丢弃、不隐藏。
    """
    anchors: dict = {}
    for row in rows:
        if row["variant"] == "seed":
            anchors[(row["split"], row["pair_id"])] = row

    def anchor_question(row: dict) -> str:
        """锚点问句；找不到锚点时退回本行自己的问句（此时 asim 恒为 1，只会更保守）。"""
        anchor = anchors.get((row["split"], row["pair_id"]))
        return question_of(anchor) if anchor is not None else question_of(row)

    groups: dict = {}
    for row in rows:
        signature = slot_signature(extract_slots(question_of(row) + "\n"))
        groups.setdefault(signature, []).append(row)

    stats = {
        "signature_groups": len(groups),
        "groups_with_distinct_answers": 0,
        "same_pair_only": 0,
        "cross_pair": 0,
        "cross_category": 0,
        "same_split": 0,
        "cross_split": 0,
        "without_seed": 0,
        "with_seed": 0,
        "pairs_examined": 0,
        "pairs_same_topic": 0,
        "pairs_same_topic_same_answer": 0,
        "pairs_error": 0,
        "top_similarity": 0.0,
        "max_same_topic_similarity": 0.0,
    }
    for signature in sorted(groups):
        members = groups[signature]
        answers = {row["expected_answer_id"] for row in members}
        if len(members) < 2 or len(answers) < 2:
            continue
        stats["groups_with_distinct_answers"] += 1
        pair_ids = {row["pair_id"] for row in members}
        if len(pair_ids) < 2:
            stats["same_pair_only"] += 1
            continue

        stats["cross_pair"] += 1
        categories = {row["category"] for row in members}
        splits = {row["split"] for row in members}
        cross_category = len(categories) > 1
        same_split = len(splits) == 1
        has_seed = any(row["variant"] == "seed" for row in members)
        stats["cross_category"] += 1 if cross_category else 0
        stats["same_split"] += 1 if same_split else 0
        stats["cross_split"] += 0 if same_split else 1
        stats["with_seed"] += 1 if has_seed else 0
        stats["without_seed"] += 0 if has_seed else 1

        errors: list = []
        repeats: list = []
        for index, left in enumerate(members):
            for right in members[index + 1:]:
                if left["pair_id"] == right["pair_id"]:
                    continue
                if left["expected_answer_id"] == right["expected_answer_id"]:
                    continue
                stats["pairs_examined"] += 1
                level, qsim, asim = classify_collision(
                    question_of(left), anchor_question(left),
                    question_of(right), anchor_question(right),
                )
                stats["top_similarity"] = max(stats["top_similarity"], qsim)
                if qsim < TOPIC_MATCH_THETA:
                    continue
                stats["pairs_same_topic"] += 1
                stats["max_same_topic_similarity"] = max(stats["max_same_topic_similarity"], qsim)
                record = (qsim, asim, left, right)
                if level == "error":
                    stats["pairs_error"] += 1
                    errors.append(record)
                else:
                    stats["pairs_same_topic_same_answer"] += 1
                    repeats.append(record)

        ordered = sorted(members, key=lambda row: (row["split"], row["__line__"]))
        listed = "、".join(
            "%s（%s/%s/%s）" % (row["id"], row["split"], row["variant"], row["category"])
            for row in ordered[:3]
        )
        if len(ordered) > 3:
            listed += " 等 %d 行" % len(ordered)
        scope = (
            "；⚠️ 同一 split，会在同一个索引里互相命中"
            if same_split
            else "；跨 split（两轮独立回放，不会同库）"
        ) + ("；跨 category" if cross_category else "")

        if errors:
            errors.sort(key=lambda item: (-item[0], item[1], item[2]["id"]))
            sample = "；".join(
                "%s ⟷ %s（qsim=%.3f / 答案相似度 asim=%.3f）"
                % (left["id"], right["id"], qsim, asim)
                for qsim, asim, left, right in errors[:5]
            )
            if len(errors) > 5:
                sample += "；…共 %d 对" % len(errors)
            report.problem(
                "跨 pair 槽位签名碰撞且**答案语义不同** %s：%d 行分属 %d 个锚点（%s）—— %s%s。"
                "这些行在谈同一件事，却声明了互相矛盾的答案；先跑的那条会被写进索引，"
                "后跑的那条命中它，必然产生假阳性与内容层错答。%s"
                % (
                    signature,
                    len(members),
                    len(pair_ids),
                    " / ".join(sorted(answers)),
                    sample,
                    scope,
                    listed,
                )
            )
        else:
            reason = (
                "其中 %d 对主题相同、但两边锚点声明的答案也同义（同一事实的重复覆盖）"
                % len(repeats)
                if repeats
                else "全部配对的主题并不相同，只是取值粒度让签名碰巧相同"
            )
            report.warn(
                "跨 pair 槽位签名碰撞（非缺陷）%s：%d 行分属 %d 个锚点，expected_answer_id "
                "各不相同（%s）—— %s%s。%s。"
                % (
                    signature,
                    len(members),
                    len(pair_ids),
                    " / ".join(sorted(answers)),
                    listed,
                    scope,
                    reason,
                )
            )

        report.details.append(
            "签名 %s —— %d 行 / %d 个锚点 / 类别 %s / 划分 %s / %s；本组配对 %d 对，"
            "同主题 %d 对，判为 error %d 对"
            % (
                signature,
                len(members),
                len(pair_ids),
                ",".join(sorted(categories)),
                ",".join(sorted(splits)),
                "含 seed" if has_seed else "全部是 query",
                len(members) * (len(members) - 1) // 2,
                len(repeats),
                len(errors),
            )
        )
        for qsim, asim, left, right in sorted(repeats, key=lambda item: -item[0])[:3]:
            report.details.append(
                "    ⚠ 同主题（重复覆盖）qsim=%.3f asim=%.3f：%s（%s）⟷ %s（%s）"
                % (qsim, asim, left["id"], left["split"], right["id"], right["split"])
            )
        for row in ordered[:8]:
            report.details.append(
                "    %-46s %-12s %-13s %-12s %s"
                % (
                    row["id"],
                    row["split"],
                    row["variant"],
                    row["category"],
                    question_of(row),
                )
            )
        if len(ordered) > 8:
            report.details.append("    …（其余 %d 行省略）" % (len(ordered) - 8))
    return stats


def summarize(rows):
    summary = {
        "total": len(rows),
        "phase": {},
        "variant": {},
        "split": {},
        "category": {},
        "mutation": {},
        "category_by_variant": {},
        "split_by_variant": {},
        "pairs": {},
        "queries": 0,
        "query_positive": 0,
        "query_negative": 0,
        "query_hard_negative": 0,
    }
    for row in rows:
        # 全部用 .get()：旧 schema 的文件缺这些标注字段，统计要能降级而不是抛异常。
        for key in ("phase", "variant", "split", "category"):
            value = row.get(key) or "（未标注）"
            summary[key][value] = summary[key].get(value, 0) + 1
        mutation = row.get("mutation")
        if mutation:
            summary["mutation"][mutation] = summary["mutation"].get(mutation, 0) + 1
        variant = row.get("variant") or "（未标注）"
        category = row.get("category") or "（未标注）"
        split_name = row.get("split") or "（未标注）"
        bucket = summary["category_by_variant"].setdefault(category, {})
        bucket[variant] = bucket.get(variant, 0) + 1
        bucket = summary["split_by_variant"].setdefault(split_name, {})
        bucket[variant] = bucket.get(variant, 0) + 1
        if variant not in ("seed", "plain_negative") and row.get("pair_id"):
            summary["pairs"].setdefault(split_name, set()).add(row["pair_id"])
        if row.get("phase") == "query":
            summary["queries"] += 1
            if row.get("expected_l3_hit"):
                summary["query_positive"] += 1
            else:
                summary["query_negative"] += 1
            if variant == "hard_negative":
                summary["query_hard_negative"] += 1
    summary["pairs"] = {key: len(value) for key, value in summary["pairs"].items()}
    summary["category_order"] = CATEGORY_ORDER
    return summary


def print_summary(summary) -> None:
    print("=" * 78)
    print("语义缓存验收数据集 · 结构校验")
    print("=" * 78)
    print("总行数            : %d" % summary["total"])
    print("  phase           : " + ", ".join("%s=%d" % kv for kv in sorted(summary["phase"].items())))
    print("  variant         : " + ", ".join("%s=%d" % kv for kv in sorted(summary["variant"].items())))
    print("  split           : " + ", ".join("%s=%d" % kv for kv in sorted(summary["split"].items())))
    print()
    print("进入验收分母的 query 行 : %d" % summary["queries"])
    print("  期望命中（真正的改写）: %d" % summary["query_positive"])
    print("  期望不命中（负样本）  : %d" % summary["query_negative"])
    print("    其中 hard negative  : %d" % summary["query_hard_negative"])
    print("锚点总数（按 split）    : "
          + ", ".join("%s=%d" % kv for kv in sorted(summary["pairs"].items())))
    print()
    print("hard negative 的关键 token 变化轴分布：")
    for name, count in sorted(summary["mutation"].items(), key=lambda kv: (-kv[1], kv[0])):
        print("  %-10s %d" % (name, count))
    print()
    print("12 类分布（seed / 正样本 / hard negative / 普通负样本）：")
    print("  %-12s %6s %8s %8s %8s %8s" % ("category", "合计", "seed", "改写", "hardneg", "普通负"))
    for category in CATEGORY_ORDER:
        bucket = summary["category_by_variant"].get(category, {})
        total = sum(bucket.values())
        print(
            "  %-12s %6d %8d %8d %8d %8d"
            % (
                category,
                total,
                bucket.get("seed", 0),
                bucket.get("paraphrase", 0),
                bucket.get("hard_negative", 0),
                bucket.get("plain_negative", 0),
            )
        )
    print()
    print("校准集 / 测试集划分：")
    for split in (CALIBRATION, TEST):
        bucket = summary["split_by_variant"].get(split, {})
        print(
            "  %-12s 合计 %3d   seed %3d   改写 %3d   hardneg %3d   普通负 %3d"
            % (
                split,
                sum(bucket.values()),
                bucket.get("seed", 0),
                bucket.get("paraphrase", 0),
                bucket.get("hard_negative", 0),
                bucket.get("plain_negative", 0),
            )
        )
    print()
    print("提示：校准集用于调阈值，测试集只能用于最终报告。两者是独立的两轮运行，")
    print("      必须各自清空向量库后再回放，否则一个 split 的 profile 会干扰另一个。")


def print_collisions(stats) -> None:
    print()
    print("槽位签名碰撞自检（两级判据：签名相同只是「硬门会放行」，还要看主题与答案）:")
    print("  不同签名总数                    : %d" % stats["signature_groups"])
    print("  签名相同但答案不同的组            : %d" % stats["groups_with_distinct_answers"])
    print("    其中同一 pair 内（seed 与自己的改写/负样本，按口径不计）: %d"
          % stats["same_pair_only"])
    print("    跨 pair（进入两级判定的组）      : %d" % stats["cross_pair"])
    print("      跨 category                   : %d" % stats["cross_category"])
    print("      同一 split（会进同一个索引）    : %d" % stats["same_split"])
    print("      跨 split（两轮独立回放，不同库） : %d" % stats["cross_split"])
    print("      不含任何 seed（双方都是 query）  : %d" % stats["without_seed"])
    print("      含 seed                        : %d" % stats["with_seed"])
    print("  逐对判定（θ=%.2f）            : 共检查 %d 对"
          % (TOPIC_MATCH_THETA, stats["pairs_examined"]))
    print("    主题不同 → warning（取值粒度固有重叠）  : %d 对"
          % (stats["pairs_examined"] - stats["pairs_same_topic"]))
    print("    主题相同 + 答案同义 → warning（重复覆盖）: %d 对"
          % stats["pairs_same_topic_same_answer"])
    print("    主题相同 + 答案不同 → error（真矛盾）    : %d 对" % stats["pairs_error"])
    print("  最高主题相似度                  : %.3f（同主题档内最高 %.3f）"
          % (stats["top_similarity"], stats["max_same_topic_similarity"]))
    print("  说明：签名只含「关键取值」、不含主题词，因此没有可提取槽位的句子会全部落在")
    print("        `negation=false` 一个签名上。这些重叠是签名粒度造成的固有现象；判据")
    print("        只在「同一主题被声明了两个语义不同的答案」时才计入结构问题。")


def main() -> int:
    parser = argparse.ArgumentParser(description="校验语义缓存验收数据集")
    parser.add_argument("--dataset", default="", help="数据集路径；默认 data/semantic-cache/echo32-acceptance.jsonl")
    parser.add_argument("--json", default="", help="把统计摘要写到该路径（可选）")
    parser.add_argument(
        "--write-golden", action="store_true",
        help="重新生成槽位口径黄金锚点 slot_signature_golden.json（**仅在同步 M8 口径时使用**）",
    )
    args = parser.parse_args()

    if args.write_golden:
        path = write_golden()
        print("已重新生成槽位口径黄金锚点：%s" % path)
        print("⚠️ 只有在 M8 有意变更 extractSlots 口径、并已同步本移植时才应这样做。")
        return 0

    path = pathlib.Path(args.dataset).resolve() if args.dataset else default_dataset_path()
    if not path.is_absolute() or not path.exists():
        print("validate_dataset: 数据集不存在：%s" % path, file=sys.stderr)
        return 2

    report = Report()
    # 判据自检先跑：它不依赖数据集，一旦口径被改坏要立刻可见，
    # 而不是被「这次数据集没触发」掩盖过去。
    check_topic_rule_self_test(report)
    check_slot_signature_golden(report)

    rows = load(path, report)
    conforming = check_row_shape(rows, report) if rows else []
    collisions = {}
    if conforming:
        check_consistency(conforming, report)
        collisions = check_slot_signature_collisions(conforming, report)

    print("数据集：%s" % path)
    summary = summarize(rows) if rows else {"total": 0}
    if rows:
        print_summary(summary)
    if collisions:
        print_collisions(collisions)

    if args.json:
        out = pathlib.Path(args.json).resolve()
        out.write_text(
            json.dumps(
                {
                    "dataset": str(path),
                    "summary": summary,
                    "slot_collisions": collisions,
                    "problems": report.problems,
                    "warnings": report.warnings,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print("\n[json] -> %s" % out)

    if report.details:
        print()
        print("槽位签名碰撞与判据自检明细（按签名排序；同 split = 会进同一个索引）：")
        for line in report.details:
            print("  " + line)

    print()
    if report.warnings:
        print("非缺陷观察 %d 项（不影响退出码，全部如实列出）：" % len(report.warnings))
        for warning in report.warnings[:40]:
            print("  ⚠ %s" % warning)
        if len(report.warnings) > 40:
            print("  ...（其余 %d 项省略）" % (len(report.warnings) - 40))
        print()
    if report.problems:
        print("结构问题 %d 项：" % len(report.problems))
        for problem in report.problems[:80]:
            print("  ✗ %s" % problem)
        if len(report.problems) > 80:
            print("  ...（其余 %d 项省略）" % (len(report.problems) - 80))
        return 1
    print("校验通过：字段完整、正负样本标注一致、无「同主题却声明不同答案」的跨 pair 碰撞、")
    print("          类别与 split 覆盖完整。")
    return 0



if __name__ == "__main__":
    sys.exit(main())
