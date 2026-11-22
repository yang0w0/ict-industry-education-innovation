# D52 suffix replay

Run as root on D52 from the directory containing `audit.py`. Each invocation reads one completed G arm and writes one local JSON aggregate. Use the installed inference Python for its CPU tokenizer.

```sh
umask 077
cpu=$(awk '/^Cpus_allowed_list:/ {split($2, cpus, /[,-]/); print cpus[1]}' /proc/self/status)
for c in 128 256; do
  arm="local-input/C${c}-mtp2-kv41-20261118-a-r1-G"
  CUDA_VISIBLE_DEVICES= TOKENIZERS_PARALLELISM=false RAYON_NUM_THREADS=1 \
    taskset -c "$cpu" nice -n 19 local-input/python -B ./audit.py \
    "$arm" local-input/tokenizer.json \
    > "./suffix-replay-C${c}.json"
done
```

The join uses the AIPerf session number with at least one independently matching client or gateway request ID. All available raw IDs must agree with the corresponding audited IDs. Duplicate sessions are quarantined. The replay population is successful `MISS` or `BYPASS` with an observed backend, verified start/end timestamps, a completed SSE transcript, and a single greedy choice. Cache disposition is used only to define origin eligibility. Seed, workload, and correctness labels are unused.

The identity boundary uses the audited backend and corroborates it against `X-Backend-Id` when present. It partitions by the Bearer REDACTED, request model, and the optional session, user, tenant, security, organization, project, knowledge-version, and cache-salt fields enumerated in `scope_for`. A redacted bearer REDACTED equality only with the D52 `native/command.json` single-launch receipt. As documented in [`analysis/ROUND0.md`](../../analysis/ROUND0.md), the D52 wrapper takes one nonempty bearer from the recorded key environment and injects it into the measuring process. A tenant override, alternate credential, or unknown principal disables cross-request prediction. Scope equality is used only in memory. Missing scope still contributes to the replay denominator. `--own-prefix` optionally allows each request to use its own already-produced tokens, after trying the cross-request history.

The checked output is choice 0 visible delta content. The audit verifies its UTF-8 SHA-256 when the audited digest exists, checks SSE completion usage against audited usage, and requires an exact local tokenizer text round trip. Results distinguish exact lengths from `stop_plus_one`. The latter is consistent with one terminal token such as EOS, whose identity cannot be determined from the trace. Replay uses visible reconstructed tokens in both cohorts and reports them separately and together. Tokenizer round trip and length agreement cannot establish engine token-by-token equality. Reported reasoning and other nonvisible output are excluded. `counts`, `omitted`, and `checks` show raw and audited totals, unmatched and quarantined records, exclusions, validation outcomes, and known measured usage both inside and outside replay. Unavailable usage counts are separate. Absent counter keys indicate zero. The cohort coverage denominator includes every reconstructed visible position, including the first token and positions without a draft.

The suffix defaults to three tokens. Each key keeps the latest occurrence by completion order, with archive order breaking timestamp ties, up to the configured history entry limit. An origin can only use history from requests completed strictly before its start. The proposal length is bounded by the available continuation and the selected maximum of 2, 4, or 8. At each position, the audit counts next-token coverage and tabulates draft proposals and contiguous accepted prefixes by offset. A separate simulated verification path counts one iteration per step, consuming the accepted prefix and one verifier token when visible tokens remain. The baseline is one iteration per visible token after the first. Proposals extending beyond the visible transcript are counted separately. These are transcript-based proxies rather than measurements of wall time, engine work or output quality.

Imports at most 100,000 rows per source, with a 16 MiB line cap, 4,096 reconstructed tokens per origin, and 2,000,000 retained tokens across the arm. The default history cap is 32,768 entries. Input size failures return a fixed aggregate status. The only output is an aggregate on stdout or a fixed error status. The synthetic suite can run without the tokenizer dependency or a D52 archive.

```sh
python -B -m unittest discover -s engine-decode/suffix-replay -v
```
