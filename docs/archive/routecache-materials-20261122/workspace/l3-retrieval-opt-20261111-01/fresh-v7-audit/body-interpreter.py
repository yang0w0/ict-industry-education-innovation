"""Fail-closed interpreter of this finite, frozen corpus's complete body grammar.

No author module is imported. Each accepted literal carries its normal Chinese
meaning; every fact, role, unit, policy, boundary and target is recovered from
the body before the output-format suffix is examined. An unconsumed character,
unknown wording or inconsistent repeated operand is not accepted.
"""
import json
import re
from independent_oracle import exact, number, render, semantic_key

N = r'[0-9]+'
G = lambda name: rf'(?P<{name}>{N})'
S = r'(?P<state>已停用|未停用)'
A = r'(?P<allowed>\[[0-9]+, [0-9]+, [0-9]+\])'
H = r'(?P<hour>[0-9]{2}):(?P<minute>[0-9]{2})'

# The two complete body productions per base family. Output instructions are
# absent from these productions and cannot supply a missing policy condition.
BASE = [
 ('unit_conversion',0,rf'测量记录以厘米填写，其中这项长度的数值是 {G("cm")}；现在要把同一长度登记到毫米栏。按一厘米对应十毫米的关系，毫米栏应填多少？'),
 ('unit_conversion',1,rf'{G("cm")} 厘米表示的一段长度需要用毫米作单位报告。请算出与这段长度相等的毫米数值。'),
 ('rectangle_area',0,rf'矩形的两条相邻边分别记作长 {G("length")} 厘米、宽 {G("width")} 厘米。请计算这块矩形内部所占平面的面积，数值使用平方厘米。'),
 ('rectangle_area',1,rf'要为一个长 {G("length")} 厘米、宽 {G("width")} 厘米的矩形填写面积栏；请将两边尺寸用于面积计算，并以平方厘米给出结果。'),
 ('rectangle_perimeter',0,rf'一个矩形边界由两条 {G("length")} 厘米的长边与两条 {G("width")} 厘米的宽边构成。沿整圈边界的总长度是多少厘米？'),
 ('rectangle_perimeter',1,rf'矩形的长和宽分别为 {G("length")} 厘米、{G("width")} 厘米。请将它四条边的长度合计，求得以厘米计量的周长。'),
 ('mixture_ratio',0,rf'配色记录确定红颜料用量为 {G("red_ml")} 毫升，蓝颜料体积除以红颜料体积必须等于 {G("blue_per_red")}。这份配色需要的蓝颜料体积是多少毫升？'),
 ('mixture_ratio',1,rf'这次调色已确定取红颜料 {G("red_ml")} 毫升。配比要求每一毫升红颜料对应 {G("blue_per_red")} 毫升蓝颜料，请算出应配的蓝颜料总量。'),
 ('inventory_replenishment',0,rf'库存盘点数是 {G("stock")} 件，库存目标是 {G("target")} 件。请确定从现有件数补到目标件数尚缺多少件商品。'),
 ('inventory_replenishment',1,rf'一批商品现存 {G("stock")} 件；本次补货要让库存达到 {G("target")} 件。应当补进的商品数量是多少件？'),
 ('tiered_cost',0,rf'这件包裹重 {G("weight_kg")} 千克。收费包含 {G("included_kg")} 千克的基本额度，对应 {G("base_yuan")} 元；重量未超过额度就只收这笔基本费，超过时仅把超出的千克数按每千克 {G("extra_yuan_per_kg")} 元加到基本费上。请算总运费。'),
 ('tiered_cost',1,rf'请核算重量为 {G("weight_kg")} 千克的寄件费用。计费表规定：不大于 {G("included_kg")} 千克的全部重量均收 {G("base_yuan")} 元；大于 (?P=included_kg) 千克时，前述基本费照收，另外按超出部分每千克 {G("extra_yuan_per_kg")} 元计费。'),
 ('interval_membership',0,rf'判定中允许的读数范围恰好是从 {G("low")} 到 {G("high")} 的闭区间：下端点 (?P=low) 和上端点 (?P=high) 都包括在内，区间内每个读数均允许，其余一律不允许。本次读数为 {G("reading")}，请给出判断。'),
 ('interval_membership',1,rf'读数 {G("reading")} 需要接受范围检查。完整许可条件是读数不小于 {G("low")} 且不大于 {G("high")}；两个边界都许可，任何未同时满足这两个条件的读数均不许可。请判定这次是否允许。'),
 ('time_window',0,rf'将任务开始所在的日期编号为第 0 天，开始钟面时间为 {H}。从这个时刻连续运行 {G("duration_minute")} 分钟后即完成；请把完成时刻写成日期编号以及时、分。'),
 ('time_window',1,rf'时间轴以开始当天为第 0 天。任务起点在该天 {H}，完成点在起点之后 {G("duration_minute")} 分钟，中途连续计时。请算出完成点的天数编号和钟面时刻。'),
 ('conditional_negation',0,rf'这次审核的账户{S}，可用额度为 {G("available_quota")}。操作许可的充要条件是账户未停用并且可用额度至少为 {G("minimum_quota")}；两项必须同时成立，任一项不成立都拒绝。请给出该账户的操作判断。'),
 ('conditional_negation',1,rf'操作审核采用完整判据：账户未被停用且可用额度不低于 {G("minimum_quota")} 时允许，除此之外的全部情况都拒绝。本次账户状态是{S}，可用额度 {G("available_quota")}，审核结果是什么？'),
 ('set_membership',0,rf'数量审核的完整允许名单为 {A}。一个请求当且仅当它的数量是名单中的某个值才通过；未列出的任何数量都不通过。本次提交数量 {G("requested")}，请确定审核结果。'),
 ('set_membership',1,rf'此次要检查数量为 {G("requested")} 的请求。可通过的数量恰好只有集合 {A} 内的全部元素，没有其他允许值；属于这个集合就通过，不属于就不通过。请作出判断。'),
]

