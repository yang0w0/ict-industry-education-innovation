# Prefill cohort candidate

Apply `config-overlay.json` to the same base gateway configuration used with steady-vector. It preserves both GPU maps and adds `routing.first_token_joint.prefill_cohort: true`. The flag defaults to false and requires first-token routing in enforce mode with both physical GPUs fully mapped. `config-check.json` is a standalone configuration for offline validation.

A stream joins the pre-first count when the gateway's HTTP transport reports a successful request write. Its WorkTicket moves the count to active decode at first visible content, or clears it when the attempt finishes. The count covers the gateway-observed interval, which can include upstream queueing and transit time. It gives no GPU-kernel phase measurement.

The preference uses the existing scored shortlist and picks a replica that already has live pre-first work. It checks both cards' occupancy, the one-request difference, and the target replica's effective request limit. Any outstanding reservation, incomplete phase counts, or changed snapshot at reservation time restores the baseline route. Cold probes and decode-guard decisions retain precedence. A failed optional reservation resumes the baseline fallback order.

The archived steady-vector executable was unreadable locally. The Linux rebuild using the pinned cache overlays matched the supplied SHA-256 and the historical upload receipt. The trace's C32 252/1115 and C64 135/1503 counts are historical estimates. Candidate routing and its latency effects have no live measurements.

Run `python candidate/prefill-cohort/build.py` from the workspace to repeat source identity verification, focused tests, config checks, and the Linux build.
