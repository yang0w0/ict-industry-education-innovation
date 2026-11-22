"""Extract fixed local CPU labels via the bundled Go pprof parser."""
import argparse
import json
from pathlib import Path
import re
import subprocess


def parse_tags(text):
    active=False; result={}
    scale={"ns":1e-6,"us":1e-3,"µs":1e-3,"μs":1e-3,"ms":1,"s":1000,"m":60000,"h":3600000}
    for line in text.splitlines():
        if "routecache_semantic_lane: Total" in line:
            active=True;continue
        if not line.strip():
            active=False;continue
        if active:
            match=re.match(r"\s*([0-9.]+)(ns|us|µs|μs|ms|s|m|h)\s+\([^)]*\):\s*(lookup|background)\s*$",line)
            if match:result[match[3]]=float(match[1])*scale[match[2]]
    return {lane:result.get(lane) for lane in ("lookup","background")}


def main():
    p=argparse.ArgumentParser();p.add_argument("profile",type=Path);p.add_argument("--go",type=Path,required=True);p.add_argument("--success",type=int,required=True);a=p.parse_args()
    r=subprocess.run([str(a.go),"tool","pprof","-tags",str(a.profile)],capture_output=True,text=True,encoding="utf-8",check=True)
    tags=a.profile.with_suffix(".tags.txt");tags.write_text(r.stdout,encoding="utf-8")
    values=parse_tags(r.stdout)
    result=dict(sampled_cpu_ms=values,ms_per_all_business_success={k:v/a.success if v is not None and a.success else None for k,v in values.items()},success_denominator=a.success,
                scope="sampled gateway M8 owned-work labels; profile interval is recorded separately and may differ at load boundaries; excludes unlabelled CPU and remote service CPU; inherited long-lived transport goroutines are not exact per-request accounting")
    a.profile.with_suffix(".lanes.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result))


if __name__=="__main__":main()