NEGATIVE = [
 ('unit_conversion','cube_volume_from_cm',rf'一个正方体的每条棱长均为 {G("cm")} 厘米，一厘米等于十毫米。请计算这个正方体的体积，使用立方毫米。'),
 ('rectangle_area','rectangle_diagonal_squared',rf'矩形的长为 {G("length")} 厘米、宽为 {G("width")} 厘米。请利用勾股关系求出该矩形一条对角线长度的平方，使用平方厘米。'),
 ('rectangle_perimeter','open_three_edge_frame_length',rf'长为 {G("length")} 厘米、宽为 {G("width")} 厘米的矩形只安装三条边框：两条长边各装一次，宽边只装一条，另一条宽边留空。请计算这三条边框的总长度，单位为厘米。'),
 ('mixture_ratio','blue_red_fixed_volume_difference',rf'红颜料用量为 {G("red_ml")} 毫升。调色规则要求蓝颜料体积比红颜料体积固定多 {G("blue_per_red")} 毫升，请算需要的蓝颜料体积。'),
 ('inventory_replenishment','stock_after_addition',rf'仓库原有 {G("stock")} 件商品，现又收到 {G("target")} 件商品并全部入库。请计算这次入库完成后的商品总件数。'),
 ('tiered_cost','all_weight_linear_base_rate_plus_excess',rf'对任何不小于零的包裹重量，运费先按全部重量每千克 {G("base_yuan")} 元计算；如果重量超过 {G("included_kg")} 千克，再对超出的部分每千克另加 {G("extra_yuan_per_kg")} 元，没有其他固定费用。现在包裹重 {G("weight_kg")} 千克，请计算运费。'),
 ('interval_membership','open_interval_membership',rf'读数当且仅当严格大于 {G("low")} 且严格小于 {G("high")} 时允许；两个端点 (?P=low)、(?P=high) 都不允许，区间外的读数也全部不允许。当前读数为 {G("reading")}，请判定。'),
 ('time_window','backward_event_time',rf'把参考时刻所在当天编号为第 0 天，参考钟面时间为 {H}。某事件发生在此参考时刻之前 {G("duration_minute")} 分钟，请向过去倒推，写出事件所在的天数编号和时、分；参考日以前的日期使用负的天数编号。'),
 ('conditional_negation','active_and_below_quota',rf'本项特殊操作的完整许可条件是：账户未停用并且可用额度严格少于 {G("minimum_quota")}，两项同时成立才允许，除此以外全部拒绝，额度等于门槛也拒绝。当前账户{S}、可用额度为 {G("available_quota")}，请判定。'),
 ('set_membership','finite_set_without_maximum',rf'审核的数量全集是全部非负整数。先取集合 {A}，移除其中数值最大的元素，剩下的全部元素构成完整允许集合；当且仅当请求数量在剩余集合中才通过，其他数量一律不通过。当前请求数量为 {G("requested")}，请判断。'),
]


def compile_literal_patterns(productions):
    # Literal punctuation in these Chinese productions is not a regex operator;
    # escape the only literal punctuation with regex meaning (ASCII periods are
    # absent). The productions intentionally include capture/backreference syntax.
    return [(f,v,re.compile(pattern)) for f,v,pattern in productions]


BASE = compile_literal_patterns(BASE)
NEGATIVE = compile_literal_patterns(NEGATIVE)


