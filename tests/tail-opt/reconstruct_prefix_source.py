#!/usr/bin/env python3
"""Reconstruct the pre-fix source state of internal/cache/semantic.go.

The fix introduced a canonical *record* identity (semanticRecordKey) and made
the stored Qdrant point id derive from it instead of from the raw question
plus the answer bytes.  This script reverses exactly that transformation so the
pre-fix binary used in the ablation can be traced back to a source file
instead of only to an opaque sha256.

Two independent checks are available:

  --out <path>            write the reconstructed pre-fix file and print its
                           sha256 plus the unified diff (post-fix -> pre-fix)
  --expect-sha <sha256>   fail unless the reconstruction hashes to <sha256>

  --verify-binary <sha256>  temporarily install the reconstruction into the
                           workspace, rebuild ./cmd/gateway, compare the
                           binary sha256 with <sha256>, and always restore the
                           working tree afterwards.

The script never leaves the working tree modified: the original bytes are kept
in memory and written back in a finally block.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

WORKSPACE = None
TARGET = None


def resolve_workspace(workspace=None) -> Path:
    root = Path(workspace if workspace is not None else
                os.environ.get("MAAS_GATEWAY_PROJECT_ROOT", Path(__file__).resolve().parents[2]))
    if not root.is_absolute() or not root.is_dir():
        raise ValueError("workspace must be an existing absolute directory")
    if not (root / "internal" / "cache" / "semantic.go").is_file():
        raise ValueError("workspace source file is missing: internal/cache/semantic.go")
    return root.resolve()


def validate_outputs(paths, target: Path) -> None:
    seen = {target.resolve()}
    for value in paths:
        if value is None:
            continue
        path = Path(value)
        if not path.is_absolute():
            raise ValueError("output path must be absolute")
        if os.path.lexists(path):
            raise ValueError("output path already exists: " + str(path))
        resolved = path.resolve()
        if resolved in seen:
            raise ValueError("output paths must be distinct from each other and the source")
        seen.add(resolved)

# The block the fix added: the canonical record key plus its documentation.
RECORD_KEY_BLOCK = """// semanticRecordKey 是「一道题」的身份，而不是「一段原文」的身份。
//
// 判定链路的**每一步**都已经用规范身份而不是原文：
//   - embedding 的 singleflight 键、rerank 记忆键：semanticModelQuestion
//   - 槽位与安全问句：semanticSafetyQuestion
//   - 命中后的目标一致性复核：topic / count / ordinal / maximum 四元组
//
// 唯独**存储身份**用的是原文加答案字节，于是同一道题的不同改写被存成互不相干
// 的多条记录，每条自带一份答案。后果是 top-1 / top-2 的 margin 门把它们当成
// 「两个不同的答案在竞争」——2026-10-29 的预热组里 2610 条重复请求有 1251 条
// 死在 low_margin，占全部重复未命中的 47.9%，而这些竞争者其实是同一道题。
//
// 这里让存储身份与判定身份对齐：同一道题只留一条记录。
//
// maximum（「控制在三条以内」）是**主张范围**，必须留在身份里：它与「要三个要点」
// 不是同一个主张，而目标一致性复核会把二者判为不匹配。若不区分，一条「以内」
// 记录会覆盖一条普通记录，把后来的普通请求全部打成 target_mismatch。
func semanticRecordKey(e semanticEntry) string {
\tkey := semanticModelQuestion(e.Question)
\tif summary, ok := semanticSummaryRequest(e.Question); ok && summary.maximum {
\t\tkey += "\\x00maximum"
\t}
\treturn key
}

