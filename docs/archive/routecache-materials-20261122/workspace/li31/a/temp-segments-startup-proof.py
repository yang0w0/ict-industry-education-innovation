"""Read exact Qdrant sources; retain only hashes and numbered excerpts."""
import datetime
import hashlib
import json
from pathlib import Path
import urllib.request

COMMIT = "af7ab5b192f01c9d9cd7fff119eab2ae73755cc0"
ROOT = Path(__file__).resolve().parent
OLD = ROOT.parent.parent / "ls31" / "a"
REPO = ROOT.parent.parent / "ict-industry-education-innovation-develop"
CAP = 131072
prior_verification = json.loads((OLD / "source-verification.json").read_text(encoding="utf-8-sig"))
prior_freeze = json.loads((OLD / "freeze-manifest.json").read_text(encoding="utf-8-sig"))
if prior_freeze["source_commit"] != COMMIT:
    raise RuntimeError("cached provenance commit mismatch")

specs = [
    ("optimizer_paths", "lib/collection/src/optimizers_builder.rs", REPO / "artifacts/control-31/storage/official-sources/lib--collection--src--optimizers_builder.rs",
     [("const TEMP_SEGMENTS_PATH:", 0, 0), ("pub fn clear_temp_segments(", 0, 10), ("pub fn build_optimizers(", 0, 19)]),
    ("local_load", "lib/collection/src/shards/local_shard/mod.rs", OLD / "official-sources/lib--collection--src--shards--local_shard--mod.rs",
     [("    pub async fn load(", 0, 12), ("        clear_temp_segments(shard_path);", -5, 12), ("        // Apply outstanding operations from WAL", 0, 5)]),
    ("optimizer_recreate", "lib/collection/src/collection_manager/optimizers/segment_optimizer.rs", OLD / "official-sources/lib--collection--src--collection_manager--optimizers--segment_optimizer.rs",
     [("        // Ensure temp_path exists", -3, 14)]),
    ("main_order", "src/main.rs", None,
     [("    let toc = TableOfContent::new(", 0, 11), ("    // REST API server", 0, 23)]),
    ("toc_order", "lib/storage/src/content_manager/toc/mod.rs", None,
     [("    pub fn new(", 0, 11), ("            let collection = general_runtime.block_on(Collection::load(", 0, 27)]),
    ("collection_order", "lib/collection/src/collection/mod.rs", None,
     [("    pub async fn load(", 0, 14), ("            .load_shards(", -1, 17)]),
    ("holder_order", "lib/collection/src/shards/shard_holder/mod.rs", None,
     [("    pub async fn load_shards(", 0, 14), ("ShardReplicaSet::load(", -3, 21)]),
    ("replica_order", "lib/collection/src/shards/replica_set/mod.rs", None,
     [("    /// Recovers shard from disk.", 0, 8), ("                let res = LocalShard::load(", 0, 14)]),
]

records = []
for name, upstream, cached, excerpts in specs:
    url = f"https://raw.githubusercontent.com/qdrant/qdrant/{COMMIT}/{upstream}"
    if cached:
        raw = cached.read_bytes()
        prior = [item for item in prior_verification["files"] if item["path"].endswith(cached.name)]
        if len(prior) != 1 or hashlib.sha256(raw).hexdigest() != prior[0]["sha256"]:
            raise RuntimeError(f"cached source no longer matches frozen verification: {upstream}")
        origin = "existing read-only cache"
    else:
        with urllib.request.urlopen(url, timeout=30) as response:
            raw = response.read(CAP + 1)
            if response.status != 200 or response.url != url:
                raise RuntimeError(f"unexpected source response: {upstream}")
        if len(raw) > CAP:
            raise RuntimeError(f"source exceeded small-file cap: {upstream}")
        origin = "official immutable-commit response, memory only; full file not retained"
    lines = raw.decode("utf-8").splitlines()
    evidence = []
    for anchor, before, after in excerpts:
        matches = [i for i, line in enumerate(lines) if anchor in line]
        if len(matches) != 1:
            raise RuntimeError(f"nonunique/missing anchor: {upstream}: {anchor}: {matches}")
        index = matches[0]
        first, last = max(0, index + before), min(len(lines) - 1, index + after)
        evidence.append({"anchor": anchor, "first_line": first + 1, "last_line": last + 1,
                         "github": f"https://github.com/qdrant/qdrant/blob/{COMMIT}/{upstream}#L{first + 1}",
                         "numbered_lines": [f"{i + 1}: {lines[i]}" for i in range(first, last + 1)]})
    records.append({"id": name, "upstream_path": upstream, "url": url, "commit": COMMIT,
                    "release_label": "v1.15.1; matching prior frozen binary/source provenance",
                    "origin": origin, "read_only_cache_path": str(cached) if cached else None,
                    "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
                    "physical_line_count": len(lines), "excerpts": evidence})

result = {"utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "commit": COMMIT,
          "scope": "startup temp_segments cleanup/create and awaited ordering before REST thread",
          "source_limit_bytes_each": CAP, "new_full_source_files_retained": 0,
          "new_network_source_bytes_read": sum(item["bytes"] for item in records if item["read_only_cache_path"] is None),
          "sources": records}
target = ROOT / "temp-segments-startup-sources.json"
target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"output": str(target), "bytes": target.stat().st_size,
                  "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                  "new_network_source_bytes_read": result["new_network_source_bytes_read"]}))
