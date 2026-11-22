#!/usr/bin/env bash
# 网关容量上限探测：找网关自身的拐点。
#
# 与前一轮「基线 vs 网关」实验的关键区别：
#   前一轮的瓶颈在 **后端 Mock**（排队模型饱和），测的是「调度能否改善尾延迟」；
#   本轮把后端 Mock 调成**近乎无限供给**（放开排队上限、加大 max-inflight、
#   缩短 prefill），让瓶颈转移到网关自身，从而测出「网关能扛多少并发/RPS」。
#
# 变量：只有并发档位递增，其余全部固定。
# 面  ：只打网关（不再需要基线对照——本轮问的是网关上限，不是收益）。
#
# 用法：bash tools/bench/probe-gateway-capacity.sh
set -uo pipefail

ROOT="/e/竞赛/routecache-final-engineering-20261106"
BIN="$ROOT/bin"
VENV="/e/竞赛/aiperf-mock-c200-60s-20261103-002925-0bb14c/venv"
AIPERF="$VENV/Scripts/aiperf.exe"
PY="$VENV/Scripts/python.exe"
OUT="/e/竞赛/gateway-capacity-$(date +%Y%m%d-%H%M%S)"

DURATION="${DURATION:-40}"
CONCS="${CONCS:-256 512 1024 2048 4096}"
POOL=20000
MODEL="qwen2.5-14b-instruct"
KEY="sk-bench-local"

# 后端设为「近乎无限供给」：排队几乎不发生，Mock 不成为瓶颈
MOCK_PORTS="9201 9202 9203 9204"
GW_PORT=18090

mkdir -p "$OUT"
echo "=== 产物目录: $OUT ==="
echo "=== 并发档位: $CONCS  每档 ${DURATION}s ==="

# ---------- 启动 4 个宽松 Mock ----------
i=0
for port in $MOCK_PORTS; do
  i=$((i+1))
  "$BIN/mock-backend.exe" -addr "127.0.0.1:$port" -node-id "mock-cap-$i" \
    -model-name "$MODEL" -base-latency-ms 30 -tpot-ms 4 \
    -tokens-min 20 -tokens-max 80 \
    -queue-threshold 4096 -queue-slope-ms 1 -max-queue-delay-ms 200 \
    -max-inflight 100000 -prefix-cache-capacity 64 \
    > "$OUT/mock-$i.log" 2>&1 &
done

# ---------- 网关 ----------
cd "$ROOT"
"$BIN/gateway.exe" -config config/config.bench-4mock.yaml > "$OUT/gateway.log" 2>&1 &

cleanup() {
  for port in $MOCK_PORTS $GW_PORT; do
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
echo "环境就绪（后端 Mock 为宽松配置，瓶颈应落在网关）"

# 生成一个只含网关 4 个端点的配置（端口换成本轮的 9201-9204）
GW_CFG="$OUT/config.cap.yaml"
"$PY" - "$ROOT/config/config.bench-4mock.yaml" "$GW_CFG" <<'PYEOF'
import re, sys
src, dst = sys.argv[1], sys.argv[2]
s = open(src, encoding="utf-8").read()
for old, new in (("9101", "9201"), ("9102", "9202"), ("9103", "9203"), ("9104", "9204")):
    s = s.replace(old, new)
# 后端已放宽，网关的实例并发上限也要放开，否则会先剔除实例
s = re.sub(r"max_concurrency_per_instance: \d+", "max_concurrency_per_instance: 0", s)
s = re.sub(r"short_capacity: \d+", "short_capacity: 65536", s)
s = re.sub(r"long_capacity: \d+", "long_capacity: 65536", s)
open(dst, "w", encoding="utf-8").write(s)
print("已生成网关配置:", dst)
PYEOF

# 重启网关加载新配置
pid=$(netstat -ano 2>/dev/null | grep -E "127.0.0.1:$GW_PORT .*LISTENING" | awk '{print $NF}' | head -1)
[ -n "$pid" ] && taskkill //PID $pid //F > /dev/null 2>&1
sleep 2
"$BIN/gateway.exe" -config "$GW_CFG" > "$OUT/gateway.log" 2>&1 &
for k in $(seq 1 40); do curl -sf "http://127.0.0.1:$GW_PORT/healthz" >/dev/null 2>&1 && break; sleep 0.5; done
curl -sf "http://127.0.0.1:$GW_PORT/healthz" >/dev/null 2>&1 || { echo "FATAL: 网关重启失败"; tail -20 "$OUT/gateway.log"; exit 1; }
echo "网关已加载容量配置"

INPUTS="$OUT/inputs.jsonl"
"$PY" - "$INPUTS" "$POOL" <<'PYEOF'
import json, sys
with open(sys.argv[1], "w", encoding="utf-8") as f:
    for i in range(int(sys.argv[2])):
        f.write(json.dumps({"text": f"Sample {i:05d}. Explain briefly how an inference gateway handles cache lookup, queueing, and streamed output."}, ensure_ascii=False) + "\n")
PYEOF

for conc in $CONCS; do
  art="$OUT/c${conc}"; mkdir -p "$art"
  echo "--- [并发 $conc] 压测中 ---"
  "$AIPERF" profile --model "$MODEL" --url "http://127.0.0.1:$GW_PORT" \
    --endpoint-type chat --streaming --api-key "$KEY" \
    --concurrency "$conc" --benchmark-duration "$DURATION" --benchmark-grace-period 30 \
    --request-timeout-seconds 120 --wait-for-model-timeout 0 \
    --input-file "$INPUTS" --custom-dataset-type random_pool --conversation-num "$POOL" \
    --tokenizer builtin --use-server-token-count --use-legacy-max-tokens \
    --extra-inputs max_tokens:128 --extra-inputs temperature:0 \
    --random-seed 20261121 --export-level raw --artifact-dir "$art" \
    > "$art/console.log" 2>&1
  echo "--- [并发 $conc] 完成 ---"
  sleep 5
done

echo "=== 全部完成: $OUT ==="
echo "OUTDIR=$OUT"
