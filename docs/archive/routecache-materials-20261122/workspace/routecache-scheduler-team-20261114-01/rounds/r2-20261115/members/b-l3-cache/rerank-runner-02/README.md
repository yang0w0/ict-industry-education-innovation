# R2 M8 bounded reranker qualification, runner-02

Native execution is NOT_RUN. Wait for root's new owner-specific ticket and host resource release. Q01/Q02/S01/S02 and old R1 tickets confer no authority.

runner-01/G1-01 stay sealed. The new capture ticket must explicitly set `data_root` to `workspace/r2g102`, which must not exist. Only its resolved storage/snapshot/temp children are created; data remains after exit. Artifacts and byte bank stay in the member's fresh native-runs output. This tests a path-length compatibility hypothesis; root's UTF8 review found the original Unicode path intact. The old exact setup HTTP failure status/body remain UNKNOWN.

Every setup response now saves actual status, safe headers and complete/partial raw bytes before validation. Client tasks are joined and the parent HTTP client closes before gateway/drain and dependencies. Proxy connections explicitly close; non-daemon handlers still join. Replay uses the same client-before-process order for each fresh arm. Phase/request/model/threshold/budget caps are unchanged; any force remains INVALID.

Files implement the actual transparent capture and sequential P0/P1 replay. `bindings.json` freezes scripts, private configuration drafts, existing runtime assets and root G0. Large-asset hashes here carry prior frozen evidence; the native entry point rehashes them before opening OwnedJob. The small offline check starts no process/job/listener and performs no HTTP.

```powershell
python -B -m unittest -v test_qualification.py test_runner02.py
```

Root supplies a fresh ticket containing its controller ID, round R2-20261115, ACTIVE status, exact owner chat ID, action, exclusive_host_window=true, bounded max_wall_seconds<=180, timezone-aware valid_from/valid_until, fresh output_root strictly under this member's native-runs, capture data_root as above, and bindings.runner_manifest {path,sha256} for runner-02.

Capture command after authorization (minimum remaining window76s):

```powershell
python -B rerank_controller.py capture --execute --ticket <NEW_G1_TICKET> --owner-thread <THIS_CHAT_ID> --bindings bindings.json
```

G1 produces `result.json`, all request/response receipts and a first-arrival byte bank under `proxy`. Root reviews `CAPTURE_READY`, clean ownership/ports/counters and the final `bank-manifest.json` SHA. Shortfall or unknown attribution is retained as failure; there is no substitute bank.

Replay uses another fresh ticket (minimum remaining window77s), additionally containing input_bank {path,sha256} for that final manifest. It verifies the capture result receipt and every bank byte before starting a clean P0 and then P1:

```powershell
python -B rerank_controller.py replay --execute --ticket <NEW_G2G3_TICKET> --owner-thread <THIS_CHAT_ID> --bindings bindings.json
```

No model/threshold/budget/context/fence changes. The only performance candidate is batch threads4→8. Missing token/truncation/runtime evidence, any raw-score difference, forced cleanup or remaining owned process rejects qualification. A qualification pass does not establish semantic GT or the full C128 30% P99 target.
