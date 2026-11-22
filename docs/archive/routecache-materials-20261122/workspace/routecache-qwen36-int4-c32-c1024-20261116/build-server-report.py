import csv
import html
import json
import pathlib

root = pathlib.Path(__file__).resolve().parent
results = json.loads((root / "all-results.json").read_text(encoding="utf-8"))
columns = ["并发", "组别", "服务", "Prometheus指标", "发压前", "排空后", "累计变化", "采样数", "最小值", "均值", "标准差", "P1", "P5", "P10", "P25", "P50", "P75", "P90", "P95", "P99", "P99.9", "最大值"]
stats = ["before", "after", "delta", "n", "min", "mean", "stddev", "p1", "p5", "p10", "p25", "p50", "p75", "p90", "p95", "p99", "p99.9", "max"]
rows = []
for result in results:
    for owner, metrics in sorted(result.get("prometheus", {}).items()):
        for metric, values in sorted(metrics.items()):
            rows.append([result["concurrency"], result["role"], owner, metric] + [values.get(key) for key in stats])
with (root / "server-metrics.csv").open("w", newline="", encoding="utf-8-sig") as stream:
    writer = csv.writer(stream)
    writer.writerow(columns)
    writer.writerows(rows)
data = json.dumps(rows, ensure_ascii=False).replace("</", "<\\/")
heads = "".join("<th>" + html.escape(c) + "</th>" for c in columns)
doc = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>全部服务端指标 · Qwen3.6 INT4</title><style>body{font-family:system-ui,"Microsoft YaHei",sans-serif;margin:24px;color:#19324b;background:#f5f7fa}a{color:#2568a0}nav{display:flex;gap:10px;flex-wrap:wrap;margin:18px 0}input,select,button{padding:9px;border:1px solid #c5d2de;border-radius:5px;background:white}.scroll{overflow:auto;max-height:75vh;background:white}table{border-collapse:collapse;white-space:nowrap;font-size:12px;font-variant-numeric:tabular-nums}th,td{padding:8px 10px;border-bottom:1px solid #e7edf3;text-align:right}th{position:sticky;top:0;background:#e4edf6}td:nth-child(4){text-align:left;max-width:720px;overflow:hidden;text-overflow:ellipsis}p{max-width:1200px;line-height:1.7;color:#53677c}</style><h1>四副本与网关 · 全部 Prometheus 数值</h1><p>包括成功/失败计数、排队/运行请求、缓存、token、服务端延迟直方图桶及所有其它可用数值序列。发压前至排空后变化用于完整请求队列；分位数来自发压 60 秒内约每 5 秒的服务端采样，不能当作逐请求延迟分位数。服务端逐请求延迟应结合主报告的 AIPerf 记录和原始直方图桶解释。</p><nav><a href="report.html">返回主报告</a><a href="server-metrics.csv">下载全部服务端数值 CSV</a><select id="level"><option value="">全部并发</option><option>32</option><option>64</option><option>128</option><option>256</option><option>512</option><option>1024</option></select><select id="role"><option value="">全部组别</option><option>D</option><option>G</option></select><select id="owner"><option value="">全部服务</option><option>19001</option><option>19002</option><option>19003</option><option>19004</option><option>gateway</option></select><input id="query" placeholder="搜索指标或标签"><button id="prev">上一页</button><button id="next">下一页</button><span id="count"></span></nav><div class="scroll"><table><thead><tr>''' + heads + '''</tr></thead><tbody id="body"></tbody></table></div><script type="application/json" id="data">''' + data + '''</script><script>const data=JSON.parse(document.querySelector('#data').textContent);let page=0,selected=data;const $=s=>document.querySelector(s),esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');function format(v){if(v===null||v===undefined)return '—';if(typeof v==='number')return v.toLocaleString('en-US',{maximumFractionDigits:5});return esc(v)}function draw(){let max=Math.max(0,Math.ceil(selected.length/200)-1);page=Math.min(Math.max(0,page),max);$('#body').innerHTML=selected.slice(page*200,(page+1)*200).map(r=>'<tr>'+r.map(v=>'<td>'+format(v)+'</td>').join('')+'</tr>').join('');$('#count').textContent=`${selected.length.toLocaleString()} 个数值序列 · 第 ${page+1}/${max+1} 页`;$('#prev').disabled=page===0;$('#next').disabled=page===max}function filter(){let c=$('#level').value,r=$('#role').value,o=$('#owner').value,q=$('#query').value.toLowerCase();selected=data.filter(v=>(!c||String(v[0])===c)&&(!r||v[1]===r)&&(!o||v[2]===o)&&(!q||v[3].toLowerCase().includes(q)));page=0;draw()}for(let s of ['#level','#role','#owner'])$(s).onchange=filter;$('#query').oninput=filter;$('#prev').onclick=()=>{page--;draw()};$('#next').onclick=()=>{page++;draw()};draw();</script></html>'''
(root / "server-metrics.html").write_text(doc, encoding="utf-8")
print(json.dumps({"series": len(rows), "values": sum(sum(isinstance(v, (int, float)) for v in row[4:]) for row in rows), "html_bytes": len(doc.encode())}))
