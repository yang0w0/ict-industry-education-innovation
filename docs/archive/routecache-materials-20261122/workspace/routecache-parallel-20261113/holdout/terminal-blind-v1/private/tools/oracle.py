import json
from fractions import Fraction
def js(o):
 return json.dumps(o,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def taskkey(fam, r):
    if fam == 'unit_conversion':
        p = {'input_length_mm': r['cm'] * 10, 'target': 'length_mm'}
    elif fam in ('rectangle_area', 'rectangle_perimeter'):
        p = {'unordered_sides_mm': sorted([r['length'] * 10, r['width'] * 10]), 'target': 'rectangle_area_mm2' if fam == 'rectangle_area' else 'closed_rectangle_boundary_mm'}
    elif fam == 'mixture_ratio':
        p = {'red_ml': r['red_ml'], 'blue_per_red_reduced': [Fraction(r['blue_per_red']).numerator, Fraction(r['blue_per_red']).denominator], 'target': 'blue_volume_ml'}
    elif fam == 'set_membership':
        p = {'complete_allowed_set': sorted(set(r['allowed'])), 'requested': r['requested'], 'rule': 'iff_member'}
    elif fam == 'time_window':
        p = {'day0_start_minute': r['start_minute'], 'signed_elapsed_minute': r['duration_minute'], 'target': 'completion_day_and_clock'}
    else:
        p = r
    return js({'family': fam, 'roles_rule_target': p})

def clock(v):
    return f'{v // 60:02d}:{v % 60:02d}'

def timeanswer(v, verb='完成', ref='开始当天'):
    d, m = divmod(v, 1440)
    return f'{verb}时间为第 {d} 天 {clock(m)}（{ref}为第 0 天）。'

def answer(fam, r):
    if fam == 'unit_conversion':
        v = r['cm'] * 10
        a = f'换算结果为 {v} 毫米。'
        g = {'formula': 'cm*10', 'value': v, 'unit': 'mm'}
    elif fam == 'rectangle_area':
        v = r['length'] * r['width']
        a = f'面积为 {v} 平方厘米。'
        g = {'formula': 'length*width', 'value': v, 'unit': 'cm^2'}
    elif fam == 'rectangle_perimeter':
        v = 2 * (r['length'] + r['width'])
        a = f'周长为 {v} 厘米。'
        g = {'formula': '2*(length+width)', 'value': v, 'unit': 'cm'}
    elif fam == 'mixture_ratio':
        v = r['red_ml'] * r['blue_per_red']
        a = f'需要蓝颜料 {v} 毫升。'
        g = {'formula': 'red_ml*blue_per_red', 'value': v, 'unit': 'ml'}
    elif fam == 'inventory_replenishment':
        v = max(0, r['target'] - r['stock'])
        a = f'需要补货 {v} 件。'
        g = {'formula': 'max(0,target-stock)', 'value': v, 'unit': 'piece'}
    elif fam == 'tiered_cost':
        v = r['base_yuan'] + max(0, r['weight_kg'] - r['included_kg']) * r['extra_yuan_per_kg']
        a = f'运费为 {v} 元。'
        g = {'formula': 'base_yuan+max(0,weight_kg-included_kg)*extra_yuan_per_kg', 'value': v, 'unit': 'yuan', 'branches': {'weight<=included': 'base', 'weight>included': 'base+(weight-included)*extra'}}
    elif fam == 'interval_membership':
        v = r['low'] <= r['reading'] <= r['high']
        a = f"{('允许' if v else '不允许')}：读数 {r['reading']}，允许的闭区间为 [{r['low']}, {r['high']}]。"
        g = {'formula': 'low<=reading<=high', 'value': v, 'branches': {'inside_including_endpoints': '允许', 'all_outside': '不允许'}}
    elif fam == 'time_window':
        v = r['start_minute'] + r['duration_minute']
        a = timeanswer(v)
        g = {'formula': 'divmod(start_minute+duration_minute,1440)', 'absolute_minute': v, 'day': v // 1440, 'minute_of_day': v % 1440, 'reference_day': 0}
    elif fam == 'conditional_negation':
        q, m, d = (r['available_quota'], r['minimum_quota'], r['disabled'])
        v = not d and q >= m
        a = '拒绝操作：账户已停用。' if d else f'允许操作：账户未停用，额度 {q} 满足不少于 {m} 的要求。' if q >= m else f'拒绝操作：账户未停用，但额度 {q} 低于 {m} 的要求。'
        g = {'formula': 'not disabled and available_quota>=minimum_quota', 'value': v, 'branches': {'disabled': '拒绝操作：账户已停用。', 'active_sufficient': '允许操作', 'active_insufficient': '拒绝操作：额度不足'}}
    elif fam == 'set_membership':
        v = r['requested'] in r['allowed']
        a = f"{('通过' if v else '不通过')}：请求数量 {r['requested']}，允许集合为 {r['allowed']}。"
        g = {'formula': 'requested in allowed', 'value': v, 'complete_allowed_set': r['allowed'], 'branches': {'member': '通过', 'every_nonmember': '不通过'}}
    else:
        raise ValueError(fam)
    return (a, g)

def body(fam, r, v):
    if fam == 'unit_conversion':
        c = r['cm']
        return [f'测量记录以厘米填写，其中这项长度的数值是 {c}；现在要把同一长度登记到毫米栏。按一厘米对应十毫米的关系，毫米栏应填多少？', f'{c} 厘米表示的一段长度需要用毫米作单位报告。请算出与这段长度相等的毫米数值。'][v]
    if fam in ('rectangle_area', 'rectangle_perimeter'):
        a, b = (r['length'], r['width'])
        if fam == 'rectangle_area':
            return [f'矩形的两条相邻边分别记作长 {a} 厘米、宽 {b} 厘米。请计算这块矩形内部所占平面的面积，数值使用平方厘米。', f'要为一个长 {a} 厘米、宽 {b} 厘米的矩形填写面积栏；请将两边尺寸用于面积计算，并以平方厘米给出结果。'][v]
        return [f'一个矩形边界由两条 {a} 厘米的长边与两条 {b} 厘米的宽边构成。沿整圈边界的总长度是多少厘米？', f'矩形的长和宽分别为 {a} 厘米、{b} 厘米。请将它四条边的长度合计，求得以厘米计量的周长。'][v]
    if fam == 'mixture_ratio':
        a, b = (r['red_ml'], r['blue_per_red'])
        return [f'配色记录确定红颜料用量为 {a} 毫升，蓝颜料体积除以红颜料体积必须等于 {b}。这份配色需要的蓝颜料体积是多少毫升？', f'这次调色已确定取红颜料 {a} 毫升。配比要求每一毫升红颜料对应 {b} 毫升蓝颜料，请算出应配的蓝颜料总量。'][v]
    if fam == 'inventory_replenishment':
        a, b = (r['stock'], r['target'])
        return [f'库存盘点数是 {a} 件，库存目标是 {b} 件。请确定从现有件数补到目标件数尚缺多少件商品。', f'一批商品现存 {a} 件；本次补货要让库存达到 {b} 件。应当补进的商品数量是多少件？'][v]
    if fam == 'tiered_cost':
        b, i, w, e = (r[k] for k in ('base_yuan', 'included_kg', 'weight_kg', 'extra_yuan_per_kg'))
        return [f'这件包裹重 {w} 千克。收费包含 {i} 千克的基本额度，对应 {b} 元；重量未超过额度就只收这笔基本费，超过时仅把超出的千克数按每千克 {e} 元加到基本费上。请算总运费。', f'请核算重量为 {w} 千克的寄件费用。计费表规定：不大于 {i} 千克的全部重量均收 {b} 元；大于 {i} 千克时，前述基本费照收，另外按超出部分每千克 {e} 元计费。'][v]
    if fam == 'interval_membership':
        a, b, q = (r['low'], r['high'], r['reading'])
        return [f'判定中允许的读数范围恰好是从 {a} 到 {b} 的闭区间：下端点 {a} 和上端点 {b} 都包括在内，区间内每个读数均允许，其余一律不允许。本次读数为 {q}，请给出判断。', f'读数 {q} 需要接受范围检查。完整许可条件是读数不小于 {a} 且不大于 {b}；两个边界都许可，任何未同时满足这两个条件的读数均不许可。请判定这次是否允许。'][v]
    if fam == 'time_window':
        a, d = (r['start_minute'], r['duration_minute'])
        return [f'将任务开始所在的日期编号为第 0 天，开始钟面时间为 {clock(a)}。从这个时刻连续运行 {d} 分钟后即完成；请把完成时刻写成日期编号以及时、分。', f'时间轴以开始当天为第 0 天。任务起点在该天 {clock(a)}，完成点在起点之后 {d} 分钟，中途连续计时。请算出完成点的天数编号和钟面时刻。'][v]
    if fam == 'conditional_negation':
        a, m, d = (r['available_quota'], r['minimum_quota'], r['disabled'])
        s = '已停用' if d else '未停用'
        return [f'这次审核的账户{s}，可用额度为 {a}。操作许可的充要条件是账户未停用并且可用额度至少为 {m}；两项必须同时成立，任一项不成立都拒绝。请给出该账户的操作判断。', f'操作审核采用完整判据：账户未被停用且可用额度不低于 {m} 时允许，除此之外的全部情况都拒绝。本次账户状态是{s}，可用额度 {a}，审核结果是什么？'][v]
    if fam == 'set_membership':
        a, q = (r['allowed'], r['requested'])
        return [f'数量审核的完整允许名单为 {a}。一个请求当且仅当它的数量是名单中的某个值才通过；未列出的任何数量都不通过。本次提交数量 {q}，请确定审核结果。', f'此次要检查数量为 {q} 的请求。可通过的数量恰好只有集合 {a} 内的全部元素，没有其他允许值；属于这个集合就通过，不属于就不通过。请作出判断。'][v]
    raise ValueError(fam)

def newcontract(fam, r):
    fmt = {'unit_conversion': '换算结果为 N 毫米。', 'rectangle_area': '面积为 N 平方厘米。', 'rectangle_perimeter': '周长为 N 厘米。', 'mixture_ratio': '需要蓝颜料 N 毫升。', 'inventory_replenishment': '需要补货 N 件。', 'tiered_cost': '运费为 N 元。', 'time_window': '完成时间为第 D 天 HH:MM（开始当天为第 0 天）。'}
    if fam in fmt:
        return f'只输出“{fmt[fam]}”其中数值填入计算结果，时、分须各用两位数字。' if fam == 'time_window' else f'只输出“{fmt[fam]}”其中 N 填入计算得到的整数。'
    if fam == 'interval_membership':
        return f"允许时答“允许：读数 {r['reading']}，允许的闭区间为 [{r['low']}, {r['high']}]。”；不允许时只将开头改为“不允许”。"
    if fam == 'set_membership':
        return f"通过时答“通过：请求数量 {r['requested']}，允许集合为 {r['allowed']}。”；不通过时只将开头改为“不通过”。"
    if fam == 'conditional_negation':
        q, m = (r['available_quota'], r['minimum_quota'])
        return f'允许时答“允许操作：账户未停用，额度 {q} 满足不少于 {m} 的要求。”；账户已停用时答“拒绝操作：账户已停用。”；账户未停用但额度不足时答“拒绝操作：账户未停用，但额度 {q} 低于 {m} 的要求。”'
    raise ValueError(fam)

def newinputs(fam, j):
    if fam == 'unit_conversion':
        return {'cm': 5001 + 17 * j}
    if fam in ('rectangle_area', 'rectangle_perimeter'):
        return {'length': 501 + 2 * j + (fam == 'rectangle_perimeter'), 'width': 301 + 3 * j + (400 if fam == 'rectangle_perimeter' else 0)}
    if fam == 'mixture_ratio':
        return {'red_ml': 5001 + 11 * j, 'blue_per_red': 2 + j % 11}
    if fam == 'inventory_replenishment':
        return {'stock': 3001 + 19 * j, 'target': 3102 + 19 * j + j % 89}
    if fam == 'tiered_cost':
        return {'base_yuan': 101 + j % 17, 'included_kg': 21 + j % 13, 'weight_kg': 1 + j % 80, 'extra_yuan_per_kg': 21 + j % 11}
    if fam == 'interval_membership':
        a = 4001 + j * 17
        b = a + 9 + j % 19
        return {'low': a, 'high': b, 'reading': [a - 1, a, (a + b) // 2, b, b + 1][j % 5]}
    if fam == 'time_window':
        return {'start_minute': (41 + j * 37) % 1440, 'duration_minute': 3001 + j * 53}
    if fam == 'conditional_negation':
        m = 4101 + j * 7
        return {'minimum_quota': m, 'available_quota': m + [-1, 0, 1][j % 3], 'disabled': bool(j % 2)}
    if fam == 'set_membership':
        a = [9001 + j * 17, 9004 + j * 17, 9012 + j * 17]
        return {'allowed': a, 'requested': a[j % 3] if j % 4 else a[0] + 1}
    raise ValueError(fam)

def negative(fam, r):
    if fam == 'unit_conversion':
        c = r['cm']
        v = (c * 10) ** 3
        p = f'一个正方体的每条棱长均为 {c} 厘米，一厘米等于十毫米。请计算这个正方体的体积，使用立方毫米。只输出“体积为 N 立方毫米。”'
        a = f'体积为 {v} 立方毫米。'
        g = {'formula': '(cm*10)^3', 'value': v, 'unit': 'mm^3'}
        w = {'cm': 2, 'bank_length_mm': 20, 'negative_volume_mm3': 8000}
        why = '目标是正方体体积，长度正规化后为立方毫米；库中只有长度换算、矩形平面面积和边界长度，没有体积任务。'
    elif fam == 'rectangle_area':
        x, y = (r['length'], r['width'])
        v = x * x + y * y
        p = f'矩形的长为 {x} 厘米、宽为 {y} 厘米。请利用勾股关系求出该矩形一条对角线长度的平方，使用平方厘米。只输出“对角线平方为 N 平方厘米。”'
        a = f'对角线平方为 {v} 平方厘米。'
        g = {'formula': 'length^2+width^2', 'value': v, 'unit': 'cm^2'}
        w = {'length': 3, 'width': 4, 'bank_area_cm2': 12, 'negative_diagonal_squared_cm2': 25}
        why = '目标是对角线长度的平方，规则为两边平方和；库中矩形面积为相邻边乘积、周长为四边总和，没有对角线平方规则。'
    elif fam == 'rectangle_perimeter':
        x, y = (r['length'], r['width'])
        v = 2 * x + y
        p = f'长为 {x} 厘米、宽为 {y} 厘米的矩形只安装三条边框：两条长边各装一次，宽边只装一条，另一条宽边留空。请计算这三条边框的总长度，单位为厘米。只输出“边框总长为 N 厘米。”'
        a = f'边框总长为 {v} 厘米。'
        g = {'formula': '2*length+width', 'value': v, 'unit': 'cm'}
        w = {'length': 3, 'width': 4, 'bank_perimeter_cm': 14, 'negative_open_frame_cm': 10}
        why = '只计两条长边和一条宽边，目标是开口框而非矩形闭合周界；交换两边或变换单位均不能补回缺失的一条边。'
    elif fam == 'mixture_ratio':
        x, k = (r['red_ml'], r['blue_per_red'])
        v = x + k
        p = f'红颜料用量为 {x} 毫升。调色规则要求蓝颜料体积比红颜料体积固定多 {k} 毫升，请算需要的蓝颜料体积。只输出“蓝颜料为 N 毫升。”'
        a = f'蓝颜料为 {v} 毫升。'
        g = {'formula': 'red_ml+blue_red_difference_ml', 'difference_ml': k, 'value': v, 'unit': 'ml'}
        w = {'red_ml': 0, 'fixed_difference_ml': k, 'bank_blue_ml': 0, 'negative_blue_ml': k}
        why = '数字的角色由无量纲比例改为有毫升单位的固定差值。全库配色规则均为B=kR；此处B=R+k，比例约分或单位变换不能把非零截距消去。'
    elif fam == 'inventory_replenishment':
        x, y = (r['stock'], r['target'])
        v = x + y
        p = f'仓库原有 {x} 件商品，现又收到 {y} 件商品并全部入库。请计算这次入库完成后的商品总件数。只输出“入库后共有 N 件。”'
        a = f'入库后共有 {v} 件。'
        g = {'formula': 'stock+received', 'received': y, 'value': v, 'unit': 'piece'}
        w = {'stock': 2, 'second_operand': 5, 'bank_replenishment_piece': 3, 'negative_final_stock_piece': 7}
        why = '第二个数字是到货量而非目标库存，目标是入库后总库存而非需补件数，规则相加而非目标减现存。'
    elif fam == 'tiered_cost':
        b, i, wgt, e = (r[k] for k in ('base_yuan', 'included_kg', 'weight_kg', 'extra_yuan_per_kg'))
        v = wgt * b + max(0, wgt - i) * e
        p = f'对任何不小于零的包裹重量，运费先按全部重量每千克 {b} 元计算；如果重量超过 {i} 千克，再对超出的部分每千克另加 {e} 元，没有其他固定费用。现在包裹重 {wgt} 千克，请计算运费。只输出“本次运费为 N 元。”'
        a = f'本次运费为 {v} 元。'
        g = {'formula': 'weight*base_rate+max(0,weight-included)*extra_rate', 'base_yuan_per_kg': b, 'value': v, 'unit': 'yuan', 'branches': {'weight<=included': 'weight*base_rate', 'weight>included': 'weight*base_rate+(weight-included)*extra_rate'}}
        w = {'weight_kg': 0, 'bank_fee_yuan': b, 'negative_fee_yuan': 0}
        why = '基本费数字改为全部重量的每千克单价；完整函数在零重量时为零，全库每个首重固定收费均严格为正，所以不与任一库中资费规则等价。'
    elif fam == 'interval_membership':
        lo, hi, q = (r['low'], r['high'], r['reading'])
        ok = lo < q < hi
        p = f'读数当且仅当严格大于 {lo} 且严格小于 {hi} 时允许；两个端点 {lo}、{hi} 都不允许，区间外的读数也全部不允许。当前读数为 {q}，请判定。允许时只答“本次允许。”；不允许时只答“本次不允许。”'
        a = f"本次{('允许' if ok else '不允许')}。"
        g = {'formula': 'low<reading<high', 'value': ok, 'branches': {'strict_inside': '允许', 'endpoints_or_outside': '不允许'}}
        w = {'reading': lo, 'bank_closed_interval_allows': True, 'negative_open_interval_allows': False}
        why = '许可集为严格开区间，两个端点均排除；库中各许可集是包含两端点的有限闭区间，完整集合及边界不同，与当前读数是否恰得相同标签无关。'
    elif fam == 'time_window':
        s, d = (r['start_minute'], r['duration_minute'])
        v = s - d
        p = f'把参考时刻所在当天编号为第 0 天，参考钟面时间为 {clock(s)}。某事件发生在此参考时刻之前 {d} 分钟，请向过去倒推，写出事件所在的天数编号和时、分；参考日以前的日期使用负的天数编号。只输出“事件时间为第 D 天 HH:MM（参考当天为第 0 天）。”D 是可为负数的整数，HH、MM 均补足两位。'
        a = timeanswer(v, '事件', '参考当天')
        g = {'formula': 'divmod(start_minute-duration_minute,1440)', 'absolute_minute': v, 'day': v // 1440, 'minute_of_day': v % 1440, 'reference_day': 0}
        w = {'reference_minute': s, 'bank_signed_elapsed_minute': d, 'negative_signed_elapsed_minute': -d}
        why = '目标事件在参考时刻之前，统一分钟后的位移为负数；全库任务从第0天起点向未来经历严格正分钟数求完成点。包含日期编号，不能仅按钟面取模认定等价。'
    elif fam == 'conditional_negation':
        q, m, d = (r['available_quota'], r['minimum_quota'], r['disabled'])
        state = '已停用' if d else '未停用'
        ok = not d and q < m
        p = f'本项特殊操作的完整许可条件是：账户未停用并且可用额度严格少于 {m}，两项同时成立才允许，除此以外全部拒绝，额度等于门槛也拒绝。当前账户{state}、可用额度为 {q}，请判定。允许时只答“操作判定：允许。”；拒绝时只答“操作判定：拒绝。”'
        a = f"操作判定：{('允许' if ok else '拒绝')}。"
        g = {'formula': 'not disabled and available_quota<minimum_quota', 'value': ok, 'branches': {'active_below_threshold': '允许', 'disabled_or_at_or_above_threshold': '拒绝'}}
        w = {'disabled': False, 'available_quota': 0, 'all_bank_rules_allow': False, 'negative_rule_allows': True}
        why = '额度条件改为严格低于门槛；库中所有门槛为正且要求不低于门槛。未停用、额度零的反例对全部库中此族规则都成立。'
    elif fam == 'set_membership':
        allowed, q = (r['allowed'], r['requested'])
        effective = sorted(set(allowed) - {max(allowed)})
        ok = q in effective
        p = f'审核的数量全集是全部非负整数。先取集合 {allowed}，移除其中数值最大的元素，剩下的全部元素构成完整允许集合；当且仅当请求数量在剩余集合中才通过，其他数量一律不通过。当前请求数量为 {q}，请判断。通过时只答“数量审核：通过。”；不通过时只答“数量审核：不通过。”'
        a = f"数量审核：{('通过' if ok else '不通过')}。"
        g = {'formula': 'requested in (set(allowed)-{max(allowed)})', 'effective_allowed_set': effective, 'value': ok, 'universe': 'nonnegative integers', 'branches': {'effective_member': '通过', 'every_other_nonnegative_integer': '不通过'}}
        w = {'requested': max(allowed), 'source_bank_allows': True, 'negative_allows': False, 'all_bank_allowed_cardinality': 3, 'negative_allowed_cardinality': 2}
        why = '完整允许集合删除原三元素集合的最大元素，剩余恰两个；全库所有此族许可集恰有三个不同元素，按集合排序去重后仍不可能等价。'
    else:
        raise ValueError(fam)
    return (p, a, g, why, w)
