"""Apply only the memo-owned delta to a verified sealed combined source."""
import hashlib
import json
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parents[1]


def sha(raw):return hashlib.sha256(raw).hexdigest()


def main():
    old=json.loads((ROOT/"BASELINE.json").read_text(encoding="utf-8"))
    cache=PROJECT/"l3-lifecycle-goal-20261113-01"
    v8=json.loads((cache/"qualified/v8-answer/QUALIFIED.json").read_text(encoding="utf-8-sig"))
    sealed=PROJECT/"routecache-origin-routing-goal-20261113-01/handoff/sealed-answer-combination-01"
    meta=json.loads((sealed/"SEALED.json").read_text(encoding="utf-8-sig"))
    archive=sealed/"source.zip"
    assert sha(archive.read_bytes())==meta["source_zip_sha256"]
    target=ROOT/"source-current"
    target.mkdir(exist_ok=False)
    with zipfile.ZipFile(archive) as z:
        names=[n for n in z.namelist() if not n.endswith("/")]
        assert len(names)==meta["files"]
        assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in names)
        original={n:sha(z.read(n)) for n in names}
        assert original["AGENTS.md"]==old["source_files"]["AGENTS.md"]
        m8=[n for n in names if n.startswith("internal/cache/")]
        assert all(original[n]==v8["source_sha256"].get(n) for n in m8)
        z.extractall(target)
    owned=["internal/cache/semantic.go","internal/cache/semantic_lifecycle.go","internal/cache/semantic_query_memo.go","internal/cache/semantic_rpc_stats.go"]
    for n in owned:
        assert original[n]==old["source_files"][n],n
        (target/n).write_bytes((ROOT/"source"/n).read_bytes())
    test="internal/cache/semantic_query_memo_contract_test.go"
    assert test not in original
    (target/test).write_bytes((ROOT/"source"/test).read_bytes())
    doc=target/"docs/interfaces/cache.md"
    raw=doc.read_bytes()
    anchor="查询 memo 使用完整输入 SHA-256".encode()
    assert raw.count(anchor)==1
    position=raw.index(anchor)
    preceding=raw[:position]
    newline=b"\r\r\n" if b"\r\r\n" in preceding[-10:] else b"\r\n" if b"\r\n" in preceding[-10:] else b"\n"
    ours=(ROOT/"source/docs/interfaces/cache.md").read_text(encoding="utf-8")
    observation=next(p for p in ours.split("\n\n") if p.startswith("新增查询 memo 观测："))
    raw=raw[:position]+observation.encode()+newline*2+raw[position:]
    raw+=newline*2+"2026-11-13 memo 专线变更：增加正/负 probe 命中、驻留条目/正文字节观测与固定 M8 CPU lane 标签；评分、安全门、独占 collection 前提及默认关闭保持。".encode()+newline
    doc.write_bytes(raw)
    current={p.relative_to(target).as_posix():sha(p.read_bytes()) for p in target.rglob("*") if p.is_file()}
    baseline=dict(archive=str(archive),archive_sha256=meta["source_zip_sha256"],binary_sha256=meta["gateway_sha256"],source_files=original)
    (ROOT/"BASELINE-CURRENT.json").write_text(json.dumps(baseline,indent=2),encoding="utf-8")
    report=dict(status="OFFLINE_MIGRATED_NOT_COMPILED",v7_archive_sha256=old["archive_sha256"],v8_archive_sha256=v8["source_zip_sha256"],combined_archive_sha256=meta["source_zip_sha256"],
                v7_to_v8_changed=[n for n,v in v8["source_sha256"].items() if old["source_files"].get(n)!=v],
                combined_M8_equals_v8=True,unchanged_memo_contract_files=owned,changed={n:dict(before=original.get(n),after=v) for n,v in current.items() if original.get(n)!=v},
                source_directory="source-current",baseline="BASELINE-CURRENT.json",source_files=current,scope="M8 only; retain sealed v8 SSE contract and combined routing/API/config; do not adopt unsealed integer development changes")
    (ROOT/"MIGRATION-v8.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="source_files"}))


if __name__=="__main__":main()
