"""Read only public isolation dimensions and times from the original Qdrant collection."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
import urllib.parse
import urllib.request
import yaml

window = Path(sys.argv[1])
phase = json.loads((window/"phase-times.json").read_bytes())
config = yaml.safe_load((window/"private-gateway.yaml").read_bytes())
collection = config["cache"]["l3"]["vector_store"]["collection"]
url = "http://127.0.0.1:6333/collections/" + urllib.parse.quote(collection, safe="") + "/points/scroll"
dimensions = ["tenant_scope","model_scope","revision_scope","knowledge_scope","constraint_scope","extra_scope","prompt_scope"]
unique = {k:set() for k in dimensions}
anonymous = sha256(b"anonymous").hexdigest()[:32]
rows, pages, offset = Counter(), 0, None
while True:
    body = {"limit":512,"with_vector": False, "with_payload":dimensions+["stored_at"]}
    if offset is not None:
        body["offset"] = offset
    req = urllib.request.Request(url, json.dumps(body).encode(), headers={"Content-Type":"application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=10) as response:
        result = json.load(response)["result"]
    pages += 1
    for point in result["points"]:
        p = point["payload"]
        for k in dimensions:
            unique[k].add(p[k])
        instant = p["stored_at"]*1_000_000_000
        who = "anonymous" if p["tenant_scope"] == anonymous else "other_tenant"
        if instant + 1_000_000_000 <= phase["native_enter_ns"]:
            period = "before_native_enter"
        elif instant >= phase["native_enter_ns"]:
            period = "after_native_enter"
        else:
            period = "time_resolution_overlap"
        rows[who+"/"+period] += 1
    offset = result.get("next_page_offset")
    if offset is None:
        break
print(json.dumps({"pages":pages, "total_points":sum(rows.values()), "counts":dict(rows),
                  "scope_cardinalities":{k:len(v) for k,v in unique.items()}}))
