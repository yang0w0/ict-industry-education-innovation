# L3 JSON shape candidate

The treatment is the job-local gateway binary. On L3 admission and final replay authorization, an assistant text beginning with `{` or `[` after trimming must pass Go's whole-document `json.Valid` check. The API stream collector assembles this text from SSE deltas into `choices[].message.content` in the cached chat completion. The same gate sees complete non-stream chat values. A malformed winner returns an L3 miss with `malformed_json_answer` after scoring. Existing candidates still determine the shortlist and margin.

## Reproduce offline

From the workspace root on the Windows build host, run:

```powershell
python -B candidate/l3-json-shape/verify.py
```

The script uses the cached Go 1.27.4 toolchain, pinned GCC 16.2.0, offline modules and a candidate-local writable build cache. It verifies the measured parent overlay and source tree, reproduces parent SHA-256 `37903c395f152c423d6cb34dcbd9af2ab8129849620b60fbcc9915563a925ed9`, runs the targeted native and race tests, and compares the Linux amd64 v1 ELF against `linux.sha256`. The [verified receipt](run-41b9098f9cd745c4987c2a6d7f394c8a/receipt.json) records commands, input hashes and log hashes. Tests use in-process transports and recorders.

## Run recipe for an isolated Linux job

Use the measured joint job's resolved gateway YAML and its existing gateway launch arguments. Exchange only the executable for the candidate arm. Keep the measured joint binary for the control arm and keep its recorded engine, direct, seed, storage, workload and tracing settings for both arms. The existing [joint config overlay](../cohort-vector-joint/config-overlay.json) is the same input on both arms.

With the candidate directory staged and the job-local resolved YAML available in `GATEWAY_CONFIG`, the binary and config checks are:

```bash
pin=$(tr -d '\r' < linux.sha256)
printf '%s\n' "$pin" | sha256sum -c -
binary=$(printf '%s\n' "$pin" | cut -d ' ' -f3)
chmod u+x "$binary"
"./$binary" -config "$GATEWAY_CONFIG" -check-config
```

On D52 the paired launcher reconstructs the archived native engine configuration, stages the pinned gateway, and records the native client commands. Run from the workspace root after the previous job releases the performance lock.

```powershell
python -B runner/pair.py start --execute --id json-shape-joint-20261118-a --levels 32 64 --repeats 2 --candidate candidate/l3-json-shape/run-0654f50fa79b4e929bfbfabb88aeef6a/gateway-l3-json-shape --overlay candidate/cohort-vector-joint/config-overlay.json --engine-profile-from mtp2-kv41-keepalive-20261118-a
```

The second pair measures the same resident engines after startup compilation. The offline receipt covers the build and targeted regression tests.
