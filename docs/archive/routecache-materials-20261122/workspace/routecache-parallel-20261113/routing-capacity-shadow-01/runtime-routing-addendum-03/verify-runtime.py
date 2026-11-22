"""Read actual startup records and owning-source hashes; never run gateway/tests."""
import collections
import hashlib
import json
import math
from pathlib import Path
import time
import zipfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
ORIGIN=ROOT.parent.parent/'routecache-origin-routing-goal-20261113-01'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
assert sha(ROOT/'RECEIPT.json')=='723c7de25608b0cb1bdd94e1dae677bd5291f51ce26de8ff8e7ab06d9dbf149b'
sources={}
with zipfile.ZipFile(ORIGIN/'handoff/sealed-inputs-01/source-original-v5.zip') as z:
    for rel in ['cmd/gateway/main.go','internal/routing/output_pool.go','internal/routing/scheduler.go']:
        data=z.read(rel)
        sources[('a78',rel)]=(data,'sealed source-original-v5.zip/'+rel)
for rel in ['cmd/gateway/main.go','internal/routing/output_pool.go','internal/routing/scheduler.go']:
    p=ORIGIN/'integration-answer-v1-source'/rel
    sources[('909d',rel)]=(p.read_bytes(),str(p))
source_rows=[]
for label,name in [('a78','build-original-RECEIPT.json'),('909d','build-cache-RECEIPT.json')]:
    batch='combination-target-01' if label=='a78' else 'routing-wc08-screen-02'
    receipt=read(ORIGIN/'runs'/batch/'reproduction'/name)
    expected={k.replace('\\','/'):v for k,v in receipt['source_sha256'].items()}
    for rel in ['cmd/gateway/main.go','internal/routing/output_pool.go','internal/routing/scheduler.go']:
        data,location=sources[(label,rel)]
        actual=hashlib.sha256(data).hexdigest()
        assert actual==expected[rel],(label,rel)
        lines=data.decode('utf-8-sig').splitlines()
        blocks=[]
        if rel=='cmd/gateway/main.go':
            needles=['strategy             = flag.String','strategyName :=','case "dynamic":','case "round_robin":','sc.TTFTNormalizeMS =','sc.Strategy =','pool := routing.DefaultOutputPoolConfig','pool.MediumWeights =','routing.NewScheduler(sc','logger.Info("routing_strategy_mode"']
            for i,line in enumerate(lines):
                if any(n in line for n in needles):
                    a=max(0,i-1);b=min(len(lines),i+7)
                    blocks.append(dict(first=a+1,last=b,text='\n'.join(f'{j+1}: {lines[j]}' for j in range(a,b))))
        source_rows.append(dict(build=label,path=rel,owning_location=location,sha256=actual,
            owning_build_receipt=str(ORIGIN/'runs'/batch/'reproduction'/name),excerpts=blocks))

