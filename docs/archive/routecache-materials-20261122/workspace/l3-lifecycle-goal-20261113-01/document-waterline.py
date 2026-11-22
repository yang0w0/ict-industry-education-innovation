"""Update only the M8 contract, preserving its existing newlines."""
from pathlib import Path

path=Path(__file__).resolve().parent.parent/'routecache-final-engineering-20261106/docs/interfaces/cache.md'
with path.open(encoding='utf-8',newline='') as stream:text=stream.read()
newline='\r\n' if '\r\n' in text else '\n'
entry='''### H 到 L 的跨周期清理状态（2026-11-13）

显式启用 eviction 后，未清理状态仅在未过期受管组数达到 H 时进入清理状态；之后每个有界维护周期继续向 L 清理，即使当前占用已低于 H。每周期 D 仍以该周期首次冻结的可淘汰组数计算，候选在批前继续复核 revision、命中保护、pin、TTL/owner；没有可淘汰项时保留清理状态等待下一周期，不绕过新项/命中保护。已到 `ceil(L*capacity)` 时停止并退出状态；之后小幅增长到 H 以下不重新清理。维护发起窗口、RPC/停止预算、单 worker 不变。

`SemanticLifecycleStats.cleaning` 表示最近一次维护规划的清理状态，`low_watermark_stops` 计数活动状态因到达 L 而结束；两者在 Reset 清零。删除批有实时 L 下界，状态观测最晚在下一次规划更新。进程重启仍执行完整恢复和保护期，按恢复占用重新判断 H；本状态不是跨实例租约或分布式维护证明。仿真使用同一跨周期状态，旧版没有该状态的搜索结果仅作历史诊断，不沿用其最优排名。

答案守卫还识别句尾明确“只/仅输出、返回、给出整数”的格式要求，拒绝混入说明、回显、非整数；讨论或引用该要求不等于发出该要求。通过整数格式仅计 schema_only，不证明任意整数计算结果正确；矩形的独立数值证明范围不扩大。关闭守卫时普通检索语法与学习路径保持原样。

'''
if '### H 到 L 的跨周期清理状态' not in text:
    text=text.replace('## 对外接口'+newline,'## 对外接口'+newline+newline+entry.replace('\n',newline),1)
record='2026-11-13：修复有界周期在跌破 H 后提前终止、未到 L 的清理状态缺口；新增跨周期/到 L 后不抖动/保护期/Reset 回归和同构仿真。答案守卫补充独立整数输出格式检查，数值事实证明仍仅限原范围。'
if record not in text:text=text.replace('## 变更记录'+newline,'## 变更记录'+newline+newline+record+newline,1)
with path.open('w',encoding='utf-8',newline='') as stream:stream.write(text)
