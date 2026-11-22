#!/usr/bin/env bash
set -euo pipefail
base="$(cd -- "$(dirname -- "$0")" && pwd)"
model="$base/models/Qwen3.6-27B-GPTQ-Int4"
python="$base/.venv/bin/python"
state="$base/replicas"
if (( $# == 0 )); then set -- 0 1 2 3; fi
mkdir -p -- "$state"
exec 9>"$state/.launch.lock"
flock -n 9
test -s "$model/.verified-revision"
expected="$("$python" -c 'import json,sys; print(json.load(open(sys.argv[1]))["sha"])' "$base/hf-int4-manifest.json")"
test "$(cat "$model/.verified-revision")" = "$expected"

declare -a pending=()
declare -A requested=()
for gpu in "$@"; do
  [[ "$gpu" =~ ^[0-3]$ ]]
  if [[ -v requested[$gpu] ]]; then continue; fi
  requested[$gpu]=1
  port=$((8000 + gpu))
  if test -s "$state/$gpu.pid"; then
    pid="$(cat "$state/$gpu.pid")"
    if test -r "/proc/$pid/cmdline" && tr '\0' '\n' <"/proc/$pid/cmdline" | grep -Fx "$model" >/dev/null; then
      printf 'GPU %s port %s already started, PID %s\n' "$gpu" "$port" "$pid"
      continue
    fi
  fi
  "$python" - "$port" <<'PY'
import socket
import sys
port = int(sys.argv[1])
with socket.socket() as listener:
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        listener.bind(("127.0.0.1", port))
    except OSError as error:
        raise SystemExit(f"Cannot bind replica port {port}: {error}")
PY
  pending+=("$gpu")
done

for gpu in "${pending[@]}"; do
  port=$((8000 + gpu))
  log="$base/logs/serve-$port.log"
  if test -s "$log"; then
    mv -- "$log" "$log.$(date '+%Y%m%d-%H%M%S')"
  fi
  CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES="$gpu" PORT="$port" nohup "$base/serve.sh" \
    9>&- </dev/null >"$log" 2>&1 &
  pid=$!
  printf '%s\n' "$pid" >"$state/$gpu.pid"
  printf 'GPU %s port %s PID %s\n' "$gpu" "$port" "$pid"
done
