# R2 M8 bounded reranker qualification

Native execution is NOT_RUN. Wait for root's new owner-specific ticket and host resource release. Q01/Q02/S01/S02 and old R1 tickets confer no authority.

Files implement the actual transparent capture and sequential P0/P1 replay. `bindings.json` freezes scripts, private configuration drafts, existing runtime assets and root G0. Large-asset hashes here carry prior frozen evidence; the native entry point rehashes them before opening OwnedJob. The small offline check starts no process/job/listener and performs no HTTP.

```powershell
python -B -m unittest -v test_qualification.py
```

Root supplies a fresh ticket containing its controller ID, round R2-20261115, ACTIVE status, exact owner chat ID, action, exclusive_host_window=true, bounded max_wall_seconds<=180, timezone-aware valid_from/valid_until, fresh output_root strictly under this member's native-runs, and bindings.runner_manifest {path,sha256}.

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
