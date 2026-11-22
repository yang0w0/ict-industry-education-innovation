# Vector retry rebind

Run `python -B candidate/vector-retry-rebind/reproduce.py` from the workspace root. It uses cached Go 1.27.4 and the existing MinGW toolchain offline. It checks the original and overlaid sources, rebuilds the exact pre-vector rebind parent, then produces both overlays, a Linux candidate binary, and a receipt. Go scratch and build cache stay in this directory.

After a recognized vector refresh, Stage1 regenerates the candidate IDs and singleton proof under one index read lock. The proof must retain the original ID, rerank text, fence, context-free flag, and query slots. The index history must reach the original proof revision. A replacement, reset, index publication or uncertain write breaks that history. If proof is unavailable, the retry uses the ordinary plan. The existing flight admission, contiguous insertion checks, expiry and delivery revalidation still apply.

The loopback HTTP test first forces a real cancellation through a revision gap. It then publishes two acknowledged disjoint inserts while a retry RPC is active. Across five runs per arm, the exact parent issued four vector query POSTs and the candidate issued two. Both issued zero GETs. Vector and rerank request bytes, source ID, score, margin, and returned body bytes matched. Same-ID replacement, index reload, reset, caller deadline, and expired responses showed no reduction. See [receipt.json](receipt.json) for counts and hashes.

The real C32 observer counted retries on 123 of 971 vector callers, with 939 recognized retries overall. All eight slow hits retried, accounting for 293 retries with a mean of 853.875 ms to the last retry. The fraction eligible for this follow-up and its effect on real latency remain unmeasured.
