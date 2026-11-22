#!/usr/bin/env bash
# 决定性对照：网关 vs 直连后端，验证 300 RPS 这个天花板到底属于谁。
#
# 上一轮网关容量探测发现：并发 256→4096，RPS 恒定在 ~299，而 TTFT 随并发线性增长。
# 两种可能：
#   (A) 300 RPS 是**网关自身**的吞吐上限 → 网关是瓶颈
#   (B) 300 RPS 是**后端 Mock 或压测客户端**的上限 → 网关无辜
#
# 本对照只改一个变量：把 aiperf 的目标从「网关」换成「直连单个 Mock」。
# 若直连同样是 ~300 RPS，则 (A) 被证伪；若直连远高于 300，则 (A) 成立。
#
# 同时做第三面：直连基线转发器（4 mock 轮询，不过网关），作为「有转发无调度」的参照。
#
# 用法：bash tools/bench/probe-ceiling-attribution.sh
set -uo pipefail

ROOT="/e/竞赛/routecache-final-engineering-20261106"
BIN="$ROOT/bin"
VENV="/e/竞赛/aiperf-mock-c200-60s-20261103-002925-0bb14c/venv"
AIPERF="$VENV/Scripts/aiperf.exe"
PY="$VENV/Scripts/python.exe"
OUT="/e/竞赛/gateway-ceiling-$(date +%Y%m%d-%H%M%S)"

DURATION="${DURATION:-40}"
CONC="${CONC:-512}"
POOL=20000
MODEL="qwen2.5-14b-instruct"
KEY="sk-bench-local"

MOCK_PORTS="9301 9302 9303 9304"
GW_PORT=18090
BASE_PORT=18091

mkdir -p "$OUT"
echo "=== 产物目录: $OUT ===  并发=$CONC 每档 ${DURATION}s ==="

i=0
for port in $MOCK_PORTS; do
  i=$((i+1))
  "$BIN/mock-backend.exe" -addr "127.0.0.1:$port" -node-id "mock-dir-$i" \
    -model-name "$MODEL" -base-latency-ms 30 -tpot-ms 4 \
    -tokens-min 20 -tokens-max 80 \
    -queue-threshold 4096 -queue-slope-ms 1 -max-queue-delay-ms 200 \
    -max-inflight 100000 -prefix-cache-capacity 64 \
    > "$OUT/mock-$i.log" 2>&1 &
done

"$BIN/baseline.exe" -addr "127.0.0.1:$BASE_PORT" \
  -backends "http://127.0.0.1:9301,http://127.0.0.1:9302,http://127.0.0.1:9303,http://127.0.0.1:9304" \
  > "$OUT/baseline.log" 2>&1 &

cd "$ROOT"
GW_CFG="$OUT/config.cap.yaml"
"$PY" - "$ROOT/config/config.bench-4mock.yaml" "$GW_CFG" <<'PYEOF'
import re, sys
src, dst = sys.argv[1], sys.argv[2]
s = open(src, encoding="utf-8").read()
for old, new in (("9101","9301"),("9102","9302"),("9103","9303"),("9104","9304")):
    s = s.replace(old, new)
s = re.sub(r"max_concurrency_per_instance: \d+", "max_concurrency_per_instance: 0", s)
s = re.sub(r"short_capacity: \d+", "short_capacity: 65536", s)
s = re.sub(r"long_capacity: \d+", "long_capacity: 65536", s)
open(dst, "w", encoding="utf-8").write(s)
PYEOF
"$BIN/gateway.exe" -config "$GW_CFG" > "$OUT/gateway.log" 2>&1 &

cleanup() {
  for port in $MOCK_PORTS $GW_PORT $BASE_PORT; do
    pid=$(netstat -ano 2>/dev/null | grep -E "127.0.0.1:$port .*LISTENING" | awk '{print $NF}' | head -1)
    [ -n "$pid" ] && taskkill //PID $pid //F > /dev/null 2>&1
  done
}
trap cleanup EXIT
sleep 5

for port in $MOCK_PORTS; do
  for k in $(seq 1 20); do curl -sf "http://127.0.0.1:$port/health" >/dev/null 2>&1 && break; sleep 0.5; done
  curl -sf "http://127.0.0.1:$port/health" >/dev/null 2>&1 || { echo "FATAL: mock :$port 未就绪"; exit 1; }
done
for k in $(seq 1 40); do curl -sf "http://127.0.0.1:$GW_PORT/healthz" >/dev/null 2>&1 && break; sleep 0.5; done
curl -sf "http://127.0.0.1:$GW_PORT/healthz" >/dev/null 2>&1 || { echo "FATAL: 网关未就绪"; exit 1; }
echo "环境就绪"

INPUTS="$OUT/inputs.jsonl"
"$PY" - "$INPUTS" "$POOL" <<'PYEOF'
import json, sys
with open(sys.argv[1], "w", encoding="utf-8") as f:
    for i in range(int(sys.argv[2])):
        f.write(json.dumps({"text": f"Sample {i:05d}. Explain briefly how an inference gateway handles cache lookup, queueing, and streamed output."}, ensure_ascii=False) + "\n")
PYEOF

run() {
  local tag=$1 url=$2 key=$3
  local art="$OUT/$tag"; mkdir -p "$art"
  echo "--- [$tag] ---"
  local args=(profile --model "$MODEL" --url "$url" --endpoint-type chat --streaming)
  [ -n "$key" ] && args+=(--api-key "$key")
  args+=(--concurrency "$CONC" --benchmark-duration "$DURATION" --benchmark-grace-period 30
         --request-timeout-seconds 120 --wait-for-model-timeout 0
         --input-file "$INPUTS" --custom-dataset-type random_pool --conversation-num "$POOL"
         --tokenizer builtin --use-server-token-count --use-legacy-max-tokens
         --extra-inputs max_tokens:128 --extra-inputs temperature:0
         --random-seed 20261122 --export-level raw --artifact-dir "$art")
  "$AIPERF" "${args[@]}" > "$art/console.log" 2>&1
  sleep 5
}

# 三面对照，同一并发、同一输入集、同一后端
run "direct_single_mock" "http://127.0.0.1:9301" ""     # ① 直连单个 mock（无网关无转发）
run "baseline_rr"       "http://127.0.0.1:$BASE_PORT" "" # ② 4 mock 轮询转发（无网关调度）
run "gateway"           "http://127.0.0.1:$GW_PORT" "$KEY" # ③ 经过网关（动态路由）

echo "=== 完成: $OUT ==="
echo "OUTDIR=$OUT"
