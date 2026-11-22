"""Read version-pinned upstream files; never connects to local Qdrant or runs traffic."""
import hashlib
import json
from pathlib import Path
import urllib.request

OUT = Path(__file__).resolve().parent
BASE = "https://raw.githubusercontent.com/qdrant/qdrant/v1.15.1/"
FILES = {
    "api": "docs/redoc/master/openapi.json",
    "config": "config/config.yaml",
    "types": "lib/segment/src/types.rs",
    "planner": "lib/segment/src/index/hnsw_index/hnsw.rs",
}

upstream, sources = {}, {}
for name, relative in FILES.items():
    request = urllib.request.Request(BASE + relative, headers={"User-Agent": "RouteCache-readonly-research"})
    with urllib.request.urlopen(request, timeout=30) as response:
        body = response.read()
    upstream[name] = body.decode("utf-8")
    sources[name] = {"url": BASE + relative, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}

api = json.loads(upstream["api"])
schemas = api["components"]["schemas"]
names = ("SearchRequest", "SearchParams", "HnswConfigDiff", "QuantizationSearchParams",
         "ScalarQuantizationConfig", "OptimizersConfigDiff", "VectorParams", "KeywordIndexParams")
selected = {}
for name in names:
    schema = schemas.get(name, {})
    selected[name] = {"required": schema.get("required", []), "properties": {
        field: {key: value for key, value in spec.items() if key in ("type", "minimum", "maximum", "default", "nullable", "$ref", "enum")}
        for field, spec in schema.get("properties", {}).items()
    }}
assert "params" in selected["SearchRequest"]["properties"]
assert {"hnsw_ef", "exact", "quantization", "indexed_only"} <= set(selected["SearchParams"]["properties"])
assert {"m", "ef_construct", "full_scan_threshold", "on_disk"} <= set(selected["HnswConfigDiff"]["properties"])
assert "memory" not in selected["VectorParams"]["properties"]
result = {"version": "1.15.1", "sources": sources, "selected_schema_fields": selected}
(OUT / "api-1.15.1-fields.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
for name, schema in selected.items():
    print(name + ": " + ",".join(schema["properties"]))
for source_name, token in (("config", "indexing_threshold_kb"), ("config", "full_scan_threshold_kb"), ("planner", "hnsw_ef"), ("planner", "full_scan_threshold")):
    lines = upstream[source_name].splitlines()
    print(source_name, token, [(number, line.strip()) for number, line in enumerate(lines, 1) if token in line][:10])
