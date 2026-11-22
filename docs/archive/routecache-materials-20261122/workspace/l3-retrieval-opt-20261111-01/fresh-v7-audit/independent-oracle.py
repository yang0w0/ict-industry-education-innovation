"""Independent exact arithmetic and task signatures; no generator dependencies.

Inputs to this module must be recovered from the entire task body by the
separate fail-closed interpreter. Author labels/rule_inputs are only assertions
to compare after interpretation, never semantic evidence.
"""
from fractions import Fraction


def exact(value):
    return Fraction(str(value))


def number(value):
    value = exact(value)
    if value.denominator == 1:
        return str(value.numerator)
    # These fixtures promise integral outputs. Refuse implicit rounding.
    raise ValueError(f"nonintegral fixture result: {value}")


def semantic_key(family, p):
    """Canonical complete task, distinct from coincidentally equal answers."""
    if family == "unit_conversion":
        return family, exact(p["cm"]), "length", "mm"
    if family in ("rectangle_area", "rectangle_perimeter"):
        return family, tuple(sorted((exact(p["length"]), exact(p["width"])))), "cm"
    if family == "mixture_ratio":
        return family, exact(p["red_ml"]), exact(p["blue_per_red"]), "blue_ml"
    if family == "inventory_replenishment":
        return family, exact(p["stock"]), exact(p["target"]), "pieces_add"
    if family == "tiered_cost":
        return (family, exact(p["weight_kg"]), exact(p["included_kg"]),
                exact(p["base_yuan"]), exact(p["extra_yuan_per_kg"]),
                "base_plus_positive_excess_linear", "yuan")
    if family == "interval_membership":
        return (family, exact(p["reading"]), exact(p["low"]), exact(p["high"]),
                "iff_inside", "closed_closed")
    if family == "time_window":
        return family, exact(p["start_minute"]), exact(p["duration_minute"]), "day_zero", "elapsed_minutes"
    if family == "conditional_negation":
        return (family, bool(p["disabled"]), exact(p["available_quota"]),
                exact(p["minimum_quota"]), "iff_not_disabled_and_ge", "disabled_priority")
    if family == "set_membership":
        return family, exact(p["requested"]), tuple(sorted(set(map(exact, p["allowed"])))), "iff_member_closed_set"
    raise ValueError(f"unsupported task: {family}")


def render(family, p):
    """Compute all gold answers without using supplied expected-answer fields."""
    if family == "unit_conversion":
        return f"换算结果为 {number(exact(p['cm']) * 10)} 毫米。"
    if family == "rectangle_area":
        return f"面积为 {number(exact(p['length']) * exact(p['width']))} 平方厘米。"
    if family == "rectangle_perimeter":
        return f"周长为 {number(2 * (exact(p['length']) + exact(p['width'])))} 厘米。"
    if family == "mixture_ratio":
        return f"需要蓝颜料 {number(exact(p['red_ml']) * exact(p['blue_per_red']))} 毫升。"
    if family == "inventory_replenishment":
        return f"需要补货 {number(max(Fraction(0), exact(p['target']) - exact(p['stock'])))} 件。"
    if family == "tiered_cost":
        total = exact(p['base_yuan']) + max(Fraction(0), exact(p['weight_kg']) - exact(p['included_kg'])) * exact(p['extra_yuan_per_kg'])
        return f"运费为 {number(total)} 元。"
    if family == "interval_membership":
        low, high, reading = map(exact, (p['low'], p['high'], p['reading']))
        state = "允许" if low <= reading <= high else "不允许"
        return f"{state}：读数 {number(reading)}，允许的闭区间为 [{number(low)}, {number(high)}]。"
    if family == "time_window":
        total = exact(p['start_minute']) + exact(p['duration_minute'])
        if total.denominator != 1:
            raise ValueError("subminute completion unsupported")
        day, rem = divmod(total.numerator, 1440)
        hour, minute = divmod(rem, 60)
        return f"完成时间为第 {day} 天 {hour:02d}:{minute:02d}（开始当天为第 0 天）。"
    if family == "conditional_negation":
        if p['disabled']:
            return "拒绝操作：账户已停用。"
        quota, minimum = map(exact, (p['available_quota'], p['minimum_quota']))
        if quota >= minimum:
            return f"允许操作：账户未停用，额度 {number(quota)} 满足不少于 {number(minimum)} 的要求。"
        return f"拒绝操作：账户未停用，但额度 {number(quota)} 低于 {number(minimum)} 的要求。"
    if family == "set_membership":
        requested = exact(p['requested'])
        allowed = sorted(set(map(exact, p['allowed'])))
        state = "通过" if requested in allowed else "不通过"
        listing = ', '.join(map(number, allowed))
        return f"{state}：请求数量 {number(requested)}，允许集合为 [{listing}]。"
    raise ValueError(f"unsupported task: {family}")
