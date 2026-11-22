#!/usr/bin/env bash
set -euo pipefail
port=26425
store=$(mktemp -d ~/routecache-prefill-burst.XXXXXX)
dpkg-deb -x "$1" "$store"
module=$(find "$store" -type f -name redisearch.so -print -quit)
export LD_LIBRARY_PATH="$store/opt/redis-stack/lib"
"$store/opt/redis-stack/bin/redis-server" --bind 127.0.0.1 --port "$port" --save "" --appendonly no --loadmodule "$module" ON_TIMEOUT FAIL --dir "$store" --pidfile "$store/redis.pid" --logfile "$store/redis.log" --daemonize yes
"$store/opt/redis-stack/bin/redis-cli" -p "$port" PING
printf '%s\n' "$store"
