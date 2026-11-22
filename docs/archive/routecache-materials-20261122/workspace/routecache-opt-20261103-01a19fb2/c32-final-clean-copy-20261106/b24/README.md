# Frozen B24 comparison source

This copy is the fixed B24 comparison and rollback baseline. Use Go1.27.1: `go build -trimpath -p 1 -mod=readonly -o output/gateway-b24.exe ./cmd/gateway`. Use `config/config.b24.acceptance.yaml` for the equivalent local full-cache configuration with the DG22-only guard removed. Do not use the DG22+P default build/deployment entry to claim a B24 runtime identity. Original 46-file seal: `docs/releases/b24/rollback.json`.
