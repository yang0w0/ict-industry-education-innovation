"""Validate the frozen input files and bind local absolute overlay paths."""
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
cache = here.parent / "src" / "internal" / "cache"
hashes = json.loads((here / "source-sha256.json").read_text(encoding="utf-8"))
for name, expected in hashes.items():
    actual = hashlib.sha256((cache / name).read_bytes()).hexdigest()
    if actual != expected:
        raise SystemExit(f"{name}: frozen source hash mismatch")

ab_test = "semantic_vector_immediate_ab_test.go"
focused_test = "semantic_vector_immediate_test.go"
for overlay, names in {
    "overlay-frozen-test.json": [ab_test],
    "overlay.json": [*hashes, ab_test, focused_test],
}.items():
    replacements = {}
    for name in names:
        target = here / name
        if not target.is_file():
            raise SystemExit(f"{name}: missing overlay file")
        replacements[str(cache / name)] = str(target)
    (here / overlay).write_text(json.dumps({"Replace": replacements}, indent=2) + "\n", encoding="utf-8")
