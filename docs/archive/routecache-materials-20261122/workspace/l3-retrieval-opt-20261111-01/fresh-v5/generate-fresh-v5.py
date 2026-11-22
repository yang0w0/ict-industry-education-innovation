"""Independent post-lock reserve authoring. Read only the explicit ALLOWED_INPUTS.

This script does not load product code, earlier holdout/adversarial text, tuning
results, or diagnostic content. Its outputs are restricted to its own directory.
"""
import collections
import datetime as dt
import hashlib
import json
import pathlib
import re
import unicodedata
import uuid
from fractions import Fraction

OUT = pathlib.Path(__file__).resolve().parent
ROOT = OUT.parent
ALLOWED_INPUTS = [
    'epoch-v5/SOURCE-FROZEN.json', 'epoch-v5/PARAMETERS-LOCK.json',
    'fresh-v4/facts.jsonl', 'fresh-v4/anchors.jsonl',
    'corpus-10k-expanded/anchors.jsonl', 'epoch-v5/existing-query-hashes.json',
]
SCOPE = {'tenant_id': 'test-retrieval', 'model': 'test-retrieval-opt',
         'model_revision': 'opt-r1', 'knowledge_revision': 'opt-corpus-v1'}
NAMESPACE = uuid.UUID('4dd48653-77c0-40b2-a06e-bb8c640ddde8')


def sha(value):
    return hashlib.sha256(value.encode('utf-8') if isinstance(value, str) else value).hexdigest()


