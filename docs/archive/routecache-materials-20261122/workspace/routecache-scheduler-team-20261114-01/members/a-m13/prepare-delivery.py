"""Read-only source checks and local delivery export; never invokes Go or HTTP."""

from __future__ import annotations

import difflib
import hashlib
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent
MODULE = "services/mock-backend/shared-gpu/"
FILES = [
    MODULE + "engine.go",
    MODULE + "main.go",
    MODULE + "http.go",
    MODULE + "diagnostic.go",
    MODULE + "diagnostic_test.go",
    MODULE + "README.md",
    "docs/interfaces/mock-backend.md",
]


def read(rel: str, before: bool = False) -> str:
    return (ROOT / ("preimage" if before else "source") / rel).read_text(encoding="utf-8")


def go_delimiters(text: str) -> None:
    """Lexical delimiter check only; this is not a Go parser/type checker."""
    stack = []
    i = 0
    pairs = {"(": ")", "[": "]", "{": "}"}
    while i < len(text):
        if text.startswith("//", i):
            end = text.find("\n", i)
            i = len(text) if end < 0 else end + 1
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            assert end >= 0, "unterminated block comment"
            i = end + 2
            continue
        ch = text[i]
        if ch in "\"'`":
            quote = ch
            i += 1
            while i < len(text) and text[i] != quote:
                if quote != "`" and text[i] == "\\":
                    i += 1
                i += 1
            assert i < len(text), "unterminated literal"
        elif ch in pairs:
            stack.append(pairs[ch])
        elif ch in pairs.values():
            assert stack and stack.pop() == ch, "unbalanced delimiter"
        i += 1
    assert not stack, "unclosed delimiter"


checks = []
for rel in FILES:
    text = read(rel)
    assert not (ROOT / "source" / rel).read_bytes().startswith(b"\xef\xbb\xbf"), rel
    if rel.endswith(".go"):
        go_delimiters(text)
    assert not re.search(r"[A-Za-z]:[\\/]", text), "machine path in " + rel
checks.append("UTF-8/no BOM, Go lexical delimiters, and no machine paths in seven changed source/doc files")

engine = read(MODULE + "engine.go")
expected_engine = read(MODULE + "engine.go", True).replace(
    "\tdroppedLogs int64\n",
    "\tdroppedLogs int64\n\t// Set before Start/handler publication; never changed while serving.\n\tdiagnosticTimings bool\n",
    1,
)
assert engine == expected_engine, "scheduler implementation changed"
checks.append("engine.go differs only by the startup-frozen diagnostic flag; all existing scheduling, waits, timestamps and counters unchanged")

main = read(MODULE + "main.go")
assert 'flag.Bool("diagnostic-timings", false,' in main
assert main.index("c.diagnosticTimings = *diagnosticTimings") < main.index("c.Start(ctx)")
diagnostic = read(MODULE + "diagnostic.go")
assert not re.search(r"\b(?:Now|Wait|Sleep)\(", diagnostic)
assert diagnostic.index("c.mu.Unlock()") < diagnostic.index("return &mockDiagnostic")
assert "generated != output" in diagnostic and "!end.After(begin)" in diagnostic
assert 'OutputWorkUnits: generated' in diagnostic
checks.append("default-false flag is frozen before Start; diagnostics use existing timestamps and actual generated units, with serialization outside the scalar snapshot lock")

tests = re.findall(r"^func (TestDiagnostic\w+)\(", read(MODULE + "diagnostic_test.go"), re.M)
assert len(tests) == 8, tests
assert "[]int{1, 128}" in read(MODULE + "diagnostic_test.go")
checks.append("eight targeted Go test drafts present; NOT executed")

changes = []
patches = []
for rel in FILES:
    before_path = ROOT / "preimage" / rel
    after_path = ROOT / "source" / rel
    before = before_path.read_bytes() if before_path.exists() else b""
    after = after_path.read_bytes()
    assert before != after, "unchanged file listed: " + rel
    changes.append({
        "path": rel,
        "action": "modified" if before_path.exists() else "added",
        "before_sha256": hashlib.sha256(before).hexdigest() if before_path.exists() else None,
        "after_sha256": hashlib.sha256(after).hexdigest(),
        "before_bytes": len(before) if before_path.exists() else None,
        "after_bytes": len(after),
    })
    patches.append("diff --git a/" + rel + " b/" + rel + "\n")
    if not before_path.exists():
        patches.append("new file mode 100644\n")
    patches.extend(difflib.unified_diff(
        before.decode("utf-8").splitlines(keepends=True),
        after.decode("utf-8").splitlines(keepends=True),
        fromfile="a/" + rel if before_path.exists() else "/dev/null",
        tofile="b/" + rel,
    ))

patch = "".join(patches).encode("utf-8")
(ROOT / "delivery.patch").write_bytes(patch)
(ROOT / "CHANGES.json").write_text(json.dumps({
    "schema": "private-module-delivery-v1",
    "member": "A-M13",
    "source_root": "source",
    "preimage_root": "preimage",
    "files": changes,
    "patch": "delivery.patch",
    "patch_sha256": hashlib.sha256(patch).hexdigest(),
}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
(ROOT / "offline-check.json").write_text(json.dumps({
    "status": "PASS_TEXT_ONLY_NOT_GO_VALIDATION",
    "checks": checks,
    "test_drafts": tests,
    "go_gofmt_build_test_race": "NOT_RUN_CONTROLLER_TICKET_REQUIRED",
    "services_http_pprof_load": "NOT_RUN",
    "runtime_correctness": "UNKNOWN",
    "diagnostic_overhead": "UNKNOWN_PENDING_QUALIFICATION",
}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": "PASS_TEXT_ONLY_NOT_GO_VALIDATION", "changed_files": len(changes), "test_drafts": len(tests), "patch_sha256": hashlib.sha256(patch).hexdigest()}))
