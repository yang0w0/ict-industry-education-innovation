"""Evaluator-owned templates authored independently of inherited prompt renderers."""

def body(fam,f,style=0,scaled=False):
    if fam=='unit_conversion':
        c=f['cm'];u='米' if scaled else '厘米';factor=1000 if scaled else 10
        options=[f'计量员交接了一条长度记录：{c} {u}。接收表只设毫米一栏；依据一{u}等于{factor}毫米，把这条记录转填到毫米栏。应填的数值是多少？',
                 f'一段绳的实测长度是 {c} {u}，台账要求改用毫米记这段绳的同一长度。请依照每{u}含{factor}毫米计算台账数值。']
    elif fam in ('rectangle_area','rectangle_perimeter'):
        a,b=f['length'],f['width'];u='米' if scaled else '厘米'
        if fam=='rectangle_area':
            options=[f'矩形样板的尺寸卡列出两项：长 {a} {u}，宽 {b} {u}。现在只统计它覆盖的平面部分，求面积并换成平方厘米报告。',
                     f'给一块矩形纸片登记占地面积。纸片横向量得 {a} {u}、纵向量得 {b} {u}，两向互相垂直。本次报告单位指定为平方厘米，请算数值。']
        else:
            options=[f'一段矩形围栏闭合成整圈，相邻两边分别长 {a} {u} 与 {b} {u}。四个边段各计算一次，整圈合计多少厘米？',
                     f'矩形板要在四条边都粘边条，不留缺口。板的一组对边各长 {a} {u}，另一组对边各长 {b} {u}，边条总长度请用厘米报告。']
    elif fam=='mixture_ratio':
        a,k=f['red_ml'],f['blue_per_red'];u='升' if scaled else '毫升'
        options=[f'调色瓶已经选定红色原液 {a} {u}。工艺卡规定蓝色用量必须等于红色体积的 {k} 倍；本次蓝色应领多少毫升？',
                 f'要配一桶红蓝颜料，所取红液为 {a} {u}。蓝液与红液的体积商固定为 {k}，请核算该桶需要多少毫升蓝液。']
    elif fam=='inventory_replenishment':
        s,t=f['stock'],f['target']
        options=[f'货架清点后可用商品为 {s} 件。本次采购只负责把件数补至 {t} 件；已有足量时采购零件，不作负采购。还应买进多少件？',
                 f'请填补货申请：目标结存 {t} 件，实际结存 {s} 件，只购买欠缺部分，结存超过目标就填零。本张申请的购买件数是多少？']
    elif fam=='tiered_cost':
        b,i,w,e=[f[k] for k in ('base_yuan','included_kg','weight_kg','extra_yuan_per_kg')];u='吨' if scaled else '千克'
        options=[f'寄件账单最低收 {b} 元，这笔费用已经包含前 {i} 千克；只有超出 {i} 千克的重量才每千克加收 {e} 元。此次过秤为 {w} {u}，合计应付多少元？',
                 f'快件重 {w} {u}。价目单的完整计算法是先记固定费 {b} 元，再把重量超过 {i} 千克的部分乘以 {e} 元每千克加上去；未超过时加零。请合计运费。']
    elif fam=='interval_membership':
        a,b,q=f['low'],f['high'],f['reading']
        options=[f'校验卡把 {a} 和 {b} 之间连同两个边界的全部读数列为可接受，其余读数全部拒绝。仪表这次显示 {q}，按此完整范围判定是否允许。',
                 f'实测数据为 {q}。审核下界是 {a}、上界是 {b}，等于任一界限也算通过，只有界限之间或界限本身允许。请输出此次范围审核结果。']
    elif fam=='time_window':
        s,d=f['start_minute'],f['duration_minute'];u='小时' if scaled else '分钟';clock=f'{s//60:02d}:{s%60:02d}'
        options=[f'作业计时表将起始日期记成第 0 天，当天开工钟面为 {clock}。其后连续经过 {d} {u} 到达完工点。请填完工点的日期序号以及24小时制时分，跨日继续累加日期。',
                 f'在以开工日为零号日的时间轴上，开工点标在 {clock}，完工点比它晚 {d} {u}。请推到完工点，给出日序号和钟面小时、分钟。']
    elif fam=='conditional_negation':
        a,m,d=f['available_quota'],f['minimum_quota'],f['disabled'];state='已停用' if d else '未停用'
        options=[f'授权表必须同时勾选“账户未停用”和“可用额度达到 {m} 或更多”才批准，其他全部拒绝。本账户记为{state}，余额额度 {a}，请作最终授权判断并按所列格式报告理由。',
                 f'账户登记状态是{state}，可调额度为 {a}。本操作许可当且仅当账户未停用而且额度不小于 {m}；两个条件缺少任意一个都不能许可。请判定该账户的操作结果。']
    elif fam=='set_membership':
        a,q=f['allowed'],f['requested']
        options=[f'批量申请系统只把数值集合 {a} 作为全部合法数量，没有其他可选值。本单申报 {q}，恰为集合成员时通过，所有非成员均不通过，请审核本单。',
                 f'本轮允许数量的完整列表为 {a}。申请数字为 {q}，审核只做严格成员检查：在列表中接受，不在其中拒绝。请给本轮判断并列出所用集合。']
    else:raise ValueError(fam)
    if style==2:
        # Different request structure; this is a full instruction card, not an old question with a prefix.
        return '待办卡\n【完整事实及规则】\n'+options[1]+'\n【待填项目】按照下方输出合同填入本卡唯一结果。'
    return options[style]