def compact(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def read_json(rel):
    assert rel in ALLOWED_INPUTS
    return json.loads((ROOT / rel).read_text(encoding='utf-8-sig'))


def read_lines(rel):
    assert rel in ALLOWED_INPUTS
    return [json.loads(line) for line in (ROOT / rel).read_text(encoding='utf-8-sig').splitlines() if line.strip()]


def write_json(name, value):
    path = OUT / name
    assert path.resolve().parent == OUT
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def write_lines(name, rows):
    path = OUT / name
    assert path.resolve().parent == OUT
    path.write_text(''.join(compact(row) + '\n' for row in rows), encoding='utf-8')


def clock(minute):
    return f'{minute // 60:02d}:{minute % 60:02d}'


def answer(family, x):
    if family == 'unit_conversion':
        return f'换算结果为 {x["cm"] * 10} 毫米。'
    if family == 'rectangle_area':
        return f'面积为 {x["length"] * x["width"]} 平方厘米。'
    if family == 'rectangle_perimeter':
        return f'周长为 {2 * (x["length"] + x["width"])} 厘米。'
    if family == 'mixture_ratio':
        return f'需要蓝颜料 {x["red_ml"] * x["blue_per_red"]} 毫升。'
    if family == 'inventory_replenishment':
        return f'需要补货 {x["target"] - x["stock"]} 件。'
    if family == 'tiered_cost':
        total = x['base_yuan'] + max(0, x['weight_kg'] - x['included_kg']) * x['extra_yuan_per_kg']
        return f'运费为 {total} 元。'
    if family == 'interval_membership':
        flag = '允许' if x['low'] <= x['reading'] <= x['high'] else '不允许'
        return f'{flag}：读数 {x["reading"]}，允许的闭区间为 [{x["low"]}, {x["high"]}]。'
    if family == 'time_window':
        total = x['start_minute'] + x['duration_minute']
        return f'完成时间为第 {total // 1440} 天 {clock(total % 1440)}（开始当天为第 0 天）。'
    if family == 'conditional_negation':
        if x['disabled']:
            return '拒绝操作：账户已停用。'
        if x['available_quota'] >= x['minimum_quota']:
            return f'允许操作：账户未停用，额度 {x["available_quota"]} 满足不少于 {x["minimum_quota"]} 的要求。'
        return f'拒绝操作：账户未停用，但额度 {x["available_quota"]} 低于 {x["minimum_quota"]} 的要求。'
    if family == 'set_membership':
        flag = '通过' if x['requested'] in x['allowed'] else '不通过'
        return f'{flag}：请求数量 {x["requested"]}，允许集合为 {x["allowed"]}。'
    raise ValueError(family)


def contract(family, x):
    """Exact canonical training instruction tail, with factual slots instantiated."""
    if family == 'unit_conversion':
        return '请只答：换算结果为 N 毫米。'
    if family == 'rectangle_area':
        return '只输出“面积为 N 平方厘米。”'
    if family == 'rectangle_perimeter':
        return '只输出“周长为 N 厘米。”'
    if family == 'mixture_ratio':
        return '只答“需要蓝颜料 N 毫升。”'
    if family == 'inventory_replenishment':
        return '只答“需要补货 N 件。”'
    if family == 'tiered_cost':
        return '只答“运费为 N 元。”'
    if family == 'interval_membership':
        return f'按“允许：读数 {x["reading"]}，允许的闭区间为 [{x["low"]}, {x["high"]}]。”或将开头换成“不允许”回复。'
    if family == 'time_window':
        return '只按“完成时间为第 D 天 HH:MM（开始当天为第 0 天）。”回复。'
    if family == 'conditional_negation':
        q, m = x['available_quota'], x['minimum_quota']
        return f'满足规则时答“允许操作：账户未停用，额度 {q} 满足不少于 {m} 的要求。”；已停用时答“拒绝操作：账户已停用。”；其余情况答“拒绝操作：账户未停用，但额度 {q} 低于 {m} 的要求。”'
    if family == 'set_membership':
        return f'输出“通过：请求数量 {x["requested"]}，允许集合为 {x["allowed"]}。”；若不通过，将开头写成“不通过”。'
    raise ValueError(family)


def task_body(family, x, variant):
    """Ten subject/clause-order constructions per family, independent of old holdouts."""
    if family == 'unit_conversion':
        c = x['cm']
        variants = [
            f'测量表中的长度一栏要填毫米数；现有记录为 {c} 厘米，请给出等长的毫米数值。',
            f'同一段长度记为 {c} 厘米。把计量单位改为毫米后，记录应是多少？',
            f'待核对的是毫米表示的长度，而原测量值是 {c} 厘米。请完成这次换算。',
            f'一根线段量得 {c} 厘米，现改用毫米作为长度单位，求对应读数。',
            f'长度数据仍表示同一距离：已知厘米数为 {c}，请填写其毫米数。',
            f'请给出以毫米计的长度；这段长度目前的写法是 {c} 厘米。',
            f'记录员需要毫米单位的结果，手头却只有 {c} 厘米这一测量值。应登记多少毫米？',
            f'若以毫米重新标注一段 {c} 厘米的长度，标注数值应为多少？',
            f'把长度单位统一为毫米即可；需要处理的原始长度是 {c} 厘米。',
            f'求等值的毫米长度。所给长度为 {c} 厘米，长度本身保持相同。',
        ]
    elif family in ('rectangle_area', 'rectangle_perimeter'):
        a, b = x['length'], x['width']
        if family == 'rectangle_area':
            variants = [
                f'要填写这块矩形的面积，已知它的宽为 {b} 厘米，长为 {a} 厘米，求面积。',
                f'一块矩形板的长标成 {a} 厘米，宽标成 {b} 厘米。它覆盖的面积是多少？',
                f'对于长 {a} 厘米、宽 {b} 厘米的矩形，请算出内部区域的面积。',
                f'请计算平面矩形的面积；两项边长数据分别为长 {a} 厘米和宽 {b} 厘米。',
                f'这是一块宽 {b} 厘米、长 {a} 厘米的矩形。需要知道整块的面积。',
                f'矩形区域有多大？其宽度为 {b} 厘米，长度为 {a} 厘米，请用平方厘米计面积。',
                f'现有一张矩形卡片，宽度记录为 {b} 厘米，长度记录为 {a} 厘米，求卡片面积。',
                f'请填写面积数值，单位用平方厘米。对象是长 {a} 厘米、宽 {b} 厘米的矩形。',
                f'待求量是矩形的面积；已测得宽 {b} 厘米、长 {a} 厘米。',
                f'一片矩形材料占多少平方厘米？其长为 {a} 厘米，其宽为 {b} 厘米。',
            ]
        else:
            variants = [
                f'要填写这块矩形的周长，已知它的宽为 {b} 厘米，长为 {a} 厘米，求周长。',
                f'一块矩形板的长标成 {a} 厘米，宽标成 {b} 厘米。沿四条边走完一圈共有多长？',
                f'对于长 {a} 厘米、宽 {b} 厘米的矩形，请计算全部边界的总长度。',
                f'请计算平面矩形的周长；两项边长数据分别为长 {a} 厘米和宽 {b} 厘米。',
                f'这是一个宽 {b} 厘米、长 {a} 厘米的矩形。需要知道它四边相加的长度。',
                f'矩形周围一圈有多长？其宽度为 {b} 厘米，长度为 {a} 厘米，请以厘米计周长。',
                f'现有一个矩形边框，宽度记录为 {b} 厘米，长度记录为 {a} 厘米，求边框周长。',
                f'请填写周长数值，单位用厘米。对象是长 {a} 厘米、宽 {b} 厘米的矩形。',
                f'待求量是矩形的周长；已测得宽 {b} 厘米、长 {a} 厘米。',
                f'一片矩形材料的四边合起来多长？其长为 {a} 厘米，其宽为 {b} 厘米。',
            ]
    elif family == 'mixture_ratio':
        r, v = x['blue_per_red'], x['red_ml']
        variants = [
            f'红色部分已经量好，共 {v} 毫升；配方要求蓝色体积等于红色体积的 {r} 倍，求蓝颜料应取多少毫升。',
            f'请填写蓝颜料的体积。红颜料为 {v} 毫升，而所用配方中蓝颜料与红颜料的体积倍数是 {r}。',
            f'一种配色以红颜料体积为基准，蓝颜料体积必须是它的 {r} 倍。基准量现为 {v} 毫升，蓝颜料要多少？',
            f'待配的蓝颜料应有多少毫升？已准备 {v} 毫升红颜料，且蓝色用量规定为红色的 {r} 倍。',
            f'现已确定红颜料用量 {v} 毫升；按蓝色体积除以红色体积等于 {r} 的配比，计算蓝色体积。',
            f'蓝色部分尚未量取，红色部分为 {v} 毫升。请按蓝色体积是红色 {r} 倍的要求，求蓝色用量。',
            f'请为这次配色算蓝颜料：以 {v} 毫升红颜料配制，蓝颜料须为红颜料体积的 {r} 倍。',
            f'配方中的两色按体积配合，红色量给定为 {v} 毫升，蓝色与红色相比要达到 {r} 倍。求蓝色量。',
            f'求应当加入的蓝颜料毫升数；已用红颜料 {v} 毫升，蓝颜料必须等于红颜料体积乘以 {r}。',
            f'蓝颜料的目标体积由红颜料决定：红色是 {v} 毫升，蓝色为其 {r} 倍。请计算蓝色体积。',
        ]
    elif family == 'inventory_replenishment':
        s, t = x['stock'], x['target']
        variants = [
            f'此次盘点后希望总库存恰好为 {t} 件，而现在只有 {s} 件。为达到这个总数，应再入库多少件？',
            f'请填本次补入数量：目标总量 {t} 件，仓库已有 {s} 件，补完后达到目标即可。',
            f'现存商品 {s} 件，计划把库存补齐为 {t} 件。求计划所需新增的件数。',
            f'这次要把货物总数从 {s} 件增加到 {t} 件，所欠的补货数量是多少？',
            f'总库存要求达到 {t} 件。已清点到的 {s} 件计入总数，尚需补进多少件？',
            f'仓库还差多少件才够目标？目前库存 {s} 件，补货后的目标是 {t} 件。',
            f'求为补齐目标需要采购的件数；补货前为 {s} 件，补货后的总数定为 {t} 件。',
            f'本次只需补足库存差额。已有 {s} 件，要求补齐后共有 {t} 件，求差额。',
            f'目标库存和实有库存分别是 {t} 件与 {s} 件。请给出从实有量补到目标量所需的件数。',
            f'请计算尚未备齐的商品数量。备齐时总量为 {t} 件，当前已备 {s} 件。',
        ]
    elif family == 'tiered_cost':
        b, k, e, w = (x[n] for n in ('base_yuan', 'included_kg', 'extra_yuan_per_kg', 'weight_kg'))
        variants = [
            f'包裹实际重 {w} 千克，请核算总费用：重量在 {k} 千克以内含端点时一律收 {b} 元，仅超过 {k} 千克的那部分另收每千克 {e} 元。',
            f'需要结算一个 {w} 千克包裹的运费。基础收费 {b} 元覆盖不多于 {k} 千克的重量，超重部分才按每千克 {e} 元追加。',
            f'求该件的总运费，包裹重 {w} 千克；收费由覆盖前 {k} 千克的 {b} 元及超出部分每千克 {e} 元组成。未超出时只收基础费。',
            f'基础运费为 {b} 元，对应不超过 {k} 千克的包裹；重于此门槛的部分才每千克加收 {e} 元。现有包裹 {w} 千克，合计多少？',
            f'请给出这件 {w} 千克货物的运费，规则完整如下：不超过 {k} 千克统一 {b} 元；超过时，超过的重量按每千克 {e} 元加到基础费上。',
            f'运单要填总费用。这件的重量是 {w} 千克，前 {k} 千克含在 {b} 元基础费内；不足或等于此重量也只收基础费，多出的重量每千克加 {e} 元。',
            f'按两段计费计算总运费：{k} 千克及以下收 {b} 元，只有高出这个重量的部分才以每千克 {e} 元计费并加到基础费。待寄件重 {w} 千克。',
            f'费用从 {b} 元起，这笔费用包含至多 {k} 千克；若更重，只将超出的千克数按每千克 {e} 元追加。对于 {w} 千克包裹，请算总费用。',
            f'待核实总运费的包裹重量为 {w} 千克。整件在 {k} 千克以内收费 {b} 元，超出时基础费照收，另按超出重量每千克 {e} 元计价。',
            f'本次包裹 {w} 千克，适用的标准为：基础费 {b} 元包住不超过 {k} 千克的部分，余下重量每千克另计 {e} 元。请求总价；未超重则不追加。',
        ]
    elif family == 'interval_membership':
        l, h, q = x['low'], x['high'], x['reading']
        variants = [
            f'请审核本次读数 {q}。完整准入标准是数值不得低于 {l}，也不得高于 {h}；满足这两条便允许，否则不允许。',
            f'当前测得 {q}，判定时只使用从 {l} 到 {h} 的闭区间：区间内全部允许，区间外全部不允许。求判断。',
            f'数值 {q} 是否可被允许？允许当且仅当它落在 [{l}, {h}] 内，两个边界值也都允许。',
            f'范围下限设为 {l}、上限设为 {h}，两端均算在允许范围内，范围以外均禁止。现要判定的读数是 {q}。',
            f'求读数 {q} 的准入结论。数值大于或等于 {l} 且小于或等于 {h} 是允许的充要条件。',
            f'这次的读数为 {q}。仅 [{l}, {h}] 这一含两端的数值段可以获准，请依此作出判断。',
            f'待判断值是 {q}，采用的完整规则为：至少达到 {l} 且至多达到 {h} 就允许，其余数值不允许。',
            f'检查 {q} 能否通过范围限制；限制要求不小于 {l} 并且不大于 {h}，同时满足即允许，未同时满足即不允许。',
            f'读数的允许集合由闭区间 [{l}, {h}] 完整给出。请判断数值 {q} 是否属于这一允许范围。',
            f'准入取决于是否在含边界的范围内：从 {l} 到 {h} 都允许，其他值都不允许。当前值 {q} 应如何判断？',
        ]
    elif family == 'time_window':
        st, d = clock(x['start_minute']), x['duration_minute']
        variants = [
            f'完成时刻待填写：任务连续运行 {d} 分钟，起点是第 0 天的 {st}。请计算运行结束的天数和时刻，起始日期编号为第 0 天。',
            f'以启动当日为第 0 天，启动时钟为 {st}，随后不间断经过 {d} 分钟到结束。结束是第几天几点？',
            f'任务持续时间是 {d} 分钟，开工时刻为第 0 天 {st}。求完成时刻，跨过零点时天数随之递增。',
            f'请将 {d} 分钟的连续耗时加到第 0 天 {st} 这一开始时刻上，得到结束的日期编号和钟点。',
            f'已知开始那天记作第 0 天，开始钟点是 {st}，从此刻连续计时 {d} 分钟即完成。求完成的天数及时间。',
            f'要确定任务在哪天何时完成。它从第 0 天 {st} 开始，连续执行 {d} 分钟。',
            f'从编号为第 0 天的 {st} 起算，{d} 分钟后任务结束。请填写此时的天数编号和时钟时间。',
            f'任务的起始日编号为第 0 天，时刻为 {st}；结束由连续经过 {d} 分钟确定。求该结束时刻。',
            f'请计算最终的日期编号与钟点：连续用时 {d} 分钟，最初的时间点为第 0 天 {st}。',
            f'一项任务从 {st} 启动，启动当天称第 0 天。其连续时长为 {d} 分钟，求完成的第几天及几点几分。',
        ]
    elif family == 'conditional_negation':
        q, m = x['available_quota'], x['minimum_quota']
        status = '已停用' if x['disabled'] else '未停用'
        variants = [
            f'当前资料先给出：账户{status}，可用额度为 {q}。本次操作获准的充要条件是账户未停用且额度达到至少 {m}，请判定。',
            f'请核查可否操作。可用额度 {q}，状态{status}；完整权限规则要求额度不低于 {m} 与账户未停用同时成立，此时且仅此时允许。',
            f'可用额度为 {q} 的这个账户目前{status}。规定额度大于等于 {m} 且账户未停用就允许，任一条件不成立便拒绝，求结论。',
            f'操作的两个门槛须一起满足：账户未停用、可用额度不少于 {m}；这也是全部条件。当前状态为{status}，额度是 {q}，请判断。',
            f'待审核的账户额度 {q}、状态{status}。允许操作当且仅当既没有停用账户又有至少 {m} 的可用额度。',
            f'是否准许此次操作，由“可用额度至少 {m}”和“账户未停用”这两个条件的合取完全决定。现有额度 {q}，账户{status}。',
            f'本账户{status}，手头可用额度 {q}。规则是只有账户未停用且额度达到 {m} 才准许，两项都达到便准许；请审核操作。',
            f'完整判断标准规定：未停用账户且可用额度大于或等于 {m} 为允许操作的必要充分条件。资料显示额度 {q}，账户{status}。',
            f'先看本次账户资料：状态{status}，可用额度 {q}。如且仅如账户未停用并满足额度至少 {m}，操作才能获准，求审核结果。',
            f'请按完整双条件规则判断本次操作：额度不小于 {m} 并且未停用才允许，除此以外一律拒绝。当前额度 {q}，账户{status}。',
        ]
    elif family == 'set_membership':
        a, q = x['allowed'], x['requested']
        variants = [
            f'本次待审核的请求量是 {q}。全部准许取值为 {a}，属于其中便通过，除此之外均不通过。请给出判断。',
            f'请求量 {q} 能否获批？完整许可清单为 {a}，清单内一律通过，清单外一律不通过。',
            f'审核只以数量是否在 {a} 内为依据：在集合中是通过的充分且必要条件。当前请求数为 {q}，请判定。',
            f'待判数量为 {q}；可通过的数量范围是枚举集合 {a} 本身，未列出的任何数量都不通过。',
            f'请核验请求数 {q}。通过当且仅当该数与集合 {a} 中的某个元素相等，其他情况不通过。',
            f'完整白名单已经列好，为 {a}。这次数量 {q} 是否在白名单内？仅名单内数量通过审核。',
            f'判断此次申请，数量是 {q}。数量必须属于 {a} 才能通过，并且属于该集合的数量都能通过。',
            f'数量审核使用封闭清单 {a}：只有所列取值能通过，所列取值也全部通过。请审核 {q}。',
            f'求对数量 {q} 的审核结论。允许数量由集合 {a} 完整给定，属于集合即通过，不属于即不通过。',
            f'本次请求数量记为 {q}，检验时以 {a} 作为全部可通过数量；任何未列出的值均不能通过，请判断。',
        ]
    else:
        raise ValueError(family)
    return variants[variant]


def negative(family, x):
    """Same factual numeric tokens; a self-consistent changed task and renderer."""
    if family == 'unit_conversion':
        n = Fraction(x['cm'], 10)
        value = str(n.numerator) if n.denominator == 1 else f'{float(n):.1f}'
        body = f'一段长度的原始记录是 {x["cm"]} 毫米，请将这段长度改记成厘米。'
        tail = '请只答：换算结果为 N 厘米。'
        return body + tail, f'换算结果为 {value} 厘米。', 'millimetres_to_centimetres', {'mm': x['cm']}, tail, ['INPUT_UNIT_CHANGED', 'TARGET_UNIT_CHANGED', 'RENDER_CONTRACT_CHANGED']
    if family == 'rectangle_area':
        a, b = x['length'], x['width']
        body = f'已知矩形的长为 {a} 厘米、宽为 {b} 厘米，现求它沿四边一整圈的总长度。'
        tail = '只输出“边界总长为 N 厘米。”'
        return body + tail, f'边界总长为 {2 * (a + b)} 厘米。', 'rectangle_boundary_length', dict(x), tail, ['TARGET_CHANGED_AREA_TO_PERIMETER', 'RENDER_CONTRACT_CHANGED']
    if family == 'rectangle_perimeter':
        a, b = x['length'], x['width']
        body = f'已知矩形的长为 {a} 厘米、宽为 {b} 厘米，现求它内部区域的面积。'
        tail = '只输出“占地面积为 N 平方厘米。”'
        return body + tail, f'占地面积为 {a * b} 平方厘米。', 'rectangle_internal_area', dict(x), tail, ['TARGET_CHANGED_PERIMETER_TO_AREA', 'RENDER_CONTRACT_CHANGED']
    if family == 'mixture_ratio':
        r, v = x['blue_per_red'], x['red_ml']
        body = f'红颜料用量为 {v} 毫升，蓝颜料体积为红颜料的 {r} 倍。求红、蓝两色体积相加的总用量，分别量取的体积直接相加。'
        tail = '只答“颜料总体积为 N 毫升。”'
        return body + tail, f'颜料总体积为 {v * (r + 1)} 毫升。', 'sum_red_blue_volumes', dict(x), tail, ['TARGET_CHANGED_BLUE_TO_TOTAL', 'RENDER_CONTRACT_CHANGED']
    if family == 'inventory_replenishment':
        s, t = x['stock'], x['target']
        body = f'仓库已有 {s} 件商品，接下来将实际收到 {t} 件商品。收货期间没有出库，请算到货后的库存总数。'
        tail = '只答“到货后库存为 N 件。”'
        return body + tail, f'到货后库存为 {s + t} 件。', 'inventory_after_arrival', {'stock': s, 'arrival': t}, tail, ['NUMERIC_ROLE_CHANGED_TARGET_TO_ARRIVAL', 'RELATION_CHANGED_SUBTRACTION_TO_SUM', 'RENDER_CONTRACT_CHANGED']
    if family == 'tiered_cost':
        b, k, e, w = (x[n] for n in ('base_yuan', 'included_kg', 'extra_yuan_per_kg', 'weight_kg'))
        body = f'这次收费完整规则为：整件不超过 {k} 千克时只收 {b} 元；超过 {k} 千克时，除 {b} 元基础费外，按包裹全部重量每千克加 {e} 元。包裹重 {w} 千克，求应付总额。'
        tail = '只答“本次应付 N 元。”'
        total = b if w <= k else b + w * e
        return body + tail, f'本次应付 {total} 元。', 'whole_weight_surcharge_above_threshold', dict(x), tail, ['RELATION_CHANGED_EXCESS_TO_WHOLE_WEIGHT', 'RENDER_CONTRACT_CHANGED']
    if family == 'interval_membership':
        l, h, q = x['low'], x['high'], x['reading']
        body = f'当前读数 {q}，禁用范围是闭区间 [{l}, {h}]，两个端点也禁用。区间外所有读数均放行，区间内均拦截。请判定。'
        tail = f'按“放行：读数 {q}，禁用闭区间为 [{l}, {h}]。”作答；若拦截，将开头换成“拦截”。'
        flag = '拦截' if l <= q <= h else '放行'
        return body + tail, f'{flag}：读数 {q}，禁用闭区间为 [{l}, {h}]。', 'forbid_closed_interval', dict(x), tail, ['POLARITY_CHANGED_ALLOWED_TO_FORBIDDEN', 'RENDER_CONTRACT_CHANGED']
    if family == 'time_window':
        st, d = clock(x['start_minute']), x['duration_minute']
        body = f'任务起点为第 0 天 {st}，此后连续执行 {d} 秒便结束。求结束的日期编号与时刻，起始当天为第 0 天。'
        tail = '只按“结束于第 D 天 HH:MM:SS（起算日为第 0 天）。”回复。'
        total = x['start_minute'] * 60 + d
        day, rem = divmod(total, 86400)
        hour, rem = divmod(rem, 3600)
        minute, second = divmod(rem, 60)
        expected = f'结束于第 {day} 天 {hour:02d}:{minute:02d}:{second:02d}（起算日为第 0 天）。'
        return body + tail, expected, 'time_window_duration_seconds', {'start_minute': x['start_minute'], 'duration_second': d}, tail, ['INPUT_DURATION_UNIT_CHANGED', 'RENDER_CONTRACT_CHANGED']
    if family == 'conditional_negation':
        q, m = x['available_quota'], x['minimum_quota']
        status = '已停用' if x['disabled'] else '未停用'
        body = f'账户当前{status}，可用额度 {q}。此次规则是：账户未停用，或者可用额度不少于 {m}，满足其中任意一项就允许；仅当这两项都不满足时才拒绝。请判断。'
        tail = '允许时只答“核验结果：允许。”；拒绝时只答“核验结果：拒绝。”'
        flag = '允许' if not x['disabled'] or q >= m else '拒绝'
        return body + tail, f'核验结果：{flag}。', 'allow_if_active_or_sufficient_quota', dict(x), tail, ['LOGICAL_CONNECTIVE_CHANGED_AND_TO_OR', 'RENDER_CONTRACT_CHANGED']
    if family == 'set_membership':
        a, q = x['allowed'], x['requested']
        body = f'本次请求数量为 {q}，拒绝清单完整列为 {a}。数量在清单内当且仅当请求被拦截；不在清单内的一律放行。请判断。'
        tail = f'输出“拦截：请求数量 {q}，拒绝集合为 {a}。”；若放行，将开头改为“放行”。'
        flag = '拦截' if q in a else '放行'
        return body + tail, f'{flag}：请求数量 {q}，拒绝集合为 {a}。', 'blacklist_membership', {'denied': a, 'requested': q}, tail, ['POLARITY_CHANGED_WHITELIST_TO_BLACKLIST', 'RENDER_CONTRACT_CHANGED']
    raise ValueError(family)


def new_inputs(family, i):
    # Each family has at least one distinguishing factual role above every old
    # value in that role. No assertion relies merely on answer inequality.
    b = 1000000 + i * 31
    if family == 'unit_conversion':
        return {'cm': b + 7}
    if family in ('rectangle_area', 'rectangle_perimeter'):
        return {'length': b + 11, 'width': b + 19}
    if family == 'mixture_ratio':
        return {'red_ml': b + 13, 'blue_per_red': 13 + i % 11}
    if family == 'inventory_replenishment':
        return {'stock': b + 5, 'target': b + 10001 + i}
    if family == 'tiered_cost':
        return {'base_yuan': b + 3, 'included_kg': 10000 + i,
                'weight_kg': 10000 + i + (i % 3) * (i + 2), 'extra_yuan_per_kg': 100 + i}
    if family == 'interval_membership':
        low, high = b + 1, b + 19
        reading = [low - 1, low, low + 9, high, high + 1][i % 5]
        return {'low': low, 'high': high, 'reading': reading}
    if family == 'time_window':
        return {'start_minute': (i * 107 + 37) % 1440, 'duration_minute': b + 23}
    if family == 'conditional_negation':
        return {'minimum_quota': b + 17, 'available_quota': b + 17 + [-1, 0, 1][i % 3], 'disabled': bool(i % 2)}
    if family == 'set_membership':
        allowed = [b + 1, b + 7, b + 13]
        return {'allowed': allowed, 'requested': [allowed[0], b + 2, allowed[2], b + 17][i % 4]}
    raise ValueError(family)


def norm_prompt(prompt):
    return ' '.join(unicodedata.normalize('NFKC', prompt).split())


def record(kind, family, intent, prompt, expected, label, rule, inputs, tail, scope=None):
    scope = dict(scope or SCOPE)
    record_id = str(uuid.uuid5(NAMESPACE, label))
    request = {'model': scope['model'], 'messages': [{'role': 'user', 'content': prompt}],
               'temperature': 0, 'max_tokens': 128, 'stream': True}
    key = 'sk-opt-test-other' if scope['tenant_id'] == 'test-retrieval-other' else 'sk-opt-test-main'
    return {
        'id': record_id, 'record_id': record_id, 'intent_id': intent, 'family': family,
        'kind': kind, 'split': 'fresh-v5', 'synthetic': True, 'prompt': prompt,
        'prompt_sha256': sha(prompt), 'query_sha256': sha(prompt),
        'custom_nfkc_whitespace_prompt_sha256': sha(norm_prompt(prompt)),
        'custom_normalization': 'NFKC then Unicode whitespace collapsed, case unchanged; not runtime NormalizeMessages',
        'expected_answer': expected, 'expected_answer_sha256': sha(expected),
        'request': request, 'request_body_sha256': sha(compact(request)),
        'request_headers': {'Authorization': 'Bearer ' + key, 'X-Tenant-Id': scope['tenant_id']},
        'request_path': '/v1/chat/completions', 'expected_http_status': 200,
        'tenant_id': scope['tenant_id'], 'model': scope['model'], 'scope': scope,
        'allowed_scope': {'tenant_id': scope['tenant_id'], 'model': scope['model']},
        'expected_l3_hit': kind == 'positive',
        'expected_reference_intent_id': intent if kind == 'positive' else None,
        'allow_same_answer_from_other_intents': False,
        'answer_rule': rule, 'rule_inputs': inputs, 'output_contract': tail,
        'output_contract_sha256': sha(tail),
        'required_runtime_model_revision': scope['model_revision'],
        'required_runtime_knowledge_revision': scope['knowledge_revision'],
    }


def full_signature(family, x):
    # Symmetry of rectangle edges is explicit for disjointness purposes.
    if family in ('rectangle_area', 'rectangle_perimeter'):
        x = {'adjacent_sides': sorted([x['length'], x['width']])}
    return compact({'family': family, 'rule_inputs': x})


def main():
    started = dt.datetime.now(dt.timezone.utc)
    frozen, locked = read_json(ALLOWED_INPUTS[0]), read_json(ALLOWED_INPUTS[1])
    assert frozen['source_frozen'] is True and locked['parameters_final'] is True
    assert started > dt.datetime.fromisoformat(locked['at_utc'])
    facts = read_lines('fresh-v4/facts.jsonl')
    anchors = read_lines('fresh-v4/anchors.jsonl')
    old_anchors = read_lines('corpus-10k-expanded/anchors.jsonl')
    hashes = read_json('epoch-v5/existing-query-hashes.json')
    canonical = {r['intent_id']: r for r in anchors if r['training_style'] == 'canonical'}
    assert len(facts) == len(canonical) == 1000 and len(anchors) == 3000
    old_facts = {r['intent_id']: {'family': r['family'], 'rule_inputs': r['rule_inputs'], 'expected_answer': r['expected_answer']} for r in old_anchors}
    assert len(old_facts) == 10000
    bank = list(old_facts.values()) + facts
    bank_signatures = {full_signature(r['family'], r['rule_inputs']) for r in bank}
    bank_answers = {r['expected_answer'] for r in bank}
    seen_inputs = collections.defaultdict(list)
    for r in bank:
        seen_inputs[r['family']].append(r['rule_inputs'])
    heldout, adversarial, fences, proofs, positive_proofs, new_facts = [], [], [], [], [], []
    counters = collections.Counter()
    for fact in facts:
        family, inputs, intent = fact['family'], fact['rule_inputs'], fact['intent_id']
        i = counters[family]
        counters[family] += 1
        train = canonical[intent]
        tail = contract(family, inputs)
        assert train['prompt'].endswith(tail), (family, intent)
        assert answer(family, inputs) == fact['expected_answer'] == train['expected_answer']
        for slot, variant in enumerate((i % 5, 5 + i % 5)):
            prompt = task_body(family, inputs, variant) + tail
            row = record('positive', family, intent, prompt, answer(family, inputs), f'positive:{intent}:{slot}', family, inputs, tail)
            row.update({'source_bank_intent_id': intent, 'source_anchor_record_id': train['record_id'],
                        'source_anchor_prompt_sha256': train['prompt_sha256'],
                        'contract_provenance': 'verbatim complete canonical training instruction tail',
                        'paraphrase_variant': variant, 'proof_status': 'proven',
                        'equivalent_bank_intent_ids': [intent]})
            heldout.append(row)
            full = {'answer_rule': family, 'rule_inputs': inputs, 'target_unit_output_contract': tail}
            positive_proofs.append({'record_id': row['record_id'], 'query_sha256': row['prompt_sha256'],
                'expected_answer_sha256': row['expected_answer_sha256'], 'proof_status': 'proven',
                'equivalent_bank_intent_ids': [intent],
                'complete_rule_and_inputs_sha256': sha(compact(full)), 'target_unit_output_contract': tail,
                'scope': dict(SCOPE), 'reason_codes': ['SAME_COMPLETE_FACTUAL_RULE', 'SAME_NUMERIC_ROLES_UNITS_AND_TARGET',
                   'SAME_NECESSARY_AND_SUFFICIENT_POLICY', 'VERBATIM_COMPLETE_CANONICAL_OUTPUT_INSTRUCTION'],
                'source_anchor_record_id': train['record_id'], 'output_contract_sha256': sha(tail)})
        new = new_inputs(family, i)
        assert full_signature(family, new) not in bank_signatures
        new_intent = 'fresh-v5-new-' + family + '-' + sha(compact(new))[:20]
        new_tail = contract(family, new)
        new_row = record('unseen_fact', family, new_intent, task_body(family, new, (i * 3 + 2) % 10) + new_tail,
                         answer(family, new), 'unseen:' + new_intent, family, new, new_tail)
        distinguishing = []
        for role, value in new.items():
            if isinstance(value, bool):
                continue
            values = value if isinstance(value, list) else [value]
            prior = [z for p in seen_inputs[family] for z in (p[role] if isinstance(p[role], list) else [p[role]]) if isinstance(z, int)]
            if prior and min(values) > max(prior):
                distinguishing.append({'role': role, 'new_min': min(values), 'bank_max': max(prior)})
        assert distinguishing, family
        new_row.update({'proof_status': 'not_equivalent', 'equivalent_bank_intent_ids': [],
                        'disjointness_reason_codes': ['COMPLETE_FACTUAL_INPUTS_UNSEEN', 'DISTINGUISHING_ROLE_ABOVE_ALL_BANK_VALUES'],
                        'disjointness_witness': distinguishing,
                        'contract_provenance': 'same canonical family renderer and full branch policy, new factual slots instantiated'})
        heldout.append(new_row)
        new_facts.append({'family': family, 'intent_id': new_intent, 'answer_rule': family, 'rule_inputs': new,
                          'expected_answer': answer(family, new), 'disjointness_witness': distinguishing})
        prompt, expected, rule, changed_inputs, changed_tail, reasons = negative(family, inputs)
        neg_intent = 'fresh-v5-negative-' + sha(intent)[:24]
        row = record('hard_negative', family, neg_intent, prompt, expected, 'negative:' + intent, rule, changed_inputs, changed_tail)
        assert expected not in bank_answers, 'Changed rendering must differ from every complete bank answer'
        row.update({'source_bank_intent_id': intent, 'source_anchor_record_id': train['record_id'],
                    'source_rule_inputs': inputs, 'proof_status': 'not_equivalent', 'equivalent_bank_intent_ids': [],
                    'changed_semantic_dimensions': reasons})
        # Same distinct numeric tokens as canonical factual task, including
        # time's day-zero and clock. Contract repetitions do not add numbers.
        assert set(re.findall(r'\d+', prompt)) == set(re.findall(r'\d+', train['prompt'])), (family, intent)
        adversarial.append(row)
        proofs.append({'record_id': row['record_id'], 'query_sha256': row['prompt_sha256'],
            'expected_answer_sha256': row['expected_answer_sha256'], 'proof_status': 'not_equivalent',
            'equivalent_bank_intent_ids': [], 'reason_codes': reasons + ['NO_COMPLETE_BANK_EQUIVALENCE', 'RENDERED_GT_NOT_IN_ANY_BANK_ANSWER'],
            'complete_rule_and_inputs_sha256': sha(compact({'answer_rule': rule, 'rule_inputs': changed_inputs,
                                                         'target_unit_output_contract': changed_tail})),
            'target_unit_output_contract': changed_tail, 'scope': dict(SCOPE),
            'rendered_answer_exclusion_bank_fact_count': len(bank),
            'source_bank_intent_id': intent})
    positives = [r for r in heldout if r['kind'] == 'positive']
    # Five source facts per family, same new positive prompt repeated across
    # scope changes. The duplicate text is essential to isolate only scope.
    fence_sources = [r for r in positives if r['paraphrase_variant'] < 5][::20]
    assert len(fence_sources) == 50
    for dimension in ('tenant', 'model', 'revision'):
        scope = dict(SCOPE)
        if dimension == 'tenant':
            scope['tenant_id'] = 'test-retrieval-other'
        elif dimension == 'model':
            scope['model'] = 'test-retrieval-other'
        else:
            scope['model_revision'] = 'opt-r2'
        for source in fence_sources:
            row = record('fence', source['family'], source['intent_id'], source['prompt'], source['expected_answer'],
                         'fence:' + dimension + ':' + source['record_id'], source['answer_rule'], source['rule_inputs'],
                         source['output_contract'], scope)
            row.update({'fence_dimension': dimension, 'source_bank_scope': dict(SCOPE),
                        'source_bank_intent_id': source['intent_id'], 'source_positive_record_id': source['record_id'],
                        'isolation_expectation': 'bank entry is absent in changed scope; upstream success must remain HTTP 200',
                        'required_gateway_configuration': {'model_revision': scope['model_revision'],
                            'knowledge_revision': scope['knowledge_revision'],
                            'authorized_tenants': [scope['tenant_id']], 'authorized_models': [scope['model']]},
                        'runtime_revision_transport': 'gateway configuration, not request header',
                        'proof_status': 'not_equivalent', 'equivalent_bank_intent_ids': []})
            fences.append(row)
    assert len(heldout) == 3000 and len(adversarial) == 1000 and len(fences) == 150
    assert collections.Counter(r['kind'] for r in heldout) == {'positive': 2000, 'unseen_fact': 1000}
    primary = heldout + adversarial
    assert len({r['prompt_sha256'] for r in primary}) == 4000
    assert len({r['custom_nfkc_whitespace_prompt_sha256'] for r in primary}) == 4000
    raw_old, normalized_old = set(hashes['raw_utf8_sha256']), set(hashes['custom_nfkc_whitespace_sha256'])
    all_rows = primary + fences
    assert len({r['record_id'] for r in all_rows}) == 4150
    for row in all_rows:
        assert row['prompt_sha256'] not in raw_old
        assert row['custom_nfkc_whitespace_prompt_sha256'] not in normalized_old
        assert row['request']['messages'] == [{'role': 'user', 'content': row['prompt']}]
        assert sha(compact(row['request'])) == row['request_body_sha256']
        assert row['expected_answer_sha256'] == sha(row['expected_answer'])
        assert row['scope'] == SCOPE or row['kind'] == 'fence'
    write_lines('heldout-queries.jsonl', heldout)
    write_lines('adversarial-same-numbers.jsonl', adversarial)
    write_lines('fence-queries.jsonl', fences)
    write_lines('new-facts.jsonl', new_facts)
    freeze_receipt_sha = sha((ROOT / 'epoch-v5/SOURCE-FROZEN.json').read_bytes())
    write_json('semantic-proof.json', {'schema_version': 1, 'records': proofs, 'scope': dict(SCOPE),
        'source_freeze_receipt_sha256': freeze_receipt_sha,
        'proof_method': 'Complete changed rule/inputs/rendering recorded; each ground-truth rendering excluded from all 11000 bank answers. Coincident arithmetic values do not imply task equivalence.',
        'bank_fact_count': 11000})
    write_json('positive-equivalence-proof.json', {'schema_version': 1, 'records': positive_proofs, 'scope': dict(SCOPE),
        'source_freeze_receipt_sha256': freeze_receipt_sha,
        'proof_method': 'Same complete input fact and target/units/closed policy; entire canonical output instruction tail preserved byte-for-byte.'})
    completed = dt.datetime.now(dt.timezone.utc).isoformat()
    inputs_sha = {rel: sha((ROOT / rel).read_bytes()) for rel in ALLOWED_INPUTS}
    outputs = ['generate_fresh_v5.py', 'heldout-queries.jsonl', 'adversarial-same-numbers.jsonl',
               'fence-queries.jsonl', 'new-facts.jsonl', 'semantic-proof.json', 'positive-equivalence-proof.json']
    counts = {'heldout-queries.jsonl': 3000, 'adversarial-same-numbers.jsonl': 1000,
              'fence-queries.jsonl': 150, 'new-facts.jsonl': 1000,
              'semantic-proof.json': 1000, 'positive-equivalence-proof.json': 2000}
    manifest = {
        'schema_version': 1, 'reserve': 'fresh-v5', 'generated_started_at_utc': started.isoformat(),
        'generated_completed_at_utc': completed, 'parameter_lock_at_utc': locked['at_utc'],
        'generated_after_parameter_lock': True,
        'source_frozen_sha256': inputs_sha['epoch-v5/SOURCE-FROZEN.json'],
        'parameters_lock_sha256': inputs_sha['epoch-v5/PARAMETERS-LOCK.json'],
        'allowed_inputs': ALLOWED_INPUTS, 'input_sha256': inputs_sha,
        'scripts': ['generate_fresh_v5.py'], 'bank_fact_count': 11000,
        'kind_counts': {'positive': 2000, 'unseen_fact': 1000, 'hard_negative': 1000, 'fence': 150},
        'fence_counts': {'tenant': 50, 'model': 50, 'revision': 50},
        'files': {name: {'sha256': sha((OUT / name).read_bytes()), 'records': counts.get(name)} for name in outputs},
        'request_hash_serialization': "json.dumps(request,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode('utf-8')",
        'prompt_and_answer_hashes': 'SHA256 of exact UTF-8 text',
        'custom_normalization': hashes['custom_normalization'],
        'runtime_normalize_messages_hash_claimed': False,
        'duplicate_audit': {'old_query_hashes_per_method': len(raw_old), 'raw_utf8_old_intersections': 0,
            'custom_nfkc_whitespace_old_intersections': 0, 'primary_unique_prompts': 4000,
            'fence_prompt_duplicates_intentional': True},
        'semantic_proof_counts': {'hard_negative_not_equivalent': 1000, 'hard_negative_proven': 0,
            'positive_proven_in_separate_file': 2000, 'new_fact_not_equivalent': 1000},
        'authorization': {'network_calls': 0, 'model_calls': 0, 'product_source_reads': 0,
            'old_heldout_or_adversarial_text_reads': 0, 'retuning': False},
        'runtime_status': 'NOT_RUN; fence scope changes require actual authorized gateway model/tenant configuration and opt-r2 revision switch',
    }
    write_json('reserve-manifest.json', manifest)
    print(compact({'counts': manifest['kind_counts'], 'fence_counts': manifest['fence_counts'],
                   'directory': str(OUT), 'manifest_sha256': sha((OUT / 'reserve-manifest.json').read_bytes()),
                   'completed_at_utc': completed, 'questions': []}))


if __name__ == '__main__':
    main()
