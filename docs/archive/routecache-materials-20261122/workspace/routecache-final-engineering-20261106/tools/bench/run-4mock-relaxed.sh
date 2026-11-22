#!/usr/bin/env bash
# 受控对照实验：证明 256 并发下「网关收益消失」是 mock 排队参数饱和所致，
# 而非机器性能不足。
#
# 变量：仅改 mock 的 max-queue-delay-ms（1500 → 6000）与 queue-slope-ms（40 → 10）
#   - 放宽上限：让排队延迟不再被硬顶截断，节点间差异得以保留
#   - 减小斜率：避免 256 并发下排队延迟直接冲到上限
# 其余一切不变（同 4 mock 两快两慢、同基线、同网关、同输入集、同并发）。
#
# 预期：
#   若原结论成立（饱和所致），则放宽后 256 并发下网关应重新出现明显优势；
#   若原结论错误（机器瓶颈所致），则放宽后基线与网关仍然持平。
set -uo pipefail

ROOT="/e/竞赛/routecache-final-engineering-20261106"
BIN="$ROOT/bin"
VENV="/e/竞赛/aiperf-mock-c200-60s-20261103-002925-0bb14c/venv"
AIPERF="$VENV/Scripts/aiperf.exe"
PY="$VENV/Scripts/python.exe"
OUT="/e/竞赛/aiperf-4mock-relaxed-$(date +%Y%m%d-%H%M%S)"

DURATION="${DURATION:-60}"
ROUNDS="${ROUNDS:-1}"
CONC="${CONC:-256}"
POOL=14400
MODEL="qwen2.5-14b-instruct"
KEY="sk-bench-local"

# 放宽后的排队参数
MAX_QUEUE_DELAY_MS="${MAX_QUEUE_DELAY_MS:-6000}"
QUEUE_SLOPE_MS="${QUEUE_SLOPE_MS:-10}"

MOCK_FAST_PORT=9101; MOCK_FAST2_PORT=9102
MOCK_SLOW_PORT=9103; MOCK_SLOW2_PORT=9104
GW_PORT=18090; BASE_PORT=18091

mkdir -p "$OUT"
echo "=== 产物目录: $OUT ==="
echo "=== 排队参数放宽: max-queue-delay=${MAX_QUEUE_DELAY_MS}ms slope=${QUEUE_SLOPE_MS}ms 并发=${CONC} ==="

start_mock() {
  local port=$1 node=$2 base=$3 tpot=$4
  "$BIN/mock-backend.exe" -addr "127.0.0.1:$port" -node-id "$node" \
    -model-name "$MODEL" -base-latency-ms "$base" -tpot-ms "$tpot" \
    -tokens-min 20 -tokens-max 80 \
    -queue-threshold 16 -queue-slope-ms "$QUEUE_SLOPE_MS" \
    -max-queue-delay-ms "$MAX_QUEUE_DELAY_MS" \
    -max-inflight 512 -prefix-cache-capacity 64 \
    > "$OUT/mock-$node.log" 2>&1 &
}
start_mock $MOCK_FAST_PORT  mock-fast-1 120 8
start_mock $MOCK_FAST2_PORT mock-fast-2 120 8
start_mock $MOCK_SLOW_PORT  mock-slow-1 260 14
start_mock $MOCK_SLOW2_PORT mock-slow-2 260 14

"$BIN/baseline.exe" -addr "127.0.0.1:$BASE_PORT" \
  -backends "http://127.0.0.1:$MOCK_FAST_PORT,http://127.0.0.1:$MOCK_FAST2_PORT,http://127.0.0.1:$MOCK_SLOW_PORT,http://127.0.0.1:$MOCK_SLOW2_PORT" \
  > "$OUT/baseline.log" 2>&1 &

cd "$ROOT"
"$BIN/gateway.exe" -config config/config.bench-4mock.yaml > "$OUT/gateway.log" 2>&1 &