"""

# Post-fix semantic id: canonical record key, answer bytes removed.
POST_FIX_ID = """func semanticID(e semanticEntry) string {
\th := sha256.New()
\t_, _ = h.Write([]byte(e.TenantScope + e.ModelScope + e.RevisionScope + e.KnowledgeScope + e.ConstraintScope + e.PromptScope + semanticRecordKey(e) + e.Evidence))
\tid := hex.EncodeToString(h.Sum(nil))"""

# Pre-fix semantic id: raw question plus the answer bytes.
PRE_FIX_ID = """func semanticID(e semanticEntry) string {
\th := sha256.New()
\t_, _ = h.Write([]byte(e.TenantScope + e.ModelScope + e.RevisionScope + e.KnowledgeScope + e.ConstraintScope + e.PromptScope + e.Question + e.Evidence))
\t_, _ = h.Write(e.Value)
\tid := hex.EncodeToString(h.Sum(nil))"""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def reconstruct(post: str) -> str:
    if RECORD_KEY_BLOCK not in post:
        raise SystemExit("record-key block not found: the fix is not applied, nothing to reverse")
    if POST_FIX_ID not in post:
        raise SystemExit("post-fix semanticID not found")
    text = post.replace(RECORD_KEY_BLOCK, "", 1)
    text = text.replace(POST_FIX_ID, PRE_FIX_ID, 1)
    return text


def unified_diff(post: str, pre: str) -> str:
    return "".join(difflib.unified_diff(
        post.splitlines(keepends=True),
        pre.splitlines(keepends=True),
        fromfile="internal/cache/semantic.go (post-fix)",
        tofile="internal/cache/semantic.go (pre-fix)",
    ))


def verify_binary(pre_text: str, expected: str, keep: str | None = None) -> int:
    """Install the reconstruction, rebuild, compare, restore."""
    original = TARGET.read_bytes()
    tmpdir = Path(tempfile.mkdtemp(prefix="l3-prefix-verify-"))
    try:
        TARGET.write_text(pre_text, encoding="utf-8", newline="")
        out = tmpdir / "gateway.exe"
        proc = subprocess.run(
            ["go", "build", "-C", str(WORKSPACE), "-o", str(out), "./cmd/gateway"],
            capture_output=True, text=True)
        if proc.returncode != 0:
            print(proc.stdout)
            print(proc.stderr, file=sys.stderr)
            print("BUILD FAILED")
            return 2
        got = sha256_bytes(out.read_bytes())
        print(f"rebuilt-from-reconstruction sha256 = {got}")
        print(f"recorded pre-fix binary  sha256 = {expected}")
        print(f"match = {got == expected}")
        if keep:
            Path(keep).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(out, keep)
            print(f"kept rebuilt binary at {keep}")
        return 0 if got == expected else 1
    finally:
        TARGET.write_bytes(original)
        restored = sha256_bytes(TARGET.read_bytes())
        print(f"workspace restored, semantic.go sha256 = {restored}")
        shutil.rmtree(tmpdir, ignore_errors=True)


def main() -> None:
    global WORKSPACE, TARGET
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", help="repository root; overrides MAAS_GATEWAY_PROJECT_ROOT")
    ap.add_argument("--out", help="write the reconstructed pre-fix source here")
    ap.add_argument("--expect-sha", help="expected sha256 of the reconstruction")
    ap.add_argument("--verify-binary", help="rebuild and compare against this binary sha256")
    ap.add_argument("--keep-binary", help="keep the rebuilt binary at this path")
    ap.add_argument("--diff-out", help="write the unified diff here")
    args = ap.parse_args()
    WORKSPACE = resolve_workspace(args.workspace)
    TARGET = WORKSPACE / "internal" / "cache" / "semantic.go"
    validate_outputs((args.out, args.diff_out, args.keep_binary), TARGET)

    post = TARGET.read_text(encoding="utf-8")
    pre = reconstruct(post)
    digest = sha256_bytes(pre.encode("utf-8"))
    print(f"post-fix sha256 = {sha256_bytes(TARGET.read_bytes())}")
    print(f"pre-fix  sha256 = {digest}")
    if args.expect_sha:
        ok = digest == args.expect_sha.lower()
        print(f"expect-sha match = {ok}")
        if not ok:
            raise SystemExit(1)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        with Path(args.out).open("x", encoding="utf-8", newline="") as handle:
            handle.write(pre)
        print(f"wrote {args.out}")
    diff = unified_diff(post, pre)
    if args.diff_out:
        Path(args.diff_out).parent.mkdir(parents=True, exist_ok=True)
        with Path(args.diff_out).open("x", encoding="utf-8", newline="") as handle:
            handle.write(diff)
        print(f"wrote {args.diff_out}")
    else:
        sys.stdout.write(diff)
    if args.verify_binary:
        raise SystemExit(verify_binary(pre, args.verify_binary.lower(), args.keep_binary))


if __name__ == "__main__":
    main()
