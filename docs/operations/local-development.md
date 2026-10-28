# Local Development and Artifact Locations

## Current scope

The repository now contains a runnable gateway (`cmd/gateway`), the Mock backend service
(`services/mock-backend`), load-testing tools (`tools/loadgen`, `tools/baseline`) and the
PowerShell/Python verification suites under `tests`. This document defines the machine setup
contract that every entry point follows.

## Portable path setup

Set these variables in a private environment file or the operating-system environment.
Never commit machine-specific values.

| Variable | Purpose | Requirement |
| --- | --- | --- |
| `MAAS_GATEWAY_PROJECT_ROOT` | Repository root | Optional for scripts; if set, an existing absolute directory |
| `MAAS_GATEWAY_ARTIFACTS_ROOT` | Logs, generated documents, rendered pages, benchmark output | Existing absolute directory, preferably outside the repository |
| `MAAS_GATEWAY_CONFIG_PATH` | Local private configuration | Absolute, or repository-relative and resolved against the project root |
| `MAAS_GATEWAY_GO_BIN` | Go toolchain executable when it is not on `PATH` | Existing absolute file path |
| `MAAS_GATEWAY_LLAMA_EXE` | llama.cpp `llama-server` binary for the real-engine phase | Existing absolute file path |
| `MAAS_GATEWAY_LLAMA_MODEL` | gguf model file used by `config/config.real*.yaml` | Existing absolute file path |

PowerShell setup:

```powershell
$env:MAAS_GATEWAY_PROJECT_ROOT = (Resolve-Path '<project-root>').Path
$env:MAAS_GATEWAY_ARTIFACTS_ROOT = (Resolve-Path '<artifacts-root>').Path
$env:MAAS_GATEWAY_CONFIG_PATH = 'config/config.local.yaml'
```

## Startup

Every entry point resolves `MAAS_GATEWAY_PROJECT_ROOT` when it is set and otherwise derives an
absolute root from the script/source file location. Relative arguments are either rejected or
resolved against that absolute root; nothing depends on the caller's working directory.

The following user-facing commands intentionally use repository-relative paths. Run them from
the repository root; each script then derives and validates its own runtime paths.

```powershell
# Windows: Mock backends x2 + gateway, then Ctrl+C to stop everything.
pwsh -File deploy/start.ps1

# Linux / macOS equivalent.
bash deploy/start.sh

# Validate a configuration file without starting the server.
bin/gateway -config config/config.dev.yaml -check-config
```

The gateway logs the resolved absolute configuration path on startup, so any path mistake is
visible in the first lines of output instead of surfacing as a later runtime failure.

## Artifacts

`tools/loadgen` writes CSV/trace output to, in order of precedence: `-out-dir` (must be
absolute), `MAAS_GATEWAY_ARTIFACTS_ROOT` (must be absolute), or an `artifacts` directory next to
the executable. The PowerShell suites use the same order. Generated results therefore never
depend on the current working directory and can be kept outside the repository.

## Document tools

Use Python 3.11 and the exact versions in `tools/documents/requirements.txt`.
The document tools reject a relative input directory. They resolve their default project root
from the source-file location, then write only to an absolute destination. The preliminary
report template lives at
`tools/documents/templates/preliminary-report-template.html`.

## Verification

```powershell
# Functional regression (fast).
pwsh -File tests/run-all.ps1

# Add the load-scan and A/B benchmark assets (slow, restarts the gateway).
pwsh -File tests/run-all.ps1 -IncludeBenchmark
```

## Service readiness checklist

Before declaring a runnable service ready, add portable path setup, startup,
health-check, shutdown, log-location, data-retention, port and rollback instructions here.
Do not claim a command works until it has been executed in a clean environment.

## Required L3 and external runtime

Normal profiles enable L3 in enforce mode. Configure the Embedding, Reranker and Qdrant endpoints, model identities and knowledge revision required by the selected YAML before startup. Final templates use MAAS_GATEWAY_FINAL_*; Docker templates use ROUTECACHE_L3_*. Missing required environment variables or readiness checks must fail explicitly.

Models, native libraries, delivery reports and large raw evidence are maintained outside this development repository. For the live demo, pass -L3Tools with an absolute external native-dependency directory containing qdrant/, llamacpp/ and models/. MAAS_GATEWAY_ARTIFACTS_ROOT is the optional absolute output root. Never hardcode a delivery clone path. Only explicitly named config.l1l2-baseline.* profiles are exempt from L3 dependencies.
