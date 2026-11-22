RouteCache C32 slow-L3 tail-race candidate — offline delivery preparation

This directory contains campaign preparation, not a server performance result.
No server connection, service start or load generation was performed here.

Frozen settings
- ROUTECACHE_TAIL_RACE accepts exactly 0 or 1, default 0 (disabled).
- Generated cache.l3.tail_race is always fully replaced: enabled from the switch,
  delay_ms=250, max_concurrent=4, max_buffer_bytes=65536. Old inherited values
  and unknown keys cannot leak into the generated candidate configuration.
- Generated singleflight.delivery_mode is explicitly complete_replay.
- ROUTECACHE_MODEL_SLOTS defaults to 16; 4 remains the original control value.
  ASCII decimal integers 1..64 are accepted, bounded by the frozen workflow64.
- complete_lookup_max_workflows=64; vector_store.search_concurrency=32;
  embedding/reranker.max_concurrent_requests=0/0. Other service-limit values fail.
- Gateway GOMAXPROCS remains 4. Keep all service-side resource settings identical
  across a tail-race comparison; compare tail-race 0 versus 1 with model slots16.
- C32 only, direct/gateway 60 seconds per arm. Smoke remains C2, 3 seconds per arm.
- Existing score gates, model identities, request/dependency timeouts, raw failure
  evidence, drain checks and complete-batch seed-quality rejection are retained.
- Every invalid environment value fails before results creation or native import.

Evidence
RUN_ID includes canonical model slot count and the tail-race switch. The actual
generated configuration, resource_profile, plan and every window manifest record
the same tail-race values. plan/window manifests also record RUN_ID explicitly.
The original configuration is deep-copied and remains unchanged. Window directories
cannot be overwritten; use separate fresh directories for every independent run.

Release binding — COMPLETE
campaign.py EXPECTED_GATEWAY and EXPECTED_SOURCE_SNAPSHOT match the final V5
binary/source in build-receipt.json. The delivery inventory has been regenerated.
Use this package's gateway; the old V3 binary lacks the new M0 configuration.

After complete setup/engine/input/helper evidence and the final V5 binary are
prepared by the root owner, the two serialized comparison invocations are:
  ROUTECACHE_MODEL_SLOTS=16 ROUTECACHE_SERVICE_LIMITS=0,0 ROUTECACHE_TAIL_RACE=0 python3 campaign.py
  ROUTECACHE_MODEL_SLOTS=16 ROUTECACHE_SERVICE_LIMITS=0,0 ROUTECACHE_TAIL_RACE=1 python3 campaign.py
Run these in distinct fully prepared directories, never in parallel. Add "smoke"
only for the inherited short smoke path; it is not the 60-second measurement.

Local verification
  python -B -m unittest test_resource_campaign test_tail_race_campaign test_seed_quality test_campaign_quality
15 tests pass, exercising strict parsers/early failure, actual generated JSON,
source-configuration immutability, identity/metadata agreement and quality gates.
No TTFT/TPOT improvement or real-server acceptance is established by these tests.

Final root binding: both expected digests now match build-receipt.json.
