# Extreme-load ownership

- Root: exclusive builds, process start/stop/drain, HTTP/load windows, protocol/manifests/budgets, integration and decisions.
- A: a/; new tests/l3-acceptance/extreme_load_workload.py only (load design and identity). No business requests or services.
- B: b/; new tests/l3-acceptance/extreme_load_stack.py only (owned stack, diagnostics and resource helpers). No services or builds without root command.
- C: c/; new tests/l3-acceptance/extreme_load_audit.py only (independent review). No raw input/output mutations.
- Root code whitelist: tests/l3-acceptance/extreme_load.py, tests/l3-acceptance/test_extreme_load.py, docs/experiments/extreme-load-20261101.md; append task-specific contract in docs/interfaces/tests.md.
- Existing dirty and untracked files are pre-existing; read-only unless explicit later transfer. No clone/worktree/reset/clean/broad staging.
- pd31 and historical experiments read-only. Ordinary performance entry remains disabled.
- No production change authorized yet. No shared service stops. All heavy operations serial under root ownership.
- Initial HEAD: e3e78d5c3a1e6b872dcf2a0b8f35ab7e12ccf3df; branch noooow; staging empty.
