"""Render the read-only proposal and exact-file approval scope."""
from pathlib import Path
import json
import hashlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    plan = read(HERE / 'file-plan.json')
    p = read(HERE / 'capacity-projection.json')
    cap = read(HERE / 'capacity/capacity.json')
    n = len(plan['files'])
    cache = read(HERE / 'capacity/cache-delta.json')
    added_cache = read(HERE / 'capacity/new-cache-files.json')['new_files']
    cache_added_allocation = sum(r['allocated_bytes'] for r in added_cache)
    old_dir = ROOT / 'c32-online-epochs-abba-20261106'
    old_bytes = sum(x.stat().st_size for x in old_dir.rglob('*') if x.is_file())
    this_bytes = sum(x.stat().st_size for x in HERE.rglob('*') if x.is_file())
    covered = old_bytes + this_bytes + max(0, cache['net_delta_bytes'], cache_added_allocation)
    assert covered < p['known_post_snapshot_audit_allowance_bytes'] - 1024*1024, 'Audit allowance needs review, never expand file scope automatically'
    allowance = dict(old_ABBA_deliverable_entire_bytes_overcounted=old_bytes, current_plan_bytes=this_bytes,
        measured_cache_interval_growth_bytes=cache['net_delta_bytes'], covered_bytes=covered,
        added_cache_allocated_bytes=cache_added_allocation,
        reserved_bytes=p['known_post_snapshot_audit_allowance_bytes'],
        remaining_before_small_final_receipts_bytes=p['known_post_snapshot_audit_allowance_bytes']-covered,
        other_chats_external_drift='UNKNOWN, not claimed bounded; fresh retained inventory mandatory after approved processing')
    (HERE / 'audit-allowance-check.json').write_text(json.dumps(allowance, ensure_ascii=False, indent=2), encoding='utf-8')
    legacy = sum(bool(r['manifest_identity']) for r in plan['files'])
    rows = '\n'.join(f'| {r["rank"]} | `{r["source"]}` | {r["source_bytes"]:,} | {r["archive_bytes"]:,} | {r["net_safe_bytes"]:,} |' for r in plan['files'])
    detail = ['# 逐文件清单：仅提案，未授权执行\n',
              '本表每项的source、SHA、大小、使用/引用、恢复和风险均在file-plan.json/CSV中同值保存。gzip目标位于原有库存根内；当前均不存在。\n']
    for r in plan['files']:
        refs = f'本轮reference-index中的{r["referenced_by"]}；' if r['referenced_by'] else '未在定向reference-index中发现额外逐文件引用；'
        legacy_note = '原SHA256SUMS逐文件匹配' if r['manifest_identity'] else '仅本轮SHA及终态window身份；没有旧逐文件seal'
        detail += [f'## {r["rank"]}. {Path(r["source"]).name}\n',
          f'- 原位：`{r["source"]}`\n- 原大小：{r["source_bytes"]:,} B；allocated：{r["original_allocated_bytes"]:,} B。\n',
          f'- 原SHA256：`{r["source_sha256"]}`；FileID：{r["volume_serial"]}:{r["file_index"]}；nlink=1。\n',
          f'- 使用/引用：{refs}{legacy_note}；终态 `{r["historical_window"].get("state", "UNKNOWN")}`。process/open-files与前后share0只读probe未见占用；不是永久无写者保证。\n',
          f'- 建议：批准后逐文件无损gzip封存并验证，再替换这一原件；本轮不执行。\n- 归档目标：`{r["archive"]}`\n',
          f'- 预计gzip：{r["archive_bytes"]:,} B；allocated上包络：{r["archive_allocated_upper_bytes"]:,} B；gzip SHA256：`{r["archive_sha256"]}`。\n',
          f'- 净节省：逻辑 {r["net_logical_bytes"]:,} B、allocated {r["net_allocated_bytes"]:,} B，保守取较小者 **{r["net_safe_bytes"]:,} B**；该文件生成阶段临时额外allocated≤{r["archive_allocated_upper_bytes"]:,} B。\n',
          '- 恢复：停止有关读取后独占新建原路径，流式解压并核对完整长度/SHA；不覆盖已有路径。见restore-map.json。\n',
          '- 风险：旧plain-path读取器/旧SHA校验需要先恢复；不修改旧脚本、报告和manifest，不将失败状态改成成功。未来执行时若身份、占用、目标或压缩校验不符，保留原件并停下。\n']
    (HERE / 'FILES.md').write_text('\n'.join(detail), encoding='utf-8')
    text = f'''# online_epochs ABBA空间方案：仅提案，等待具体清单批准

建议仅对[file-plan.json](file-plan.json)列明的 **{p['selected_files']}份历史JSONL/文本日志**进行后续逐文件无损归档替换。原件合计{p['selected_source_bytes']:,} B，流式计数gzip合计{p['measured_archive_bytes']:,} B，保守净省 **{p['conservative_safe_net_file_savings_bytes']:,} B**。扣除1MiB恢复映射/回执预留后为 **{p['net_after_mapping_allowance_bytes']:,} B**。不选Go缓存，不选当前源码、二进制、配置、账本、输入和运行依赖。

**按下述完整预测可容纳原ABBA，预测余量{p['projected_margin_bytes']:,} B（约{p['projected_margin_bytes']/1024**2:.2f}MiB），这是条件空间方案，尚未准入。** 外部写入与实际增长仍可能使重新准入失败；不能把这些未知视为0，不能在失败后自动增加第{n+1}份文件或缩减门槛。

本轮实际释放0、归档0、删除0、迁出0、替换0、性能NOT_RUN。没有重跑race、没有改候选。453项输入和正常二进制仍匹配，Windows race21项及有效负对照沿用原PASS。ABBA未启动，候选性能未评价，不能判性能失败。B24、MC、其它任务和全部失败结论保留。

## 为什么是这{n}份

先读原final-resource库存（14唯一根、硬链接/重复根已去重，未再扣减），再只在指定三个根做大文本metadata筛选、精确文件探测与流式计数。两个历史根测27份，RouteCache根测15份；不扫全盘、不重跑全部库存。已是gzip魔数的.jsonl、既有归档、受保护输入和多硬链接文件均不再计算收益。

在已检查的可归档单链接文本池中，净省最大的{n-1}份合计仅{p['minimality']['largest_possible_previous_net_bytes']:,} B，小于含B新增日志/报告及审计预留的{p['required_safe_savings_bytes']:,} B需求；第{n}份后达到{p['conservative_safe_net_file_savings_bytes']:,} B。因此本清单为这个已核对候选池内的最少文件数，不声称其它未查根的全局最优。RouteCache可选原始文本最大净值约48.5MB，不能挤入此top{n}来减少数量。

| ID | 原绝对路径 | 原字节 | gzip计数字节 | 保守净省字节 |
| --- | --- | ---: | ---: | ---: |
{rows}

完整SHA、FileID、allocated、是否引用/使用、建议、逐项临时峰值、恢复和风险：[FILES.md](FILES.md)、[file-plan.csv](file-plan.csv)、[restore-map.json](restore-map.json)。其中{legacy}份与历史SHA256SUMS匹配，其余只有本轮完整SHA/roundtrip和终态window证据，不伪称旧seal。全部{n}份本轮单链接、唯一FileID、压缩前后独占只读探测通过，进程open-files未命中；此为取样点证据，未来替换前必须再次独占复核。

## 三类库存的处置边界

1. 可重建缓存：旧5294份Go缓存逐文件SHA/大小/allocated已在[cache-files.csv](routecache-stock/cache-files.csv)列出。容量探针的最小Go Marshal运行后，区间净增{cache['net_delta_bytes']:,} B，现{cache['after_files']}份/{cache['after_bytes']:,}逻辑字节；新增明细见[cache-delta.json](capacity/cache-delta.json)。无当前命名Go/compile/link/AIPerf进程不等于永久无使用者。即使全清也不足，本方案不提出删除它们，不把缓存预先抵扣；编译器、模块依赖和二进制均留原位。
2. 已封存证据：只提出上面{n}份，gzip仍在原有RouteCache库存根的evidence-archives/online-epochs-space-v1内计入。所有失败window、原报告与SHA清单保留，不把归档当作删除失败证据。旧plain-path分析需要按映射恢复，当前ABBA依赖清单不读取这些历史输出。
3. 原位保留：453份候选输入、17个冻结runner依赖、A/B正常二进制、Mock、四条初始化/冻结输入、配置、账本、既有.gz/恢复映射与其它根保持不动。见[保护索引](routecache-stock/protected-inplace-index.json)。此前仅三份文件的权限不延伸，任何更早archive-authorization也不作为本清单授权。

## 补齐的四臂容量

| 项目 | 字节 | 性质 |
| --- | ---: | --- |
| 旧库存gate（12:06:16快照） | {p['reference_stock_bytes']:,} | 参考库存，非本轮新全库存 |
| 原24GiB发压提前门 | {p['limit_bytes']:,} | 不变 |
| 四个原G臂 | 2,343,670,676 | 每臂585,917,669，经验保守预测 |
| 两B完整guard字段追加预算 | 263,157,928 | 2741B×48004×2；故意重复计入旧guard字段 |
| 全组报告 | {cap['report_design']['reserved_total_bytes']:,} | 替换原25,165,824，不重复叠加 |
| 原ABBA归档临时副本 | 49,167,026 | 沿用、不打折 |
| 普通日志/分流/依赖增长未知预留 | 67,108,864 | 非零规划预留，不是已证实硬上界 |
| 新四臂总增长 | {p['four_arm_growth_and_current_archive_transient_bytes']:,} | 不抵扣未来压缩 |
| 已知快照后审计文件/缓存区间增长预留 | {p['known_post_snapshot_audit_allowance_bytes']:,} | 整份旧ABBA交付重复覆盖＋本方案＋已知cache delta；见audit-allowance-check.json |
| 新历史恢复映射/回执 | {p['new_archive_mapping_and_receipt_allowance_bytes']:,} | 显式留量 |
| 需净省 | {p['required_safe_savings_bytes']:,} | 旧库存＋新增长＋留量－24GiB |
| 本清单保守净省 | {p['conservative_safe_net_file_savings_bytes']:,} | 逐文件逻辑/allocated净值取小后相加 |
| 预测全组峰值 | {p['projected_gate_with_all_reserves_bytes']:,} | 完成拟议归档后才成立 |
| 预测余量 | **{p['projected_margin_bytes']:,}** | 重新库存不通过就停 |

新增字段实际Go JSON序列化为532B/guard请求，两B纯新增上界51,076,256B；考虑新MISS集合和既有字段由零值变实值，使用更大的263,157,928B完整guard追加预算。单A预测602,694,885B、单B734,273,849B，均低于原768MiB臂提前门。observer98,316,289B/臂和固定mmap15,635,880已在旧臂预测内，不再加减。

报告固定最多192016请求行、96008共同输入行、104328逐cell状态行及有界20秒汇总/摘要；真实csv.writer合成界见[CAPACITY.md](capacity/CAPACITY.md)。派生总{cap['report_design']['derived_total_bytes']:,} B，192MiB留量包含{cap['report_design']['remaining_report_bytes']:,} B余额。**64slot仅约束B，不能误套到A frozen map。** 两A按每臂最多48004请求/所接纳不同cell，一次保存静态cell表和完整fit/cal时间戳；20秒年龄由表及时间重建；两B按65epoch×64slot逐cell，合计104328行，不依赖C32=SSE并发=真实资源释放等假设。未来reporter必须实现对应schema约束并保留原始错误/日志；若改列、写重复大表/全量JSON/模型样本dump，应先重新预测，不能默认为0。没有在本轮实现或冒称已执行reporter硬cap。

旧整臂模型仍是实际600秒数据×48000 cap×2保守外推，不能包装成数学硬界。普通错误字符串/其它进程输出未具有绝对字节cap，64MiB仅显式风险留量，不能保证任何异常都完成600秒；原实时storage stop继续有效。其它聊天在参考快照后的增长UNKNOWN，32MiB仅覆盖本轮列明可计算项，不声称覆盖外部漂移。完整公式：[capacity.json](capacity/capacity.json)、[capacity-projection.json](capacity-projection.json)。

## 拟议归档峰值与恢复

批准后才可按file-plan.json的execution_order逐项执行；先验证一份，再处理下一份，不同时生成{n}个副本。gzip.filename为空、mtime=0、level6，固定Python3.14.4及zlib1.3.1.zlib-ng，与计数recipe一致；不得直接换成保留AIPerf的Python/zlib并假设压缩SHA/大小不变。每次源文件保持独占READ+DELETE句柄直到原件替换完成；归档禁止写/删，源ID/nlink/大小/SHA、归档SHA/长度及解压SHA/长度全一致后才替换原件。任一不符保留原件、停下，不扩大范围。

单文件最大生成临时allocated {p['max_historical_archive_transient_reserve_bytes']:,} B；按建议顺序，累计相对起点的真实额外峰值仅{p['exact_sequential_archive_peak_above_start_allocated_bytes']:,} B（首份之后已有净省覆盖后续临时文件）。加审计/映射留量的离线准备峰值预测{p['conservative_preparation_gate_peak_bytes']:,} B，低于原32GiB硬门；后续实际执行前仍须核对磁盘空闲≥32GiB和独占身份，不把旧空闲值当当前通过。

历史归档准备发生在ABBA之前，其临时文件核验完即成为保留归档，净节省已扣除了这些gzip。这两个阶段分别计算峰值；ABBA自身49,167,026B归档瞬时空间仍完整包含。归档准备期间原24GiB发压门继续失败，绝不启动负载；原门、全部根、排除项和去重规则不改。

恢复仅在离线、资源够且相关消费者已停止时进行：先验证gzip SHA，再以排他新建恢复到原source路径，完整流式解压并核对原SHA/字节数，保留gzip、manifest和回执；已有路径不覆盖。恢复会重新占用原文件字节，不可与ABBA并发；需要同时恢复全部{n}份时应为完整{p['selected_source_bytes']:,} B原文另留空间并重新库存，不能把恢复操作算作清理。旧manifest/报告内容不改写。这里交付映射而非自动删除/恢复脚本。

## 批准处理后必须重新准入

1. 只接受file-plan.json精确清单的单独批准；核对全部原件SHA/身份/占用、归档目标不存在、空间和恢复可行。完成真实验证及替换回执后，按实际gzip/allocated计算真实净省，不提前入账。
2. 使用保留inventory函数重新盘点全部14唯一根及原重复alias，原排除项不变；包括现存Go缓存、新归档、receipt和新runner/report文件。gate=max(唯一逻辑,唯一allocated)，errors=0；使用本次完整四臂预测过原24GiB/臂768MiB/磁盘32GiB门。未知外部变化由这次实测解决；不足立即停，不自动清第{n+1}份/降低门槛。
3. 核对dispatch所有权、其它任务冲突、实时账本、工具链和A/B源码/配置/正常二进制SHA。仅在身份一致时复用race21项及有效负对照，不重复race；有真实代码变化才做必要补验并重新冻结。
4. 库存通过后才做原30秒稳定内存准入（臂前13.5GiB，native启动12GiB，保留8GiB预检及所有既有gate），再冻结四G runner与有界report绑定。此轮全部NOT_RUN，不把单点空闲冒充稳定准入。
5. 全部前置门通过后才沿原授权计划预留与执行A1→B1→B2→A2：固定Mock、C32、每臂600秒、grace120、cap48000；七项2%保护及共同主项两对3%收益按冻结裁决v2。无D/C64/自动重试，不因支持率变高而保留；不追认原40%/30%目标。

账本已重核：**61,562/86,400秒，保护14,640，C64预留1,000，未预留9,198；本轮预留0、计费0。** 不提交、推送、部署或替换B24。到此停在方案，等待对精确清单的批准。

## 复核方式

保留Python环境执行 `verify_inputs.py` 校验输入/账本；`historical/stream_gzip_candidates.py` / `routecache-stock/inspect_routecache.py` 可重做只读计数（metadata发现脚本只在指定根）；`capacity/calculate_capacity.py` 是序列化探针，会生成少量可重建Go缓存，应计入库存；`build_plan.py` 重算清单/公式；`write_report.py` 生成本报告；`seal_plan.py` 核对旧交付、逐份重哈希原件并封存新索引。脚本从自身目录定位根，不修改生产文件，不具有压测或原件替换入口。实际命令/版本和每文件SHA均在各子目录证据中。
'''
    (HERE / 'SPACE-PLAN.md').write_text(text, encoding='utf-8')
    approval = f'''# 具体批准范围（本文件不是批准）

可复制的下一步指令；只有用户实际发送/批准后才构成授权：

“批准 `file-plan.json`（SHA256 `{digest(HERE/'file-plan.json')}`）的{p['selected_files']}份原件逐项无损归档替换。只使用 `restore-map.json`（SHA256 `{digest(HERE/'restore-map.json')}`）映射，归档保留在当前扫描根内；不删除缓存、不扩展清单、不改旧结果/失败分类/账本。每项独占核对source与gzip SHA/长度及流式roundtrip，任一失败保留原件并停止。完成后用真实库存及本方案完整预测重新准入，并做原稳定内存检查；任何门失败停下，不自动处理第{n+1}份。其它ABBA授权、停止规则、预算和冻结裁决v2保持原约定。”

执行者必须先读SPACE-PLAN.md、file-plan.json、restore-map.json和capacity-projection.json；不能从旧归档授权推导本清单权限。本轮没有执行上述指令。
'''
    (HERE / 'APPROVAL-SCOPE.md').write_text(approval, encoding='utf-8')
    print(json.dumps({'selected':len(plan['files']),'audit_covered':covered,'audit_reserve':allowance['reserved_bytes'],'legacy_manifest_matched':legacy}))


if __name__ == '__main__':
    main()
