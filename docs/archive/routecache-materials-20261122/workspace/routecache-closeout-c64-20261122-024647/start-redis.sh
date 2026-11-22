#!/usr/bin/env bash
set -euo pipefail
source_package="$1"
store_dir="$(mktemp -d "$HOME/routecache-closeout-redis.XXXXXX")"
dpkg-deb -x "$source_package" "$store_dir"
bin="$store_dir/opt/redis-stack/bin"
module="$(find "$store_dir" -type f -name redisearch.so -print -quit)"
test -n "$module"
export LD_LIBRARY_PATH="$store_dir/opt/redis-stack/lib"
"$bin/redis-server" --bind 127.0.0.1 --port 26401 --save "" --appendonly no --loadmodule "$module" ON_TIMEOUT FAIL --dir "$store_dir" --pidfile "$store_dir/redis.pid" --logfile "$store_dir/redis.log" --daemonize yes
for wait in {1..20}; do
  if "$bin/redis-cli" -p 26401 PING 2>/dev/null | grep -qx PONG; then
    "$bin/redis-cli" -p 26401 FT.CONFIG GET ON_TIMEOUT
    printf 'REDIS_DIR=%s\n' "$store_dir"
    exit
  fi
  sleep 0.2
done
cat "$store_dir/redis.log"
exit 1
