"""Evaluator-only terminal templates; no inherited prompt body is used."""

def body(fam,f,style=0,scaled=False):
    if fam=='unit_conversion':
        c=f['cm'];u='米' if scaled else '厘米';k=1000 if scaled else 10
        text=[f'请替换清单中的计量表示：原栏填写 {c} {u}，新栏使用毫米。两栏描述同一长度，一{u}按{k}毫米计，求新栏数值。',
              f'验收清单采用毫米制。供应单却把一段材料写作 {c} {u}；每{u}换成{k}毫米之后，这段材料应登记成多少毫米？',
              f'换算任务卡\n原数据：{c} {u}\n关系：1{u}={k}毫米\n目标：保持长度不变，填写毫米数量。']
    elif fam in ('rectangle_area','rectangle_perimeter'):
        a,b=f['length'],f['width'];u='米' if scaled else '厘米'
        if fam=='rectangle_area':
            text=[f'制作矩形覆膜，膜的两条相邻边量得 {a} {u} 和 {b} {u}。不计边缘加料，覆膜的平面面积要登记为多少平方厘米？',
                  f'一件矩形制品的尺寸标注为 {a} {u} × {b} {u}。面积台账统一用平方厘米，求这件制品的面积记录。',
                  f'计算指令\n形状=矩形\n相邻边读数={a} {u}、{b} {u}\n待报项目=平面面积\n报告单位=平方厘米。']
        else:
            text=[f'把矩形件的四条边首尾相接来计总长，两组对边各为 {a} {u} 与 {b} {u}。各边计一次，闭合轮廓共多少厘米？',
                  f'检验员绕矩形外缘走一周，两个方向的边长标为 {a} {u} 和 {b} {u}。请合计完整一周的长度，以厘米作答。',
                  f'轮廓计量指令\n矩形两相邻边：{a} {u}；{b} {u}\n计入范围：全部四边，不省略任何边\n结果单位：厘米。']
    elif fam=='mixture_ratio':
        a,k=f['red_ml'],f['blue_per_red'];u='升' if scaled else '毫升'
        text=[f'领料表先确定红颜料 {a} {u}。同批蓝颜料的体积应是这份红颜料的 {k} 倍，请计算蓝颜料的毫升数。',
              f'某配方规定蓝色体积=红色体积×{k}。红色这次量取 {a} {u}，按这个乘法配方需配置多少毫升蓝色？',
              f'调配数据\n红色已取：{a} {u}\n蓝色/红色的体积比：{k}\n待求：本批蓝色总毫升数。']
    elif fam=='inventory_replenishment':
        s,t=f['stock'],f['target']
        text=[f'采购员比较两栏：现货 {s} 件，计划结存 {t} 件。只买入不足的件数，现货已够或超出时买入零件，求本次采购量。',
              f'补足目标但不减货：当前有 {s} 件，希望达到 {t} 件。已有数量不低于目标便无需再购，否则购入差额。请算应购件数。',
              f'补足计算单\n当前={s} 件\n目标={t} 件\n规则=只补差额，差额为负时取零\n待填=补进件数。']
    elif fam=='tiered_cost':
        b,i,w,e=[f[k] for k in ('base_yuan','included_kg','weight_kg','extra_yuan_per_kg')];u='吨' if scaled else '千克'
        text=[f'费用由固定部分和超重部分相加：固定 {b} 元涵盖 {i} 千克，超过这段重量的每千克再计 {e} 元；重量不超过 {i} 千克就只收固定部分。寄件 {w} {u}，求总额。',
              f'本单重量 {w} {u}。计价先记 {b} 元，已经含 {i} 千克；仅将多出的重量乘 {e} 元/千克追加，未超出的追加额为零。应支付多少元？',
              f'运费核算单\n实际重量={w} {u}\n固定费用={b} 元\n含重额度={i} 千克\n超出单价={e} 元/千克\n总额=固定费用加仅超出部分的费用。']
    elif fam=='interval_membership':
        a,b,q=f['low'],f['high'],f['reading']
        text=[f'整段许可范围从 {a} 延伸到 {b}，两端点都属于许可范围，此外均不许可。本次读数 {q} 是否允许？请按所列答复合同给出范围结论。',
              f'若读数低于 {a} 或高于 {b} 则拒绝，其余包括恰等于界限的情况全部允许。现在读到 {q}，请判断。',
              f'边界审核单\n下界={a}，含边界\n上界={b}，含边界\n当前={q}\n规则=仅此完整闭区间允许，其余拒绝。']
    elif fam=='time_window':
        s,d=f['start_minute'],f['duration_minute'];u='小时' if scaled else '分钟';c=f'{s//60:02d}:{s%60:02d}'
        text=[f'从编号为0的这一天 {c} 开始记时，工作连续运行 {d} {u}。每天按1440分钟换日，请把完成点写成日编号和24小时制钟面。',
              f'计时起点规定为第0日的 {c}，终点位于起点之后 {d} {u}。钟面满24小时须向日期编号进一，请求终点日期与时分。',
              f'连续计时单\n参考日编号=0\n起点钟面={c}\n向未来经过={d} {u}\n待报=终点日编号和两位小时、分钟。']
    elif fam=='conditional_negation':
        a,m,d=f['available_quota'],f['minimum_quota'],f['disabled'];s='已停用' if d else '未停用'
        text=[f'许可规则要求两个条件同时成立：账户未停用；额度至少 {m}。任何其它状态都拒绝。该账户{s}、额度 {a}，请决定能否操作。',
              f'处理这份许可单：状态为{s}，可用额度 {a}。只有未停用且额度达到 {m} 或更多的账户能够获准，其余全部拒绝，请给出处理结论。',
              f'许可判断表\n账户状态={s}\n可用额度={a}\n门槛={m}\n完整判据=未停用与额度不低于门槛同时满足才允许，否则拒绝。']
    elif fam=='set_membership':
        a,q=f['allowed'],f['requested']
        text=[f'本轮可选数量已经完整列为 {a}，列表之外没有获准数量。申报数为 {q}，请按是否恰为成员判定通过与否。',
              f'把 {q} 与全部许可值 {a} 作成员比较，只有与其中某个值完全相等才通过，任何未列出的值都不通过。请报告审核结论。',
              f'枚举审核单\n完整许可集合={a}\n申请值={q}\n规则=集合成员通过，集合外所有值不通过。']
    else:raise ValueError(fam)
    return text[style]