arms=[];inputs=[]
for batch,arm,label,tag in [('combination-target-01','06-R1','a78','C500'),('combination-target-01','07-R1','a78','C500'),('routing-wc08-screen-02','02-G-WC08','909d','WC08'),('routing-wc08-screen-02','03-G-WC08','909d','WC08')]:
    base=ORIGIN/'runs'/batch/arm/'gateway'
    started=read(base/'instance/started.json');receipt=read(base/'receipt.json')
    assert started['executable_sha256']==receipt['gateway_sha256']
    name='build-original-RECEIPT.json' if label=='a78' else 'build-cache-RECEIPT.json'
    br=read(ORIGIN/'runs'/batch/'reproduction'/name)
    assert receipt['gateway_sha256']==br['binaries']['gateway.exe']
    command=started['command']
    assert '-config' in command and Path(command[command.index('-config')+1]).resolve()==(base/'instance/config.json').resolve()
    supplied_routing=None
    for i,arg in enumerate(command):
        if arg in ('-routing','--routing'):supplied_routing=command[i+1]
        elif arg.startswith(('-routing=','--routing=')):supplied_routing=arg.split('=',1)[1]
    assert supplied_routing in (None,'dynamic')
    cfg=read(base/'instance/config.json')
    startup=[];startup_paths=[];branches=collections.Counter();buckets=collections.Counter();plateau=[];slopes=[];fit_points=[];errors=[]
    with (base/'instance/gateway.log').open(encoding='utf-8-sig') as f:
        for line_no,line in enumerate(f,1):
            line=line.strip()
            if line.startswith('[startup]'):startup_paths.append(dict(line=line_no,text=line));continue
            if not line.startswith('{'):continue
            log=json.loads(line)
            if log.get('msg')=='routing_strategy_mode':startup.append(dict(line=line_no,record=log))
            if log.get('msg')!='request':continue
            branches[str(log.get('route_strategy'))]+=1
            if 'output_class' in log:buckets[log['output_class']]+=1
            for d in log.get('route_decision_evidence',[]):
                fields={(v['candidate_backend_id'],v['field']):v for v in d['fields']}
                for score in d['candidate_scores']:
                    t=fields.get((score['backend_id'],'ewma_ttft_ms'),{})
                    value=t.get('value');age=t.get('age_at_decision_ms');c=score['contributions']['ewma_ttft']
                    if t.get('valid') and isinstance(value,(int,float)) and value>0 and isinstance(age,(int,float)) and 0<=age<4900:
                        fit_points.append((value,c))
                        if value>=500:plateau.append(c)
                        elif value<490:slopes.append(c/value)
                    contribution=score['contributions']
                    recon=sum(v for k,v in contribution.items() if k!='error_penalty')/1.6+contribution.get('error_penalty',0)
                    if t.get('valid') and isinstance(age,(int,float)) and age>5000:
                        recon-=.02*min(1,(age-5000)/15000)
                    errors.append(score['cost']-recon)
    assert len(startup)==1 and startup[0]['record']['strategy']=='weighted_cost'
    assert any(str(base/'instance/config.json') in x['text'] for x in startup_paths)
    fit=dict(status='UNKNOWN_NO_RUNTIME_NUMERIC_CONTRIBUTION_LOG',fresh_points=0)
    if tag=='WC08':
        assert slopes
        slope=sorted(slopes)[len(slopes)//2]
        assert abs(slope-.0016)<1e-12
        fit=dict(status='ONLY_RATIO_IDENTIFIED_NO_SATURATED_POINTS',
            fresh_points=len(fit_points),saturated_points=len(plateau),unsaturated_points=len(slopes),
            observed_weight_div_normalizer=slope,
            separately_identified_weight=None,separately_identified_normalizer=None,
            cost_reconstruction_assumed_sum=1.6,cost_max_abs_residual=max(map(abs,errors)),
            scope='Config/source supports .8 and500; unsaturated runtime points identify their ratio only. No separate numeric identification claim for this arm.')
        if plateau:
            weight=max(plateau);normalizer=weight/slope
            assert abs(weight-.8)<1e-12 and abs(normalizer-500)<1e-8
            assert max(abs(c-weight*min(1,v/normalizer)) for v,c in fit_points)<1e-10
            saturated_raw=[v for v,c in fit_points if v>=500]
            assert max(saturated_raw)-min(saturated_raw)>1
            fit.update(status='RUNTIME_PLATEAU_AND_SLOPE_IDENTIFY_PARAMETERS',
                separately_identified_weight=weight,separately_identified_normalizer=normalizer,
                saturated_raw_range=[min(saturated_raw),max(saturated_raw)],
                scope='Distinct raw values on constant contribution plateau plus unsaturated slope constrain .8 and500 within owning-source clamped function.')
    arms.append(dict(batch=batch,arm=arm,provenance_arm_label=tag,label_is_not_proof=True,
        executable_sha256=started['executable_sha256'],started_pid=started['pid'],gateway_command=command,
        supplied_routing_CLI=supplied_routing,effective_entrypoint='dynamic (owning source default; actual command supplied no overriding flag)',
        actual_runtime_strategy='weighted_cost',strategy_proof='Actual started command + matched binary/build source + exact config path + runtime routing_strategy_mode record',
        startup_strategy=startup,startup_config_path=startup_paths,
        request_route_branch_counts=dict(branches),request_output_class_counts=dict(buckets),
        configured_normalizer=cfg['routing']['ttft_normalize_ms'],
        numerical_weight_runtime_evidence=fit,
        C500_numeric_scope='config500 and default medium .2 are source/config assembly evidence; lean lacks independent per-request numeric fit, leave runtime numeric proof UNKNOWN' if tag=='C500' else None,
        owning_source_build=label,not891_dynamic_execution=True))
    for p in [base/'instance/started.json',base/'receipt.json',base/'instance/config.json',base/'instance/gateway.log',ORIGIN/'runs'/batch/'reproduction'/name]:
        inputs.append(dict(path=str(p),sha256=sha(p)))

packet=dict(status='READ_ONLY_RUNTIME_ROUTING_AND_CAPACITY_SCOPE_ADDENDUM',arms=arms,owning_source=source_rows,
    original_data_receipt_sha256=sha(ROOT/'RECEIPT.json'),
    scope='4 historical arms only; C500/WC08 columns in old files are provenance labels.891 source field map remains static; no other group B reviewed.',
    changed_originals=False,no_Go_native_or_service=True,inputs=inputs)
(HERE/'EVIDENCE.json').write_text(json.dumps(packet,ensure_ascii=False,indent=2),encoding='utf-8')
lines=['四个历史臂实际路由及容量观察扩展范围补充（不改原723c收据和逐行资料）',
 '旧CSV的policy=C500/WC08首先是来源标签，不以config字面值作为实际入口证明。891是另一个静态挂点依据，不能把本四臂a78/909d运行称891实测。',
 '四臂均有instance/started.json真实启动命令：只有-config绝对路径及-semantic-shutdown-drain 8s，没有-routing覆盖；executable SHA与同臂receipt及原build收据一致。owning main原文SHA逐一匹配原build收据：a78 main074c1465…，909d main11d26d5f…。两者-routing默认dynamic，dynamic才buildDynamicRouting/EnableScheduler，round_robin是另分支；启动routing_strategy_mode记录实际sc.Strategy=weighted_cost。结合命令/源/启动记录，四臂实际weighted_cost成立，不是单凭config推断。',
 '每臂精确命令、启动行号/原记录、运行route分支计数、config路径、源代码行号及输入SHA见EVIDENCE.json。',
 '数值权重区别证据等级：C500两臂lean没有逐候选贡献，normalizer500和默认medium .2有绑定配置/装配源码支持，但独立运行数值复核仍UNKNOWN；本容量报告不借标签声称数值权重已实测。WC08两臂都有新鲜EWMA与记录贡献；02有饱和平台和未饱和斜率，可独立约束TTFT权重.8与normalizer500；03没有饱和平台，只能独立确认weight/normalizer=.0016，不能把两个数各自声称为独立运行辨识。其.8/500仍为配置/源码装配支持，运行贡献比值与之相容。各臂实际点数和残差见EVIDENCE.json；其余系数不因此自动变成独立实测。',
 '现有同backend队列、实际Do、731/1474及88/161、3/289诊断分母与本数值权重证明解耦，原数据不需重写。此补件不复核或担保缓存组其他B线的路由，不变更原R0策略，不运行任何机器测试。', '容量观察扩展的缺失措辞仅指所需capacity epoch/scrape/admission新增字段与独立开关，不是891整个observer不存在。891已具备prepareAttempt、actualDo callback登记、httptrace及request-local有界snapshot；最窄跨模块范围和已有/缺失映射见CAPACITY-SCOPE.zh-CN.txt及MODULE-SCOPE.json。不重写原v02数据，也不要求重做现有observer/SSE reader。']
(HERE/'ADDENDUM.zh-CN.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
receipt=dict(stage='RUNTIME_ROUTING_AND_CAPACITY_SCOPE_ADDENDUM_03',created_unix=time.time(),status='PROVEN_4_ARMS_WEIGHTED_COST_WITH_NUMERIC_LIMITS',
    actual_strategy_all4='weighted_cost',C500_numeric_runtime='UNKNOWN_LEAN_NO_INDEPENDENT_FIT',
    WC08_numeric_runtime='02 plateau+slope identify .8/500;03 unsaturated points identify ratio .0016 only;separate values not independently identified in03',
    parent_sha256=sha(ROOT/'RECEIPT.json'),parent_unchanged=True,
    no_new_Go_native_service=True,
    previous_runtime_addendum_sha256='ae0699822789df91359865250048907e901ec6eb23104ff2337b3c82640c465e',
    capacity_extension_scope='M4/M5/M7/M11 plus dedicated default-off option wiring M0/M12; current scalar observer reused; no reader/adapter/Mock algorithm rewrite',
    files=[dict(path=p.name,sha256=sha(p)) for p in [Path(__file__),HERE/'EVIDENCE.json',HERE/'ADDENDUM.zh-CN.txt',HERE/'CAPACITY-SCOPE.zh-CN.txt',HERE/'MODULE-SCOPE.json',HERE/'891-EXISTING-SCALAR.json']])
dest=HERE/'RECEIPT.json';assert not dest.exists();dest.write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(path=str(dest),sha256=sha(dest),arms=[dict(arm=a['arm'],strategy=a['actual_runtime_strategy'],numeric=a['numerical_weight_runtime_evidence']) for a in arms])))
