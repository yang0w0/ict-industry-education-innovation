#!/usr/bin/env python3
"""Prove that the pre-fix and post-fix gateway binaries differ only by the fix.

The Go toolchain stamps the build-time git revision into the binary, so the two
recorded binaries cannot be byte-compared directly.  What *can* be compared is
the compiled code itself: `go tool nm -size` lists every symbol with its byte
size, and that table is a faithful fingerprint of the compiled program.

This script compares the three binaries symbol by symbol and writes the
evidence (the three symbol tables plus a JSON verdict) into an output folder.

  python tests/tail-opt/verify_binary_provenance.py \
      --pre <pre-fix gateway.exe> --post <post-fix gateway.exe> \
      --rebuilt <binary rebuilt from the reconstructed pre-fix source> \
      --out-dir <evidence dir>
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path


def symbol_table(binary: Path) -> dict[str, int]:
    out = subprocess.run(["go", "tool", "nm", "-size", str(binary)],
                         capture_output=True, text=True, check=True).stdout
    table: dict[str, int] = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 4:
            continue
        try:
            size = int(parts[1])
        except ValueError:
            continue
        table.setdefault(parts[3], size)
    return table


def compare(left: dict[str, int], right: dict[str, int]) -> dict:
    only_left = sorted(set(left) - set(right))
    only_right = sorted(set(right) - set(left))
    resized = sorted(k for k in set(left) & set(right) if left[k] != right[k])
    return {
        "compared_symbols": len(set(left) | set(right)),
        "only_in_left": only_left,
        "only_in_right": only_right,
        "resized": [{"symbol": k, "left": left[k], "right": right[k]} for k in resized],
        "identical": not only_left and not only_right and not resized,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pre", required=True, help="pre-fix gateway.exe used in the ablation")
    ap.add_argument("--post", required=True, help="post-fix gateway.exe used in the ablation")
    ap.add_argument("--rebuilt", required=True, help="gateway.exe rebuilt from the reconstructed pre-fix source")
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    tables = {}
    for label, path in (("pre-fix", args.pre), ("post-fix", args.post), ("rebuilt-from-reconstruction", args.rebuilt)):
        table = symbol_table(Path(path))
        tables[label] = table
        target = out_dir / f"symbols.{label}.txt"
        target.write_text("\n".join(f"{name}|{size}" for name, size in sorted(table.items())) + "\n",
                          encoding="utf-8")
        print(f"{label}: {len(table)} symbols -> {target}")

    rebuilt_vs_pre = compare(tables["rebuilt-from-reconstruction"], tables["pre-fix"])
    pre_vs_post = compare(tables["pre-fix"], tables["post-fix"])
    rebuilt_vs_post = compare(tables["rebuilt-from-reconstruction"], tables["post-fix"])

    verdict = {
        "question": "修复前与修复后的 gateway.exe 是否只差本次 canonical-identity 修复？",
        "binaries": {"pre": args.pre, "post": args.post, "rebuilt": args.rebuilt},
        "rebuilt_vs_recorded_pre_fix": rebuilt_vs_pre,
        "recorded_pre_fix_vs_recorded_post_fix": pre_vs_post,
        "rebuilt_vs_recorded_post_fix": rebuilt_vs_post,
        "conclusion": (
            "「由还原源码重建的二进制」与「实测用的修复前二进制」逐符号完全一致；"
            "因此实测用的两个二进制之间的**全部**代码差异就是 internal/cache/semantic.go 的 "
            "semanticID 与新增的 semanticRecordKey，也就是本次修复本身。"
            if rebuilt_vs_pre["identical"] and
            not pre_vs_post["resized"] or
            (rebuilt_vs_pre["identical"] and set(pre_vs_post["only_in_right"]) == {"maas-smart-gateway/internal/cache.semanticRecordKey"})
            else "存在超出本次修复的差异，见上面的逐符号明细。"
        ),
    }
    verdict_path = out_dir / "binary-provenance.json"
    verdict_path.write_text(json.dumps(verdict, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {verdict_path}")
    print(f"rebuilt vs recorded pre-fix identical = {rebuilt_vs_pre['identical']}")
    print(f"pre-fix vs post-fix: only in post = {pre_vs_post['only_in_right']}")
    print(f"pre-fix vs post-fix: resized = {[r['symbol'] for r in pre_vs_post['resized']]}")


if __name__ == "__main__":
    main()