def negative_body(fam,f):
    if fam=='unit_conversion':
        c=f['cm'];return f'测得一立方体的棱长为 {c} 厘米，每条棱一样长。要求登记体积而不是棱长，按1厘米=10毫米，求立方毫米数。只答“体积为 N 立方毫米。”'
    if fam=='rectangle_area':
        a,b=f['length'],f['width'];return f'一矩形相邻边是 {a} 厘米与 {b} 厘米。登记项目为对角线长度的平方，按两边各自平方后相加计算，单位平方厘米。只答“对角线平方为 N 平方厘米。”'
    if fam=='rectangle_perimeter':
        a,b=f['length'],f['width'];return f'有一个长 {a} 厘米、宽 {b} 厘米的矩形框。安装清单仅选两条长边和其中一条宽边，另一宽边空着。求清单中三条边的总长。只答“边框总长为 N 厘米。”'
    if fam=='mixture_ratio':
        a,k=f['red_ml'],f['blue_per_red'];return f'本份红色体积是 {a} 毫升，新规则规定蓝色比它多一个固定量 {k} 毫升，不采用倍数配比。求蓝色所需体积。只答“蓝颜料为 N 毫升。”'
    if fam=='inventory_replenishment':
        s,t=f['stock'],f['target'];return f'库存原数为 {s} 件，本次新增到货为 {t} 件，所有到货均加入库存且没有出库。求入库完成的总数。只答“入库后共有 N 件。”'
    if fam=='tiered_cost':
        b,i,w,e=[f[k] for k in ('base_yuan','included_kg','weight_kg','extra_yuan_per_kg')]
        return f'先对全部 {w} 千克按每千克 {b} 元计费，再对超过 {i} 千克的那部分每千克额外计 {e} 元。不另收固定费用，零重量为零费。求本单金额。只答“本次运费为 N 元。”'
    if fam=='interval_membership':
        a,b,q=f['low'],f['high'],f['reading'];return f'允许条件严格排除边界：数值须比 {a} 大且比 {b} 小，两个端点及外部数值都拒绝。检验值为 {q}。允许答“本次允许。”，不允许答“本次不允许。”'
    if fam=='time_window':
        s,d=f['start_minute'],f['duration_minute'];c=f'{s//60:02d}:{s%60:02d}'
        return f'参考日设为第0日，钟面为 {c}。事件在参考点之前 {d} 分钟，求事件的日编号与钟面；早于参考日写负日编号。只答“事件时间为第 D 天 HH:MM（参考当天为第 0 天）。”时分各写两位。'
    if fam=='conditional_negation':
        a,m,d=f['available_quota'],f['minimum_quota'],f['disabled'];s='已停用' if d else '未停用'
        return f'另一种特殊许可要求账户未停用而且额度严格低于 {m}，不是达到门槛。停用、等于门槛或超过门槛全部拒绝。当前{s}、额度 {a}。允许答“操作判定：允许。”，拒绝答“操作判定：拒绝。”'
    if fam=='set_membership':
        a,q=f['allowed'],f['requested'];return f'对集合 {a} 先删去最大的元素，其余元素组成本轮全部许可集合。提交值 {q} 属于删后集合才通过，所有其它非负整数均不通过。通过答“数量审核：通过。”，不通过答“数量审核：不通过。”'
    raise ValueError(fam)