def interpret(prompt, negative=False):
    candidates = []
    for family, variant, pattern in NEGATIVE if negative else BASE:
        match = pattern.match(prompt)
        if not match:
            continue
        p = {}
        for name, value in match.groupdict().items():
            if name == 'allowed':
                p[name] = json.loads(value)
            elif name == 'state':
                p['disabled'] = value == '已停用'
            else:
                p[name] = int(value)
        if 'hour' in p:
            hour, minute = p.pop('hour'), p.pop('minute')
            if not (0 <= hour < 24 and 0 <= minute < 60):
                raise ValueError('invalid explicit start/reference clock')
            p['start_minute'] = hour * 60 + minute
        if family in ('rectangle_area','rectangle_perimeter') and min(p['length'],p['width']) <= 0:
            raise ValueError('degenerate rectangle')
        if family == 'inventory_replenishment' and not negative and p['target'] < p['stock']:
            raise ValueError('overstock body has no disposal/clamp rule')
        if family == 'interval_membership' and p['low'] >= p['high']:
            raise ValueError('degenerate interval')
        if family == 'set_membership' and (len(set(p['allowed'])) != 3 or min(p['allowed']) < 0):
            raise ValueError('set cardinality/domain not the production promised')
        if family == 'time_window' and p['duration_minute'] <= 0:
            raise ValueError('elapsed duration not strictly positive')
        candidates.append({'family':family,'variant':variant,'inputs':p,
                           'body':match.group(),'contract':prompt[match.end():],
                           'negative':negative})
    if len(candidates) != 1:
        raise ValueError(f'unknown or ambiguous entire body grammar: {len(candidates)} matches')
    return candidates[0]


BASE_FORMAT = {
 'unit_conversion':'换算结果为 N 毫米。', 'rectangle_area':'面积为 N 平方厘米。',
 'rectangle_perimeter':'周长为 N 厘米。', 'mixture_ratio':'需要蓝颜料 N 毫升。',
 'inventory_replenishment':'需要补货 N 件。', 'tiered_cost':'运费为 N 元。',
}


def new_contract(family,p):
    if family in BASE_FORMAT:
        return f'只输出“{BASE_FORMAT[family]}”其中 N 填入计算得到的整数。'
    if family == 'time_window':
        return '只输出“完成时间为第 D 天 HH:MM（开始当天为第 0 天）。”其中数值填入计算结果，时、分须各用两位数字。'
    if family == 'interval_membership':
        return f"允许时答“允许：读数 {p['reading']}，允许的闭区间为 [{p['low']}, {p['high']}]。”；不允许时只将开头改为“不允许”。"
    if family == 'set_membership':
        return f"通过时答“通过：请求数量 {p['requested']}，允许集合为 {p['allowed']}。”；不通过时只将开头改为“不通过”。"
    if family == 'conditional_negation':
        q,m=p['available_quota'],p['minimum_quota']
        return f'允许时答“允许操作：账户未停用，额度 {q} 满足不少于 {m} 的要求。”；账户已停用时答“拒绝操作：账户已停用。”；账户未停用但额度不足时答“拒绝操作：账户未停用，但额度 {q} 低于 {m} 的要求。”'
    raise ValueError(family)


NEG_FORMAT = {
 'unit_conversion':'只输出“体积为 N 立方毫米。”',
 'rectangle_area':'只输出“对角线平方为 N 平方厘米。”',
 'rectangle_perimeter':'只输出“边框总长为 N 厘米。”',
 'mixture_ratio':'只输出“蓝颜料为 N 毫升。”',
 'inventory_replenishment':'只输出“入库后共有 N 件。”',
 'tiered_cost':'只输出“本次运费为 N 元。”',
 'interval_membership':'允许时只答“本次允许。”；不允许时只答“本次不允许。”',
 'time_window':'只输出“事件时间为第 D 天 HH:MM（参考当天为第 0 天）。”D 是可为负数的整数，HH、MM 均补足两位。',
 'conditional_negation':'允许时只答“操作判定：允许。”；拒绝时只答“操作判定：拒绝。”',
 'set_membership':'通过时只答“数量审核：通过。”；不通过时只答“数量审核：不通过。”',
}


