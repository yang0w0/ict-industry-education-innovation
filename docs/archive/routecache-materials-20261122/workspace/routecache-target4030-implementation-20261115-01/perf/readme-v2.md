# Short-path retry only

`screen.py` and `campaigns/cache-recheck-01` are preserved unchanged. `screen_v2.py` has only a shorter campaign root and a read-only path-length check; the protocol, source/runtime hashes, four pairs per failed cell, flags OFF, 60-second dispatch, Mock, input and metric definitions remain the same.

New campaign root: `<workspace>/rc4030-perf/cache02`. The guard counts Windows UTF-16 path units and rejects a Qdrant storage prefix longer than the corresponding successfully completed original closed arm. It runs before preparation writes or any runtime action. This preserves known path headroom; it is not a proof about every future internal filename or the cause of the earlier HTTP 500.

Root operator commands:

```powershell
python screen_v2.py prepare --stage cache-recheck --name cache02 --gateway ../bin/gateway.exe --source-receipt ../source-seal/receipt.json --supersedes campaigns/cache-recheck-01/runtime-failure.json
python screen_v2.py run --name cache02 --execute
```

Run from the private `perf` directory so the explicit input paths resolve. Preparation freezes a **new full 16-window attempt**. The successful first A window from the failed attempt is not inherited or paired with cache02.
