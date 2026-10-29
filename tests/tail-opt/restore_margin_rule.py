#!/usr/bin/env python3
"""ONE-SHOT SOURCE PATCHER — already applied to internal/cache/semantic.go.

It records the decision to keep the original margin rule (different answers
compete) and to remove the duplicate records at the storage end instead. Do
NOT re-run it: the anchors it looks for are gone, and it exits without writing
when they are missing.
"""
from __future__ import annotations

import io
from pathlib import Path

PATH = Path(r"E:\竞赛\ict-industry-education-innovation-develop\internal\cache\semantic.go")

NEW = '''// semanticMargin is top-1 minus the best candidate carrying a *different*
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

OLD = '''// semanticMargin is top-1 minus the best candidate carrying a *different*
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


def main() -> None:
    text = io.open(PATH, encoding="utf-8", newline="").read()
    if NEW not in text:
        raise SystemExit("new margin block not found")
    text = text.replace(NEW, OLD, 1)
    io.open(PATH, "w", encoding="utf-8", newline="").write(text)
    print("margin rule restored")


if __name__ == "__main__":
    main()
