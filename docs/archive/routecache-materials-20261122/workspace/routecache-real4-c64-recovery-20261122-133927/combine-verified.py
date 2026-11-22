"""Collect the per-arm, reconciled request audit into a single table."""
import csv
import json
from pathlib import Path

root = Path(__file__).resolve().parent
directories = sorted(p for p in root.iterdir() if p.is_dir() and (p / "archive-sha256.json").is_file()
                     and (p / "result.json").is_file() and (p / "requests-verified.csv").is_file())
if not directories:
    (root / "requests-verified.csv").write_text("arm,session_id,http_status,sse_complete\n", encoding="utf8")
    raise SystemExit("No arm reached native evidence reconciliation")
total = 0
with (root / "requests-verified.csv").open("w", newline="", encoding="utf-8-sig") as file:
    out = None
    for arm in directories:
        audit = json.loads((arm/"result.json").read_text(encoding="utf8"))
        n = 0
        with (arm/"requests-verified.csv").open(encoding="utf8", newline="") as handle:
            reader = csv.DictReader(handle)
            if out is None:
                out = csv.DictWriter(file, fieldnames=["arm",*reader.fieldnames])
                out.writeheader()
            for row in reader:
                out.writerow({"arm":arm.name,**row})
                n += 1
        if n != audit["counts"]["records"]:
            raise RuntimeError(f"{arm.name}: {n} audited rows")
        total += n
print(f"{len(directories)} measured arms, {total} reconciled requests")
