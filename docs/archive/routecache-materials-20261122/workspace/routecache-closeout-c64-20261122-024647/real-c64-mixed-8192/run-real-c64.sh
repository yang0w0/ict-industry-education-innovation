#!/usr/bin/env bash
set -euo pipefail
if [ "$#" -lt 2 ] || [ "$#" -gt 3 ]; then
  printf 'Usage: bash %s /path/to/previous-c64-assets /path/to/llama-server [cuda|cpu]\n' "$0" >&2
  exit 2
fi
bundle="$(cd "$(dirname "$0")" && pwd -P)"
assets="$(realpath -e "$1")"
reranker="$(realpath -e "$2")"
device="${3:-cuda}"
case "$device" in cuda|cpu) ;; *) exit 2 ;; esac
test -x "$reranker"
test -x "$assets/embedding-venv/bin/python"
for name in plan.json requests.jsonl labels.jsonl warmup.jsonl server-stage runtime; do
  test -e "$assets/$name"
done
(
  cd "$bundle"
  sha256sum --strict --check manifest.sha256
)
run="$(mktemp -d "$assets/closeout-c64.XXXXXX")"
printf 'Report directory: %s\n' "$run"
for name in requests.jsonl labels.jsonl warmup.jsonl server-stage runtime embedding-venv; do
  ln -s "$assets/$name" "$run/$name"
done
for name in gateway-linux-amd64 config.blueprint.yaml embedding_server.py build.json run_server_c64.py analyze_real_c64.py; do
  cp "$bundle/$name" "$run/$name"
done
chmod +x "$run/gateway-linux-amd64"
cd "$run"
embedding-venv/bin/python - "$assets/plan.json" <<'PY'
import json
from pathlib import Path
import sys
import yaml

plan = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
profile = yaml.safe_load(Path("config.blueprint.yaml").read_text(encoding="utf-8"))
plan["gateway"]["semantic_online_budget_ms"] = profile["cache"]["l3"]["query_budget_ms"]
Path("plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
PY
embedding-venv/bin/python -B -u run_server_c64.py --reranker "$reranker" --reranker-device "$device" 2>&1 | tee campaign.log
embedding-venv/bin/python -B analyze_real_c64.py 2>&1 | tee analysis.log
