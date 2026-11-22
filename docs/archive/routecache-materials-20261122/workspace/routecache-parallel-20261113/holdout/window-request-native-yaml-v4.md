# Frozen v7 native diagnostic: separate YAML support revision

REQUESTED. A new explicit single-use grant is required; the consumed native-v7-01 ticket never permits this run. Do not launch from this request, a queue, RELEASED or an ETA.

Request field: holdout-native-v1. Proposed new run: native-v7-yaml-02. Recipient: 01a1d356-92d1-73a1-8ba1-1f6913b38eda.

New support seal: native/NATIVE-SUPPORT-SEAL-v4.json, SHA256 `7f5d9226c8bb691af9c53e9e9066772a5c6f70d75ecdc3d58e06793aa7c8a3ca`. Parent original native seal remains `aa4a090b0d47ab658d26199080de2332c0a24fc4ab5e4f701d47c52a937f5a01`. Exact diff: native/support-yaml-v4/CHANGE.diff. Only Qdrant CLI config filename changes to .yaml, with absolute existing-file validation; config object/JSON serializer remain identical. Separate driver/evaluator integrity references bind the new support manifest. Original driver, seal and failed run remain unchanged.

Production source ZIP stays `3abed1fb949873c15c65d8723bb68ab4a32b4589538a53fee2d79bfc4706f8f3`; gateway binary stays `a5fe0bc09ae6a2456d6fb9dba8425e332b7c4288ae23e7ad925d154e80c5673b`. Old v3 input seal stays `156a35830766ea2db7953243f13fb912b4ddd8be02a7e98f419ede52364b9947`. G0/guard configs, candidate bindings, oracle/GT, judge, ports, safety gates and 900-second request-initiation budget are unchanged. Only old v7/v3 is in scope; terminal-blind-v1 remains unopened.

One C1 correctness diagnostic, each arm 60 seeds + 576 readonly queries, real BGE/reranker/Qdrant/gateway and original cyclic judge/closed oracle origin. No performance claim, retuning, product edits or automatic retry. Keep ownership until all actual owned processes terminate. Audit extra default ports 6333/6334 if configuration failure recurs; never stop external processes. Record external overlaps and actual effects without claiming globally contention-free execution.

After a new ticket explicitly binds the support seal and this request SHA, verify effective interval/recipient/run/source/bin and peer/port clearance, then execute exactly once:

```powershell
python -B native_run_yaml_v4.py --window <new-grant.json> --run native-v7-yaml-02
python -B native_evaluate_yaml_v4.py --run native-v7-yaml-02 --publish
```

Offline only: python -B prepare_native_yaml_v4.py verifies exact reversible diff, AST, all 36 bound files, original config existence/JSON bytes and unchanged candidate/input hashes. Runtime YAML acceptance is NOT_RUN; this is not a readiness test or permission to run.
