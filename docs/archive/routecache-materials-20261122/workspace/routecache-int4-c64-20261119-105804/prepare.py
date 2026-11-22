import hashlib
import json
from pathlib import Path

root=Path(__file__).resolve().parent
workspace=root.parent
model="Qwen3.6-27B-GPTQ-Int4"
fixture=workspace/"routecache-l3-fast-design-20261116-01"/"long-round-06"/"labels.jsonl"
historical=workspace/"routecache-aiperf-semantic-c64-20261118-220037"
facts={"S1":"1800","S2":"512","S3":"2","S4":"10000"}
system="实验资料：跨副本共享缓存条目默认保留1800秒；嵌入向量每条512维；重排接口一次最多接收2条候选；进程内缓存最多保留10000个条目。请按资料回答，只输出整数，不附单位或说明。"
new_system="请按当前工单给出的独立记录回答。只输出整数，不附单位或说明。"

def payload(prompt, context):
    return {"model": model, "messages":[{"role":"system","content":context},{"role":"user","content":prompt}],
            "temperature":0,"max_tokens":32,"stream":True,"chat_template_kwargs":{"enable_thinking":False},
            "stream_options":{"include_usage":True}}

def line(stream,row):
    stream.write(json.dumps(row,ensure_ascii=False,separators=(",",":"))+"\n")

seen=set()
rows=0
with fixture.open(encoding="utf-8-sig") as source, (root/"workload.jsonl").open("w",encoding="utf-8",newline="\n") as requests, (root/"labels.jsonl").open("w",encoding="utf-8",newline="\n") as labels:
    for sample in map(json.loads,source):
        if sample["cohort"]!="REPEAT" or sample["prompt"] in seen:
            continue
        seen.add(sample["prompt"])
        intent=sample["intent_id"]
        value=str(100000+rows*7919)
        novel=f"工单 N{rows:05d} 的独立核验值是 {value}。请返回这条工单的核验值。"
        pair=[("NEW",f"N{rows:05d}",novel,new_system,value),("REPEAT",intent,sample["prompt"],system,facts[intent])]
        for cohort,key,prompt,context,answer in pair:
            session=f"{cohort}-{rows:05d}"
            line(requests,{"session_id":session,"payload":payload(prompt,context)})
            line(labels,{"session_id":session,"sequence":2*rows+(cohort=="REPEAT"),"cohort":cohort,"intent":key,
                         "expected":answer,"prompt":prompt,"prompt_sha256":hashlib.sha256(prompt.encode()).hexdigest()})
        rows+=1
        if rows==10000:
            break
assert rows==10000
seeds_source=workspace/"routecache-full-vs-baseline-20261115-01"/"primes.json"
seeds=json.loads(seeds_source.read_text(encoding="utf-8-sig"))
seeds=[{"intent":x["intent_id"],"expected":facts[x["intent_id"]],"payload":payload(x["prompt"],system)} for x in seeds]
assert sorted(x["intent"] for x in seeds)==sorted(facts)
(root/"seeds.json").write_text(json.dumps(seeds,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
config=json.loads((historical/"configs"/"G.json").read_text(encoding="utf-8-sig"))
config["auth"]={"allow_anonymous":True}
cache_rev=root.name.replace("-","_")
spec=config["models"][0]
spec.update(name=model,backend_model=model,cache_revision=cache_rev,max_context=32768,
            endpoints=[{"id":f"gpu{i}","url":f"http://127.0.0.1:{8000+i}","weight":1} for i in range(4)])
config["collector"]["metrics_label_filters"]=[f"model_name={model}"]
config["cache"]["l3"]["knowledge_revision"]=cache_rev
config["cache"]["l3"]["vector_store"]["collection"]=cache_rev
(root/"gateway.json").write_text(json.dumps(config,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
for name in ("workload.jsonl","labels.jsonl","seeds.json","gateway.json"):
    with (root/name).open("rb") as stream:
        print(name,hashlib.file_digest(stream,"sha256").hexdigest())
print("pairs",rows)
