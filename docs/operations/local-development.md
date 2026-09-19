# Local Development and Artifact Locations

## Current scope

The repository currently contains planning material and document tools, not a runnable gateway service. This document defines the machine setup contract that later gateway, Mock, cache, deployment, and test implementations must follow.

## Required absolute locations

Set these variables in a private environment file or the operating-system environment. Never commit machine-specific values.

| Variable | Purpose | Requirement |
| --- | --- | --- |
| `MAAS_GATEWAY_PROJECT_ROOT` | Repository root | Existing absolute directory |
| `MAAS_GATEWAY_ARTIFACTS_ROOT` | Logs, generated documents, rendered pages, benchmark output | Existing absolute directory, preferably outside the repository |
| `MAAS_GATEWAY_CONFIG_PATH` | Local private configuration | Existing absolute file path |

PowerShell setup:

```powershell
$env:MAAS_GATEWAY_PROJECT_ROOT = 'D:\absolute\path\to\maas-smart-gateway'
$env:MAAS_GATEWAY_ARTIFACTS_ROOT = 'D:\absolute\path\to\maas-smart-gateway-artifacts'
$env:MAAS_GATEWAY_CONFIG_PATH = 'D:\absolute\path\to\maas-smart-gateway-config\config.local.yaml'
```

## Document tools

Use Python 3.11 and the exact versions in `<absolute-project-root>/tools/documents/requirements.txt`. The document tools reject a relative input directory. They resolve their default project root from the source-file location, then write only to an absolute destination.

## Service readiness checklist

Before declaring a runnable service ready, add exact absolute-path setup, startup, health-check, shutdown, log-location, data-retention, port and rollback instructions here. Do not claim a command works until it has been executed in a clean environment.