cleanup() {
  for p in $MOCK_FAST_PORT $MOCK_FAST2_PORT $MOCK_SLOW_PORT $MOCK_SLOW2_PORT $GW_PORT $BASE_PORT; do
    pid=$(netstat -ano 2>/dev/null | grep -E "127.0.0.1:$p .*LISTENING" | awk '{print $NF}' | head -1)
    [ -n "$pid" ] && taskkill //PID $pid //F > /dev/null 2>&1
  done
}
trap cleanup EXIT
sleep 5

for p in $MOCK_FAST_PORT $MOCK_FAST2_PORT $MOCK_SLOW_PORT $MOCK_SLOW2_PORT; do
  for i in $(seq 1 20); do curl -sf "http://127.0.0.1:$p/health" >/dev/null 2>&1 && break; sleep 0.5; done
  curl -sf "http://127.0.0.1:$p/health" >/dev/null 2>&1 || { echo "FATAL: mock :$p 未就绪"; exit 1; }
done
for i in $(seq 1 40); do curl -sf "http://127.0.0.1:$GW_PORT/healthz" >/dev/null 2>&1 && break; sleep 0.5; done
curl -sf "http://127.0.0.1:$GW_PORT/healthz" >/dev/null 2>&1 || { echo "FATAL: 网关未就绪"; exit 1; }
echo "环境就绪"

INPUTS="$OUT/inputs.jsonl"
"$PY" - "$INPUTS" "$POOL" <<'PYEOF'
import json, sys
with open(sys.argv[1], "w", encoding="utf-8") as f:
    for i in range(int(sys.argv[2])):
        f.write(json.dumps({"text": f"Sample {i:05d}. Explain briefly how an inference gateway handles cache lookup, queueing, and streamed output."}, ensure_ascii=False) + "\n")
PYEOF

get_completed() {
  curl -sf "http://127.0.0.1:$1/metrics" 2>/dev/null | grep -oP 'mock:requests_completed_total\{node="[^"]+"\}\s+\K[0-9]+' | head -1
}

run_face() {
  local face=$1 url=$2 key=$3 tag="$4"
  local art="$OUT/$tag"; mkdir -p "$art"
  local c1 c2 c3 c4
  c1=$(get_completed $MOCK_FAST_PORT); c2=$(get_completed $MOCK_FAST2_PORT)
  c3=$(get_completed $MOCK_SLOW_PORT);  c4=$(get_completed $MOCK_SLOW2_PORT)
  c1=${c1:-0}; c2=${c2:-0}; c3=${c3:-0}; c4=${c4:-0}

  local args=(profile --model "$MODEL" --url "$url" --endpoint-type chat --streaming)
  [ -n "$key" ] && args+=(--api-key "$key")
  args+=(--concurrency "$CONC" --benchmark-duration "$DURATION" --benchmark-grace-period 60
         --request-timeout-seconds 120 --wait-for-model-timeout 0
         --input-file "$INPUTS" --custom-dataset-type random_pool --conversation-num "$POOL"
         --tokenizer builtin --use-server-token-count --use-legacy-max-tokens
         --extra-inputs max_tokens:128 --extra-inputs temperature:0
         --random-seed 20261120 --export-level raw --artifact-dir "$art")
  echo "--- [$tag] ---"
  "$AIPERF" "${args[@]}" > "$art/console.log" 2>&1

  local e1 e2 e3 e4
  e1=$(get_completed $MOCK_FAST_PORT); e2=$(get_completed $MOCK_FAST2_PORT)
  e3=$(get_completed $MOCK_SLOW_PORT);  e4=$(get_completed $MOCK_SLOW2_PORT)
  printf '{"fast1":%s,"fast2":%s,"slow1":%s,"slow2":%s}' \
    "$((e1-c1))" "$((e2-c2))" "$((e3-c3))" "$((e4-c4))" > "$OUT/${tag}.dist.json"
}

for r in $(seq 1 $ROUNDS); do
  run_face "baseline" "http://127.0.0.1:$BASE_PORT" "" "baseline_c${CONC}_relaxed_r${r}"
  sleep 8
  run_face "gateway" "http://127.0.0.1:$GW_PORT" "$KEY" "gateway_c${CONC}_relaxed_r${r}"
  sleep 8
done

echo "=== 完成: $OUT ==="
echo "OUTDIR=$OUT"