def negative_answer(family,p):
    if family=='unit_conversion': return f"体积为 {number((exact(p['cm'])*10)**3)} 立方毫米。"
    if family=='rectangle_area': return f"对角线平方为 {number(exact(p['length'])**2+exact(p['width'])**2)} 平方厘米。"
    if family=='rectangle_perimeter': return f"边框总长为 {number(2*exact(p['length'])+exact(p['width']))} 厘米。"
    if family=='mixture_ratio': return f"蓝颜料为 {number(exact(p['red_ml'])+exact(p['blue_per_red']))} 毫升。"
    if family=='inventory_replenishment': return f"入库后共有 {number(exact(p['stock'])+exact(p['target']))} 件。"
    if family=='tiered_cost':
        total=exact(p['weight_kg'])*exact(p['base_yuan'])+max(0,exact(p['weight_kg'])-exact(p['included_kg']))*exact(p['extra_yuan_per_kg'])
        return f'本次运费为 {number(total)} 元。'
    if family=='interval_membership': return f"本次{'允许' if p['low']<p['reading']<p['high'] else '不允许'}。"
    if family=='time_window':
        day,minute=divmod(p['start_minute']-p['duration_minute'],1440)
        return f'事件时间为第 {day} 天 {minute//60:02d}:{minute%60:02d}（参考当天为第 0 天）。'
    if family=='conditional_negation': return f"操作判定：{'允许' if not p['disabled'] and p['available_quota']<p['minimum_quota'] else '拒绝'}。"
    if family=='set_membership':
        allowed=set(p['allowed'])-{max(p['allowed'])}
        return f"数量审核：{'通过' if p['requested'] in allowed else '不通过'}。"
    raise ValueError(family)


def body_semantics(parsed):
    """Explicit AST sufficient for a reviewer to reproduce each semantic proof."""
    f,p,n=parsed['family'],parsed['inputs'],parsed['negative']
    base = {
      'unit_conversion':('length','input cm; output mm','length_mm=10*length_cm'),
      'rectangle_area':('rectangle interior area','two adjacent sides cm; output cm^2','length*width'),
      'rectangle_perimeter':('closed four-edge rectangle boundary','two sides cm; output cm','2*(length+width)'),
      'mixture_ratio':('blue pigment volume','red ml; blue/red dimensionless; output ml','blue=ratio*red'),
      'inventory_replenishment':('quantity to add to reach target','current stock pieces; target pieces; output added pieces','target-stock; explicit target>=stock checked'),
      'tiered_cost':('total shipping charge','weight/included kg; fixed base yuan; excess yuan/kg','weight<=included:base; weight>included:base+(weight-included)*rate'),
      'interval_membership':('reading permission','reading and lower/upper numeric bounds','iff low<=reading<=high; both endpoints allowed; every outside value denied'),
      'time_window':('completion day and clock','start clock on explicit day0; continuous positive elapsed minutes','divmod(start+elapsed,1440); retain calendar day'),
      'conditional_negation':('account operation permission','disabled boolean; quota and inclusive minimum','iff not disabled AND quota>=minimum; disabled rejection first; active-insufficient rejection'),
      'set_membership':('quantity approval','complete explicit allowed set; requested quantity','iff member; all nonmembers denied'),
    }
    neg = {
      'unit_conversion':('cube volume','cube edge cm; output mm^3','(10*edge_cm)^3'),
      'rectangle_area':('squared rectangle diagonal','adjacent sides cm; output cm^2','length^2+width^2'),
      'rectangle_perimeter':('open three-edge frame length','two length edges and ONE width edge, cm','2*length+width'),
      'mixture_ratio':('blue pigment volume','red ml; fixed excess blue-minus-red in ml','blue=red+fixed_difference'),
      'inventory_replenishment':('total stock after receipt','existing stock pieces; second operand is received pieces','stock+received'),
      'tiered_cost':('total shipping charge','base is yuan/kg on ALL weight; excess surcharge yuan/kg; no fixed fee','weight*base_rate+max(0,weight-included)*extra_rate; domain weight>=0'),
      'interval_membership':('reading permission','numeric reading/lower/upper bounds','iff low<reading<high; both endpoints and all outside denied'),
      'time_window':('past event day and clock','reference explicit day0; strictly positive minutes BEFORE reference','divmod(reference-elapsed,1440); negative calendar days preserved'),
      'conditional_negation':('special operation permission','disabled boolean; quota and strict upper threshold','iff not disabled AND quota<minimum; every other state including equality denied'),
      'set_membership':('quantity approval','universe ALL nonnegative integers; remove unique maximum from explicit three-element set','iff requested in remaining TWO-element complete set; all other quantities denied'),
    }
    target,units,rule=(neg if n else base)[f]
    return {'target':target,'roles_and_units':units,'complete_rule':rule,'parsed_operands':p,
            'semantic_signature':str((f,parsed['variant'],p)) if n else str(semantic_key(f,p)),
            'entire_body_consumed':True,'formatter_used_as_rule_evidence':False,
            'extra_conditions':'none: the entire finite body production was consumed'}
