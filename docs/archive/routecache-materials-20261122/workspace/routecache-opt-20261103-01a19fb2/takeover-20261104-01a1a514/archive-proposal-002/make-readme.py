import json
from pathlib import Path

root=Path(__file__).resolve().parent
p=json.loads((root/'PROPOSAL.json').read_text('utf-8'))
base=root.parent.parent
rows=[]
for g in p['groups']:
    relative=Path(g['source_root']).relative_to(base).as_posix()
    rows.append(f"| {g['index']} | `{relative}` | {g['files']} | {g['original_logical_bytes']:,} | {g['archive_bytes']:,} |")
stock=p['final_inventory']
after=max(stock['logical_bytes']-p['original_logical_bytes'],stock['allocated_bytes']-p['original_allocated_bytes'])
text='''# 已闭合 Qdrant 数据的可恢复归档方案

状态：只建立并完整验证副本，历史原件 930 个仍全部保留，未执行替换。这里的原件只限下表 8 个数据库目录内、逐文件 manifest 列明的内容；请求、响应、失败记录、账本、配置、日志和关闭收据均保留原路径。

每个文件已保存原 SHA256、长度、文件身份、gzip SHA256，并完整解压核对字节与 SHA256。备份期间以只读句柄禁止写入和改名。全部原进程的 PID/创建时刻和关闭来源已核对；不将关闭收据冒称语义优雅排空。

| 组 | 原目录（相对项目证据根） | 文件数 | 原字节数 | gzip字节数 |
| --- | --- | ---: | ---: | ---: |
'''+ '\n'.join(rows)+f'''

合计原数据 {p['original_logical_bytes']:,} 字节，gzip副本 {p['archive_bytes']:,} 字节。每组 `db-XX/manifest.json` 给出逐文件原路径、归档路径和完全一致的恢复路径，并记录全部空目录。

若获明确授权，执行步骤将是重新核对关闭状态、全部原件/归档 SHA256、独立审查和全局库存，再仅替换清单内的原件表示形式；任何失败均保留 gzip 和已执行明细，可恢复。该准备程序没有删除原件的入口。

按本次库存计算，仅替换这些原件后库存预计为 {after:,} 字节；该数只是旧库存下的投影，M11构建与后续报告会继续占用空间。每次新压测仍须原 24GiB 早线、900MiB配对预测及其他门重新准入，不增加任何限额。

需要明确授权的原因：接管指令要求“封存证据和失败记录不回写”。改变已封存数据库原件的存储表示必须明确列出范围、保留完整恢复链，再获授权。当前没有这项替换授权。

首次准备因旧清单的一处目录已为空而停止，未生成归档；失败在 ../archive-proposal-001/FAILURE.json 保留。本方案只选当前数量和字节数仍与旧清单精确一致的 8 处原件。
'''
with (root/'README.md').open('x',encoding='utf-8') as out:
    out.write(text)
print(json.dumps({'projected_inventory_after_exact_replacement':after,'authorized':False}))
