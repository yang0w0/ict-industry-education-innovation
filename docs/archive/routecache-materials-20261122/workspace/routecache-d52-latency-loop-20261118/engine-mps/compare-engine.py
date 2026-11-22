"""Compare transferred control and MPS pairs with state-specific direct denominators."""
import argparse
import hashlib
import json
from pathlib import Path
from private_mps import compare_measurements, require


def read_verified(folder,name,index):
    data=(folder/name).read_bytes()
    require(index.get(name)==hashlib.sha256(data).hexdigest(), "Missing/changed transfer receipt: "+name)
    return json.loads(data)


def arm(folder,mode,level,repeat):
    transfer=json.loads((folder/"transfer.json").read_bytes())
    read=lambda name:read_verified(folder,name,transfer)
    plan=read("campaign-plan.json")
    require(plan["id"]==folder.name and plan.get("mps_mode")==mode, "Different experiment mode")
    proof=read("engine-mode-proof.json")
    require(proof["mode"]==mode and proof["native_slots"]==[32]*4, "Private runtime proof mismatch")
    key=f"C{level}-{plan['id']}-r{repeat}"
    result=read(key+"-result.json")
    require(result.get("mps_mode")==mode and result["concurrency"]==level and result["repeat"]==repeat,
            "D/G result references different window")
    manifests=[read(key+"-"+role+"/manifest.json") for role in ("D","G")]
    require(manifests[0]["engine_identities"]==manifests[1]["engine_identities"], "Different engines inside D/G pair")
    for role,manifest in zip(("D","G"),manifests):
        require(manifest["role"]==role and manifest["concurrency"]==level and
                manifest["gateway_sha256"]==plan["gateway_sha256"] and manifest["input_sha256"]==plan["input_sha256"],
                "Manifest identity mismatch")
        if mode=="mps":
            receipt=read(key+"-"+role+"/mps-ownership.json")
            require(receipt["before"]==receipt["after"] and receipt["before"]["engines"]==manifest["engine_identities"],
                    "Client/server ownership differs inside window")
            if role=="D":
                first=receipt["before"]
            else:
                require(receipt["before"]==first,"D/G ownership receipts differ")
    return plan,proof,result


def compare(control,mps,level,repeat):
    a,ap,ar=arm(control,"control",level,repeat)
    b,bp,br=arm(mps,"mps",level,repeat)
    for field in ("native_runtime_sha256","physical_uuids","hardware","native_slots"):
        require(ap[field]==bp[field],"Engine configurations differ: "+field)
    return {"level":level,"repeat":repeat,"native_runtime_sha256":ap["native_runtime_sha256"],
            "control_job":a["id"],"mps_job":b["id"],**compare_measurements(ar,br,a,b)}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("control",type=Path)
    parser.add_argument("mps",type=Path)
    parser.add_argument("--level",type=int,choices=(32,64,128,256),required=True)
    parser.add_argument("--repeat",type=int,choices=(1,2,3),default=1)
    args=parser.parse_args()
    print(json.dumps(compare(args.control,args.mps,args.level,args.repeat),indent=2))
