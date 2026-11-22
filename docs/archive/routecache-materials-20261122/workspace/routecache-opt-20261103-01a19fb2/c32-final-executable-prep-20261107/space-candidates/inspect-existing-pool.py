"""Read exactly the prior owned candidate pool and four remaining originals.

No directory walk, compression, archive creation, deletion, process control,
cache inspection, or ledger change. Existing23 are excluded, never targets.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(name):
    return json.loads((ROOT/name).read_text(encoding="utf-8"))


def sha_file(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def identity(path):
    p = Path(path)
    return {"path": str(p), "bytes": p.stat().st_size, "sha256": sha_file(p)}


pool_path = "c32-online-epochs-space-plan-20261106/historical/gzip-candidates.json"
old_path = "c32-online-epochs-space-plan-20261106/file-plan.json"
seventeenth_path = "c32-online-epochs-resume17-20261106/archive17/plan.json"
six_path = "c32-online-execution-v5-20261106/archive6/completion.json"
protection_path = "c32-online-execution-v5-20261106/archive6/source-plan.json"
refs_path = "c32-online-epochs-space-plan-20261106/historical/reference-index.json"
pool, old, seventeenth, six, protected, refs = [read(p) for p in (pool_path, old_path, seventeenth_path, six_path, protection_path, refs_path)]
norm = lambda x: str(Path(x).resolve()).casefold()
excluded = {norm(x["source"]) for x in old["files"]} | {norm(seventeenth["entry"]["source"])} | {norm(x["source"]) for x in six["archives"]}
assert len(excluded) == 23
protected_paths = {norm(x) for x in protected["preservation_paths"]}
remaining = [x for x in pool["files"] if norm(x["path"]) not in excluded]
assert len(pool["files"]) == 27 and len(remaining) == 4
reference_by_id = {x["id"]: x for x in refs["references"]}


def inspect(item):
    p = Path(item["path"])
    before = p.stat()
    actual_sha = sha_file(p)
    after = p.stat()
    window_path = Path(item["window"]["path"])
    window = json.loads(window_path.read_text(encoding="utf-8"))
    before_key = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
    after_key = (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
    checks = {
        "not_in_existing23": norm(p) not in excluded,
        "not_in_protected101": norm(p) not in protected_paths,
        "known_eligible_pool_record": item.get("eligible") is True and item.get("streaming_roundtrip_passed") is True and item.get("source_identity_unchanged") is True,
        "source_unchanged_during_read": before_key == after_key,
        "source_matches_original_sha_size_mtime_fileID": actual_sha == item["source_sha256"] and after.st_size == item["size"] and after.st_mtime_ns == item["mtime_ns"] and after.st_ino == item["file_index"] and (after.st_dev & 0xffffffff) == item["volume_serial"],
        "window_same_identity": sha_file(window_path) == item["window"]["sha256"],
        "historical_window_closed": window.get("state") == "complete" and window.get("exit_code") == 0 and window.get("failure") is None and window.get("owned_children_still_alive") == [],
        "historical_exclusive_probes_passed": item.get("exclusive_share0_read_probe_before", {}).get("probe_succeeded") is True and item.get("exclusive_share0_read_probe_after", {}).get("probe_succeeded") is True,
        "not_model_cache_or_WIP_by_frozen_classification": item.get("use_classification", "").startswith("sealed historical native request evidence/log;") and p.name in ("profile_export_raw.jsonl", "mock.stderr.log"),
    }
    rank = 24+remaining.index(item)
    destination = ROOT/"evidence-archives/final-space-proposal-20261107"/f"{rank:02d}-{actual_sha[:12]}-{p.name}.gz"
    checks["new_proposed_target_absent"] = not destination.exists()
    return {"proposal_only_not_authorized": True, "candidate_rank": rank, "source": str(p), "source_current": {"bytes": after.st_size, "sha256": actual_sha, "mtime_ns": after.st_mtime_ns, "file_index": after.st_ino, "stat_device": after.st_dev, "win32_volume_serial_low32": after.st_dev & 0xffffffff},
            "historical_original_identity": {k: item[k] for k in ("volume_serial", "file_index", "hardlink_count", "allocated_bytes", "mtime_ns", "source_sha256")},
            "checks": checks, "candidate_evidence_passed": all(checks.values()),
            "closure_evidence": {"path": str(window_path), "sha256": item["window"]["sha256"], "state": window["state"], "exit_code": window["exit_code"], "failure": window.get("failure"), "owned_children_still_alive": window.get("owned_children_still_alive"), "historic_aiperf_pid": window.get("aiperf_pid"), "finished_at_utc": window.get("finished_at_utc")},
            "historical_compression_measurement": {k: item[k] for k in ("compressed_bytes", "compressed_sha256", "compressed_allocated_upper_bytes", "net_logical_bytes", "net_allocated_bytes", "net_safe_bytes", "roundtrip_bytes", "roundtrip_sha256")},
            "compression_not_repeated": True, "proposed_archive": str(destination),
            "proposed_restore_mapping": {"source_original_exact_path": str(p), "archive": str(destination), "expected_original_bytes": after.st_size, "expected_original_sha256": actual_sha, "original_mtime_ns": after.st_mtime_ns, "restore_no_overwrite": True, "archive_not_created": True},
            "existing_readers_requiring_restore": [reference_by_id[i] for i in item.get("reference_ids", [])],
            "execution_preconditions": ["separate explicit authorization for these exact originals and destinations", "fresh same-handle exclusive source ownership/identity/SHA and target-absence checks", "admitted full-scope gross archive creation peak/held-open allocation budget", "full gzip SHA/length and complete decode original-SHA/length before any separately authorized original replacement", "durable restore map/old mtime/delete-ready first; never overwrite originals on restore", "fresh post-action full inventory; historical net figures are not automatic current admission"],
            "current_open_handle_free_status": "NOT_PROBED; historical share0 succeeded and bytes/identity remain unchanged, but recheck only at an authorized archive execution"}


with ThreadPoolExecutor(max_workers=2) as workers:
    candidates = list(workers.map(inspect, remaining))
eligible = [x for x in candidates if x["candidate_evidence_passed"]]
safe = sum(x["historical_compression_measurement"]["net_safe_bytes"] for x in eligible)
minimum_release = 1118221233  # supplied current strict-layout deficit, not a new stock scan
value = {"schema": "existing_owned_pool_remaining4_readonly_review_v1", "state": "INSUFFICIENT_KNOWN_CANDIDATES_NO_EXECUTABLE_GO_SPACE_PLAN", "authorization": "PROPOSAL_ONLY_NO_ARCHIVE_OR_REPLACEMENT_AUTHORIZED", "reported_current_minimum_release_bytes": minimum_release, "deficit_source": "parent's current strict24GiB layout assessment; this review does not scan/recompute global stock", "known_pool_count": 27, "excluded_existing_archives_count": 23, "remaining_candidate_count": 4, "candidate_evidence_passed_count": len(eligible), "historical_expected_max_safe_release_bytes": safe, "remaining_deficit_at_least_bytes": minimum_release-safe, "compression_repeated": False, "archive_created": 0, "source_modified_or_removed": 0, "ledger_mutations": 0, "MC_or_other_tasks_touched": False, "directory_scan_performed": False,
         "limits": ["four candidates alone cannot satisfy existing space gate", "historical gzip measurements reused only after current exact source SHA/identity match", "future archive/restore metadata and transient allocation need their own explicit finite allowance", "no further files, cache, WIP, DB or original23 archives were added to operation scope", "cannot produce a complete executable release set for remaining>=845168493B from this bounded owning inventory"],
         "source_identities": [identity(ROOT/p) for p in (pool_path, old_path, seventeenth_path, six_path, protection_path, refs_path)], "candidates": candidates}
with (HERE/"CANDIDATES.json").open("x", encoding="utf-8") as f:
    json.dump(value, f, ensure_ascii=False, indent=2);f.write("\n")
lines = ["# 原owned清单的剩余空间候选：不足以GO", "", "只读现成27份候选记录，排除已归档23份后，仅有以下4份；当前原件size/mtime/FileID/SHA、原闭合窗口SHA全部定向核对。没有全盘/目录遍历，没有再次压缩，没有创建归档、删除原件或修改恢复映射。", "", "| 候选 | 原件字节 | FileID | 已测净safe释放字节 | 现身份/闭合证据 |", "|---|---:|---:|---:|---|"]
for x in candidates:
    lines.append(f"| {x['source']} | {x['source_current']['bytes']} | {x['source_current']['file_index']} | {x['historical_compression_measurement']['net_safe_bytes']} | {'PASS' if x['candidate_evidence_passed'] else 'FAIL'}；原window complete/exit0/no live children |")
lines += ["", f"现严格布局最少需释放 **{minimum_release}字节**（沿用主控当前评估，非本次重扫）。四份历史已测净safe合计 **{safe}字节**，即使全部另获授权并成功原件替换，仍至少缺 **{minimum_release-safe}字节**，未计新增映射/报告/归档瞬时开销。因此**不能据此给出满足当前24GiB门的具体可执行释放方案，也不建议把仅批准这四份当作解锁方案**。", "", "这四份来自已封存的历史native导出或Mock stderr，不是模型、cache或WIP；均不在原101保护引用内。已有原始plain路径读者被列出，若未来另获授权归档，必须保留逐源精确恢复映射、原mtime、全字节SHA/长度与无覆盖恢复，不能改写旧失败或清理旧证据。当前读取不证明现在没有任何只读句柄；真正归档前仍须重新作同handle独占检查及全范围瞬时/终态准入。", "", "具体当前SHA、卷序号/FileID、原closed window、已测gzip SHA/长度、旧引用及**未执行**的候选目的路径/恢复条目见`CANDIDATES.json`。新目的路径只作为提案文字，未创建其目录或归档。原23份归档及恢复映射不列为操作对象、不改动。", "", "现有有限候选不足。剩余条件是另提供足额且明确owned/closed/非WIP的可审阅对象清单，或对资源方案作新的明确决定；本次不扩扫描、不杜撰释放来源、不提高容量门。预算和管理员卷许可单独通过也不能解除这个空间阻断。"]
with (HERE/"CANDIDATES.md").open("x", encoding="utf-8") as f:f.write("\n".join(lines)+"\n")
print(json.dumps({"remaining": len(candidates), "evidence_passed": len(eligible), "safe_release": safe, "remaining_gap": minimum_release-safe, "space_GO": False}, ensure_ascii=False))
