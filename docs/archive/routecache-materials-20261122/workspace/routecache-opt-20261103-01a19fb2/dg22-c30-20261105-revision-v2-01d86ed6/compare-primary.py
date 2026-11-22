import csv
import json
from pathlib import Path
from audit_dg22 import HERE,load,sha


def main():
    producer=HERE.parent/"primary"
    with open(HERE/"requests.csv",encoding="utf-8",newline="") as f:own=list(csv.DictReader(f))
    with open(producer/"requests.csv",encoding="utf-8-sig",newline="") as f:other=[r for r in csv.DictReader(f) if r["arm"] in ["2","3"]]
    keys=lambda r:(r["arm"],r["request_id"])
    ours={keys(r):r for r in own};theirs={keys(r):r for r in other}
    assert len(ours)==len(theirs)==len(own)==len(other)==3103 and set(ours)==set(theirs)
    mismatch=[]
    mapping={"E_evaluable":"eligible_E","ET_evaluable":"eligible_ET","ETL_evaluable":"eligible_ETL",
             "score_busy_fast_idle_slow":"common_busy_fast_idle_slow","actual_backend":"actual_final_backend",
             "ET_event":"event_final","S1_original":"original_S1_backend","phase":"guard_phase","is_original_tail":"original_full_population_tail"}
    for key,r in ours.items():
        for a,b in mapping.items():
            if r[a]!=theirs[key][b]:mismatch.append([key,a,r[a],theirs[key][b]])
        for a,b in [("score_effective_a","common_effective_a"),("score_effective_b","common_effective_b"),("actual_backend_queue_ms","backend_queue_ms"),("native_TTFT_ms","native_TTFT_ms")]:
            if abs(float(r[a])-float(theirs[key][b]))>1e-9:mismatch.append([key,a,r[a],theirs[key][b]])
    summary=load(producer/"SUMMARY.json");independent=load(HERE/"DG22-INDEPENDENT.json")
    for a in independent["arms"]:
        p=next(x for x in summary["arms"] if x["arm"]==a["arm"])
        for policy,data in a["policies"].items():
            for field,x,y in [("denominator",data["evaluable_denominator"],p["definitions"][policy]["eligible"]),("events",data["common_event_n"],p["definitions"][policy]["events"])]:
                if x!=y:mismatch.append([a["arm"],policy,field,x,y])
    result={"passed":not mismatch,"requests_checked":3103,"sensitivity_summaries_checked":6,"differences":mismatch,
            "producer_sha256":{p.name:sha(p) for p in [producer/"SUMMARY.json",producer/"requests.csv"]},
            "independent_summary_sha256":sha(HERE/"DG22-INDEPENDENT.json"),"comparison_script_sha256":sha(Path(__file__))}
    (HERE/"primary-comparison.json").write_text(json.dumps(result,ensure_ascii=True,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result));raise SystemExit(0 if result["passed"] else 1)


if __name__=="__main__":main()
