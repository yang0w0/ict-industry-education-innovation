# Ordinary restricted-process capability check

2026-11-07 recovery check: `CREATE_SUSPENDED_SUCCEEDED`. No administrator proxy or additional privilege is needed to pass this capability check on the current ordinary token. This is a capability result, not worker/runtime/performance acceptance.

The original path remains: ordinary `executor/host_controller.py:440` calls `volume/restricted_launcher.py` directly. That launcher rejects an elevated/already restricted source token at line 82, derives the write-restricted token with flags 9 at line 138, and calls `CreateProcessAsUserW` at line 156. Error 1314 retains its fail-closed behavior at line 159. The administrator coordinator accepts only typed phase lifecycle messages (`volume/admin_coordinator.py:91`); it is not a process-launch proxy. All 16 approved helper roles remain unchanged.

`canary.py` runs under the exact SHA-bound trusted Python from `runs/final-session-review-r2/review-session.json`. It records the actual ordinary PID, creation time, SID, elevation and privilege list. The token has neither SeIncreaseQuotaPrivilege nor SeAssignPrimaryTokenPrivilege. It creates the same flags-9 restricted token with the original nonce's diag01 SID, and uses the same three-handle STARTUPINFOEX list and creation flags as the launcher. It points at the trusted Python but always uses CREATE_SUSPENDED, never calls ResumeThread, and immediately terminates/waits for the child. Therefore no application code or business request is dispatched.

Observed child PID 52964, creation 134384895362543357, WaitForSingleObject=0, exit code 0. Every retained process/thread/token handle has a successful CloseHandle call, NUL file handles are closed, SID buffers and the attribute list are freed. The process-wide handle count changed 169 to 181 during Win32 initialization; equality of those totals is not claimed as closure evidence. `closure-check.json` independently checks that both the canary caller and child have exited, so their remaining process-owned handles cannot survive this check.

No ACL, volume, service, elevation, business or ledger operation was performed. No existing source/plan/approval was changed. Only evidence in this directory was added. The check does not verify actual provisioned-volume ACLs, environment directories, Job binding, worker startup, resource observation or final acceptance; those remain with the normal execution path.

Microsoft documents that using a restricted version of the caller's primary token removes the SeAssignPrimaryToken requirement, while describing SeIncreaseQuota as typically required. The observed success is authoritative for this actual check; no general exemption is inferred. Sources: [CreateProcessAsUserW](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createprocessasuserw), [CreateRestrictedToken](https://learn.microsoft.com/en-us/windows/win32/api/securitybaseapi/nf-securitybaseapi-createrestrictedtoken).

Identities:

- `canary.py`: `1c696c20906d14f59638a483a7cd89e697d470d1779f108681cb292a36ccd235`
- `result-run01.json`: `415e7447d4778daa66dd44b490b28f1d2a8acd9bd51b943d330b8b4c85276f7d`
- unchanged `volume/restricted_launcher.py`: `1fc55aed5391767ae86d3d8b253c63ece775c1bcfcff198d722bd5db7f0b6803`