def negative_body(fam,f):
    if fam=='unit_conversion':
        c=f['cm'];return f'一只正方体每条棱的量尺读数都是 {c} 厘米。此次表格登记三维容积，请算它能占多少立方毫米，一厘米按十毫米转换。只答“体积为 N 立方毫米。”'
    if fam=='rectangle_area':
        a,b=f['length'],f['width'];return f'矩形卡片横向 {a} 厘米、纵向 {b} 厘米。对角线的平方等于两个边长各自平方的和，请登记这一个平方值，单位平方厘米。只答“对角线平方为 N 平方厘米。”'
    if fam=='rectangle_perimeter':
        a,b=f['length'],f['width'];return f'矩形件的两条长边均为 {a} 厘米，两条宽边均为 {b} 厘米。工单只装两条长边与一条宽边，剩余宽边不安装。求已安装边条的合计长度。只答“边框总长为 N 厘米。”'
    if fam=='mixture_ratio':
        a,k=f['red_ml'],f['blue_per_red'];return f'配液单已有红液 {a} 毫升。蓝液的取量规定为在红液量上固定再添 {k} 毫升，这里采用差值配方。蓝液应取几毫升？只答“蓝颜料为 N 毫升。”'
    if fam=='inventory_replenishment':
        a,b=f['stock'],f['target'];return f'收货前架上为 {a} 件，新到 {b} 件已全部上架，期间没有发货。请统计上架后的总件数。只答“入库后共有 N 件。”'
    if fam=='tiered_cost':
        b,i,w,e=[f[k] for k in ('base_yuan','included_kg','weight_kg','extra_yuan_per_kg')]
        return f'新资费按全部重量每千克 {b} 元收取，另外只对超出 {i} 千克的部分每千克加收 {e} 元。零重量收费零元，不另设固定费。此次 {w} 千克应收多少钱？只答“本次运费为 N 元。”'
    if fam=='interval_membership':
        a,b,q=f['low'],f['high'],f['reading'];return f'质量卡把数轴上 {a} 与 {b} 之间的内部点全部设为允许，两个边界本身和外侧点都不允许。当前测得 {q}，判它是否位于内部。允许答“本次允许。”，不允许答“本次不允许。”'
    if fam=='time_window':
        s,d=f['start_minute'],f['duration_minute'];clock=f'{s//60:02d}:{s%60:02d}'
        return f'回溯记录把参考日设为第0天，参考钟面 {clock}。要查的事件比参考点早 {d} 分钟，请沿时间轴向前找事件日期与钟面。参考日之前的日期写负序号。只答“事件时间为第 D 天 HH:MM（参考当天为第 0 天）。”时分各补两位。'
    if fam=='conditional_negation':
        a,m,d=f['available_quota'],f['minimum_quota'],f['disabled'];state='已停用' if d else '未停用'
        return f'特殊许可卡同时要求账户未停用以及可用额度低于 {m}；达到或超过门槛都拒绝，停用也拒绝。本账户{state}，现有额度 {a}。允许只答“操作判定：允许。”，拒绝只答“操作判定：拒绝。”'
    if fam=='set_membership':
        a,q=f['allowed'],f['requested'];return f'先从白名单 {a} 删除其中最大数字，删后留下的数字才是本轮全部许可值；未留下的任何非负整数均拒绝。本单数字 {q} 是否留下？通过只答“数量审核：通过。”，不通过只答“数量审核：不通过。”'
    raise ValueError(fam)
