"""Measure a stratified cosine sample using the unchanged CPU embedding asset."""
import json
from collections import Counter
from itertools import islice
from pathlib import Path
import sys

from embedding_server import Embedder

dataset, embed_model, output = map(Path, sys.argv[1:])
with (dataset / "warmup.jsonl").open(encoding="utf8") as stream:
    anchors = {x["session_id"]: x for x in map(json.loads, stream)}
embedder = Embedder(embed_model, 8)
keys = list(anchors)
vectors = {}
for i in range(0, len(keys), 24):
    batch = keys[i:i+24]
    texts = [anchors[a]["payload"]["messages"][-1]["content"] for a in batch]
    vectors.update(zip(batch, embedder.encode(texts), strict=True))
quotas = Counter()
samples = []
with (dataset / "requests.jsonl").open(encoding="utf8") as r, (dataset / "labels.jsonl").open(encoding="utf8") as l:
    for statement, truth in zip(map(json.loads, r), map(json.loads, l), strict=True):
        if truth["kind"] != "semantic":
            continue
        key = (truth["anchor"], truth["wording"])
        if quotas[key] >= 2:
            continue
        quotas[key] += 1
        samples.append((truth, statement["payload"]["messages"][-1]["content"]))
        if len(samples) == 72 * 4 * 2:
            break

rows = []
by_domain = {}
for i in range(0, len(samples), 24):
    batch = samples[i:i+24]
    encoded = embedder.encode([text for _, text in batch])
    for (label, _), vector in zip(batch, encoded, strict=True):
        cosine = float(vector @ vectors[label["anchor"]])
        band = "fast_threshold" if cosine >= .95 else "rerank_threshold" if cosine >= .85 else "below_min"
        by_domain.setdefault(label["domain"], Counter())[band] += 1
        rows.append({k: label[k] for k in ("id", "domain", "tier", "anchor", "wording", "payload_sha256")}
                    | {"cosine": cosine, "band": band})
result = {"kind": "offline cosine sample, first two per anchor and wording family",
          "sample_size": len(rows), "by_domain": by_domain,
          "bands": Counter(row["band"] for row in rows),
          "minimum": min(row["cosine"] for row in rows), "maximum": max(row["cosine"] for row in rows),
          "request_paths_measured": False, "sample": rows}
output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
print(json.dumps({k: result[k] for k in ("sample_size", "bands", "by_domain", "minimum", "maximum")}))
