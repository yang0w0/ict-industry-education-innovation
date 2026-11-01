#!/usr/bin/env python3
"""ONE-SHOT SOURCE PATCHER — already applied to internal/cache/semantic.go.

It records the exact transformation that introduced the canonical record
identity so the change can be reviewed and re-derived. Do NOT re-run it: the
anchors it looks for are gone, and it exits without writing when they are
missing. The current source of truth is internal/cache/semantic.go itself
(`semanticRecordKey` / `semanticID`).
"""
from __future__ import annotations

import argparse
import io
import os
from pathlib import Path


def resolve_target(path=None, workspace=None) -> Path:
    if path is None:
        root = Path(workspace if workspace is not None else
                    os.environ.get("MAAS_GATEWAY_PROJECT_ROOT", Path(__file__).resolve().parents[2]))
        if not root.is_absolute() or not root.is_dir():
            raise ValueError("workspace must be an existing absolute directory")
        path = root / "internal" / "cache" / "semantic.go"
    target = Path(path)
    if not target.is_absolute() or not target.is_file():
        raise ValueError("source path must be an existing absolute file")
    return target.resolve()

RECORD_KEY = '''// semanticRecordKey 是「一道题」的身份，而不是「一段原文」的身份。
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

func semanticID(e semanticEntry) string {'''

OLD_ID = '''func semanticID(e semanticEntry) string {'''

OLD_MARGIN = '''// semanticMargin is top-1 minus the best candidate carrying a *different*
// answer.  Overlapping chunks of one Context Profile share a byte-identical
// answer, so treating them as competitors would make the margin gate fire on a
// single knowledge item.  With no competing answer the margin is the top-1
// score itself.
func semanticMargin(candidates []semanticCandidate) float64 {
\tif len(candidates) == 0 {
\t\treturn 0
\t}
\tbest := candidates[0].score
\tfor _, c := range candidates[1:] {
\t\tif !bytes.Equal(c.entry.Value, candidates[0].entry.Value) {
\t\t\treturn best - c.score
\t\t}
\t}
\treturn best
}'''

NEW_MARGIN = '''// semanticMargin is top-1 minus the best candidate carrying a *different*
// answer.  Overlapping chunks of one Context Profile share a byte-identical
// answer, so treating them as competitors would make the margin gate fire on a
// single knowledge item.  With no competing answer the margin is the top-1
// score itself.
//
// 「不同的答案」按**记录身份**判定，而不是按答案字节判定。同一道题被回源两次会
// 得到两份字节不同的答案，但它们回答的是同一道题，把它们当成竞争者会让 margin
// 门在正确答案上开火（实测：2026-10-29 预热组 1251 条重复请求死于 low_margin）。
// 存储身份已经是规范身份（semanticRecordKey），所以这里用同一条口径：身份不同
// 才是竞争者。
func semanticMargin(candidates []semanticCandidate) float64 {
\tif len(candidates) == 0 {
\t\treturn 0
\t}
\tbest := candidates[0].score
\ttopKey := semanticRecordKey(candidates[0].entry)
\tfor _, c := range candidates[1:] {
\t\tif bytes.Equal(c.entry.Value, candidates[0].entry.Value) {
\t\t\tcontinue
\t\t}
\t\tif semanticRecordKey(c.entry) == topKey {
\t\t\tcontinue
\t\t}
\t\treturn best - c.score
\t}
\treturn best
}'''


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("path", nargs="?", help="explicit absolute source file")
    ap.add_argument("--workspace", help="repository root; overrides MAAS_GATEWAY_PROJECT_ROOT")
    args = ap.parse_args()
    PATH = resolve_target(args.path, args.workspace)
    text = io.open(PATH, encoding="utf-8", newline="").read()
    if OLD_MARGIN not in text:
        raise SystemExit("margin anchor missing")
    if OLD_ID not in text:
        raise SystemExit("id anchor missing")
    text = text.replace(OLD_ID, RECORD_KEY, 1)
    text = text.replace(OLD_MARGIN, NEW_MARGIN, 1)
    io.open(PATH, "w", encoding="utf-8", newline="").write(text)
    print("semantic.go updated")


if __name__ == "__main__":
    main()
