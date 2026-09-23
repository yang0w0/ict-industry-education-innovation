#!/usr/bin/env bash
# 一键启动：Mock 后端 ×2 + 网关（Linux / macOS 版本）
#
# 用法：
#   bash deploy/start.sh
#   GATEWAY_PORT=8080 bash deploy/start.sh
#
# 按 Ctrl+C 停止全部进程。
#
# 跨设备规则：仓库内路径相对项目根解析；不得写入本机盘符或个人目录。
# 仓库根目录只从 MAAS_GATEWAY_PROJECT_ROOT（绝对路径）或脚本自身位置推导。

set -euo pipefail

if [ -n "${MAAS_GATEWAY_PROJECT_ROOT:-}" ]; then
  case "$MAAS_GATEWAY_PROJECT_ROOT" in
    /*) ;;
    *)
      echo "MAAS_GATEWAY_PROJECT_ROOT 必须是绝对路径，实际为: $MAAS_GATEWAY_PROJECT_ROOT" >&2
      exit 1
      ;;
  esac
  ROOT="$(cd "$MAAS_GATEWAY_PROJECT_ROOT" && pwd)"
else
  ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
fi

case "$ROOT" in
  /*) ;;
  *)
    echo "仓库根目录必须是绝对路径，实际为: $ROOT" >&2
    exit 1
    ;;
esac

cd "$ROOT"

GATEWAY_PORT="${GATEWAY_PORT:-8080}"
MOCK_A_PORT="${MOCK_A_PORT:-9001}"
MOCK_B_PORT="${MOCK_B_PORT:-9002}"
CONFIG="${CONFIG:-$ROOT/config/config.dev.yaml}"
BIN_DIR="$ROOT/bin"
# 制品目录优先取仓库外的绝对路径（MAAS_GATEWAY_ARTIFACTS_ROOT），否则落在仓库内被 Git 忽略的目录。
ARTIFACTS_DIR="${MAAS_GATEWAY_ARTIFACTS_ROOT:-$ROOT/artifacts}"

case "$CONFIG" in
  /*) CONFIG_WAS_RELATIVE=0 ;;
  *)
    CONFIG_WAS_RELATIVE=1
    CONFIG="$ROOT/$CONFIG"
    ;;
esac
case "$ARTIFACTS_DIR" in
  /*) ;;
  *)
    echo "MAAS_GATEWAY_ARTIFACTS_ROOT 必须是绝对路径，实际为: $ARTIFACTS_DIR" >&2
    exit 1
    ;;
esac

echo "=== RouteCache Gateway 一键启动 ==="
echo "仓库根目录: $ROOT"
echo "配置文件:   $CONFIG"

# --- 1. 检查 Go ---
if ! command -v go >/dev/null 2>&1; then
  echo "错误：未找到 go 命令，请安装 Go 1.24+" >&2
  exit 1
fi
echo "Go: $(go version)"

# --- 2. 构建 ---
# 国内网络访问 proxy.golang.org 会超时，默认走镜像；已设置则不覆盖。
export GOPROXY="${GOPROXY:-https://goproxy.cn,direct}"

mkdir -p "$BIN_DIR"
echo
echo "[构建] 编译 gateway 与 mock-backend ..."
# CGO_ENABLED=0 产出静态二进制，便于直接塞进 scratch/alpine 镜像。
# 使用 Go 模块导入路径而不是依赖当前目录的文件系统相对路径。
CGO_ENABLED=0 go build -o "$BIN_DIR/gateway" maas-smart-gateway/cmd/gateway
CGO_ENABLED=0 go build -o "$BIN_DIR/mock-backend" maas-smart-gateway/services/mock-backend
echo "构建完成"

if [ ! -f "$CONFIG" ]; then
  echo "错误：配置文件不存在: $CONFIG" >&2
  exit 1
fi
CONFIG_DIR="$(cd "$(dirname "$CONFIG")" && pwd)"
CONFIG="$CONFIG_DIR/$(basename "$CONFIG")"
if [ "$CONFIG_WAS_RELATIVE" -eq 1 ]; then
  case "$CONFIG" in
    "$ROOT"/*) ;;
    *)
      echo "错误：仓库相对的 CONFIG 不得越出项目根目录: $CONFIG" >&2
      exit 1
      ;;
  esac
fi

# --- 3. 启动进程 ---
PIDS=()

cleanup() {
  echo
  echo "[停止] 关闭全部服务 ..."
  for pid in "${PIDS[@]:-}"; do
    if kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
      echo "  已停止 PID $pid"
    fi
  done
  wait 2>/dev/null || true
  echo "已全部停止。"
}
trap cleanup EXIT INT TERM

echo
echo "[启动] Mock 后端 ×2 ..."
"$BIN_DIR/mock-backend" -addr "127.0.0.1:${MOCK_A_PORT}" -node-id mock-a \
  -base-latency-ms 120 -tpot-ms 8 -queue-threshold 16 -queue-slope-ms 40 -max-inflight 200 &
PIDS+=($!)

"$BIN_DIR/mock-backend" -addr "127.0.0.1:${MOCK_B_PORT}" -node-id mock-b \
  -base-latency-ms 260 -tpot-ms 14 -queue-threshold 16 -queue-slope-ms 40 -max-inflight 200 &
PIDS+=($!)

sleep 0.8

echo "[启动] 网关 ..."
"$BIN_DIR/gateway" -config "$CONFIG" -listen "127.0.0.1:${GATEWAY_PORT}" &
PIDS+=($!)

sleep 2

# --- 4. 健康确认 ---
echo
echo "[检查] 服务健康状态 ..."
OK=1
for port in "$MOCK_A_PORT" "$MOCK_B_PORT"; do
  if curl -fsS "http://127.0.0.1:${port}/health" >/dev/null 2>&1; then
    echo "  mock :${port} -> ok"
  else
    echo "  mock :${port} -> 无响应"
    OK=0
  fi
done
if curl -fsS "http://127.0.0.1:${GATEWAY_PORT}/healthz" >/dev/null 2>&1; then
  echo "  gateway :${GATEWAY_PORT} -> ok"
else
  echo "  gateway :${GATEWAY_PORT} -> 无响应"
  OK=0
fi

if [ "$OK" -eq 1 ]; then
  echo
  echo "全部就绪。验证命令："
  echo "  curl -N -X POST http://127.0.0.1:${GATEWAY_PORT}/v1/chat/completions \\"
  echo "    -H 'Authorization: Bearer sk-dev-local-only' \\"
  echo "    -H 'Content-Type: application/json' \\"
  echo "    -d '{\"model\":\"qwen2.5-14b-instruct\",\"messages\":[{\"role\":\"user\",\"content\":\"你好\"}],\"stream\":true}'"
fi

echo
echo "按 Ctrl+C 停止全部服务 ..."
wait
