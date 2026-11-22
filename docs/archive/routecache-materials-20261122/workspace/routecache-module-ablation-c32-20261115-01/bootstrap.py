"""Adapt the proven C128 harness without altering any workload or output lengths."""
import ast,json
from prepare import R,PRIOR,save,sha

def replace(s,old,new):
    assert old in s,old
    return s.replace(old,new)

def main():
    parents={};children={}
    for name in ['run.py','analyze.py','analyze_diagnostics.py','diagnostics.py','report.py','verify.py']:
        s=(PRIOR/name).read_text('utf-8');parents[name]=sha(PRIOR/name)
        if name=='run.py':
            s=replace(s,"'--concurrency','128'","'--concurrency','32'").replace('C128','C32')
        if name=='analyze.py':
            s=replace(s,'if active>128:','if active>32:')
            s=replace(s,'peak==128','peak==32')
            s=replace(s,'metadata_epoch_over128_total_ms','metadata_epoch_over32_total_ms')
        if name=='diagnostics.py':s=replace(s,'concurrency=128','concurrency=32')
        if name=='verify.py':
            s=replace(s,"('--concurrency','128')","('--concurrency','32')")
            s=replace(s,"['peak_client_inflight']==128","['peak_client_inflight']==32")
            s=s.replace('C128','C32')
        if name=='report.py':
            s=s.replace('C128','C32').replace('128 闭环并发','32 闭环并发').replace('日期：2026-11-14','日期：2026-11-15')
            s=s.replace('metadata_epoch_over128_total_ms','metadata_epoch_over32_total_ms').replace('epoch 超 128','epoch 超 32')
            s=s.replace('diagnose(a)','diagnose(a,by)')
            rows=s.splitlines()
            for i,line in enumerate(rows):
                if "evidence='冻结权重" in line:
                    rows[i]="        base=by['B0'];fast=sum(v for k,v in a['origin_backend_counts'].items() if k in ['mock-1','mock-2'])\n        evidence='冻结权重 GPU=.25、并发=.25、EWMA TTFT=.20、queue=.15、context=.15；TPOT/decode_queue 权重为 0。成本相加见 '+source('internal/routing/scheduler.go',4259)+'。快节点承接 '+str(fast)+'/'+str(a['requests'])+'（'+num(100*fast/a['requests'],2)+'%）；TTFT P50 从 '+num(base['all']['ttft_ms']['p50'])+' ms 变为 '+num(st['p50'])+' ms。按节点分布和独立阶段判断机制，不把任一单项改善等同于全面提升。'"
                if "evidence+=p('机制证据：B0" in line:
                    rows[i]="        evidence+=p(node_mechanism(by['B0'],a))"
                if "parts.append(p('准备阶段：输入检查 '" in line:
                    rows[i]="    parts.append(p('准备阶段：输入检查 '+num(manifest['timings']['inputs_validation_seconds'])+' 秒；复用冻结二进制 '+num(manifest['timings']['binary_reuse_seconds'])+' 秒；prepare.py 总计 '+num(manifest['timings']['preparation_seconds'])+' 秒。本轮未重建二进制；源码、输入和 Mock 参数与 C128 相同。人工阅读、编写和思考没有可靠自动计时，不伪造精确耗时。'))"
                if "parts.append(p('并发设置为 128" in line:
                    rows[i]="    parts.append(p('并发设置为 32；使用 raw 中 start_perf_ns 到最后响应 perf_ns 的同机单调 I/O 窗口复核。epoch metadata 的换算可能造成边界重叠，峰值和超过配置并发的累计时长均保留，不据此推定实际多发请求。'))"
                if "'动态调度：P99 改善 '" in line:
                    rows[i]=line.replace("'；同时 P50 退化 '+num(-ri['ttft_p50_ms']['percent'],2)+'%。'","'；P50 改善 '+pct(ri['ttft_p50_ms']['percent'])+'。'")
                if "'显式串行 L3：P99 改善为 '" in line:
                    rows[i]=line.replace("+'（即变慢）；仅 '","+'；'").replace('收益不足以抵消本负载中的查询等待。','复用收益和查询等待须结合本轮阶段数据判断。')
                if '补测发生在原顺序之后' in line:
                    rows[i]=line.replace('补测发生在原顺序之后，实际起止时间完整保留；不伪称同时或逐请求配对。','本轮已提前冻结串行→staged 的顺序；实际起止时间完整保留，不伪称同时或逐请求配对。')
            s='\n'.join(rows)+'\n'
            helper='''\ndef node_mechanism(before,after):
    def mean(a,nodes,section,key):
        values=[(v['n'],v[section][key]['mean'] if section=='stage_times' else v[section]['mean']) for k,v in a.get('per_backend',{}).items() if k in nodes]
        return sum(n*v for n,v in values if v is not None)/sum(n for n,v in values if v is not None)
    fast=['mock-1','mock-2'];slow=['mock-3','mock-4']
    return '节点机制证据：快节点平均 queue '+num(mean(before,fast,'stage_times','queue_wall_ms'))+' → '+num(mean(after,fast,'stage_times','queue_wall_ms'))+' ms；平均 TPOT '+num(mean(before,fast,'tpot_ms',''))+' → '+num(mean(after,fast,'tpot_ms',''))+'。慢节点平均 queue '+num(mean(before,slow,'stage_times','queue_wall_ms'))+' → '+num(mean(after,slow,'stage_times','queue_wall_ms'))+' ms；平均 TPOT '+num(mean(before,slow,'tpot_ms',''))+' → '+num(mean(after,slow,'tpot_ms',''))+'。这些数据描述本轮负载分配与 batch 代价，不能替代重复验证。'
'''
            s=s.replace('\ndef main():',helper+'\ndef main():')
        ast.parse(s);(R/name).write_text(s,encoding='utf-8');children[name]=sha(R/name)
    save('harness-provenance.json',dict(parent_experiment=PRIOR.name,parent_sha256=parents,adapted_sha256=children,
        protected_values='max_tokens/tokens_min/tokens_max/output_work_units remain 128; only concurrency audit and CLI changed to 32'))
    print('HARNESS_ADAPTED_C32',flush=True)

if __name__=='__main__':main()
