#!/bin/sh
# One-command reviewer deployment; independent of the caller's directory.
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
COMPOSE_FILE="$SCRIPT_DIR/docker-compose.review.yml"
BASE_URL=http://127.0.0.1:18090

if ! command -v docker >/dev/null 2>&1; then
    echo 'Docker is missing. Install Docker Engine / Desktop with Docker Compose v2.' >&2
    exit 1
fi
docker compose version
if ! docker info >/dev/null 2>&1; then
    echo 'Docker engine is unavailable. Start Docker and check the current Docker context.' >&2
    exit 1
fi
if ! command -v curl >/dev/null 2>&1; then
    echo 'curl is required for the gateway readiness check.' >&2
    exit 1
fi

trap 'echo "Deployment failed. Inspect: docker compose -f \"$COMPOSE_FILE\" logs --tail 60" >&2' 0
docker compose -f "$COMPOSE_FILE" config --quiet
docker compose -f "$COMPOSE_FILE" build gateway
docker compose -f "$COMPOSE_FILE" up -d --wait --wait-timeout 120

attempt=0
until curl --fail --silent --output /dev/null --max-time 3 "$BASE_URL/readyz"; do
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 15 ]; then
        echo 'Gateway has no ready backend.' >&2
        exit 1
    fi
    sleep 1
done
trap - 0

printf '\nGateway is ready. Mock backends; L1/L2 cache; L3 disabled.\n'
printf 'Gateway address: %s\nOpenAI base_url: %s/v1\n' "$BASE_URL" "$BASE_URL"
printf 'Health check: %s/healthz\nReadiness: %s/readyz\n' "$BASE_URL" "$BASE_URL"
printf 'API key: use ROUTECACHE_REVIEW_API_KEY, or demo default sk-review-demo.\n'
printf 'Stop: docker compose -f "%s" down\n' "$COMPOSE_FILE"
