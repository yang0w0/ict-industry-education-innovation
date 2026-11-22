OFFLINE_CANDIDATE_NOT_GO_QUALIFIED

R2-23 contract SHA256: `00330f0fd135080af83863caeb1dc81018560c9fcd12cf8d664f7f07a417b719`.
Exact qualified root quantile-01 preimages: prediction_guard.go `c2999500992d879d7e393d8ef94615174fe3ddaeca16e6718b87d41e166808ed`; routing.md `829f044bd59ef78a1cac6f50814c50fdd80df4d39142e7f82c6f73e162c4788b`.

Allowlist: `internal/routing/prediction_guard.go`, new `internal/routing/prediction_guard_queue_source_test.go`, `docs/interfaces/routing.md`. CHANGES.json pins all before/after sources and delivery.patch. Original root files and prior A candidates remain unchanged.

Default-OFF value flag `PredictionGuardConfig.QueueSourceCalibration`. Contract method `ObserveTTFTResidualWithQueueSource(backendID string, identityGeneration uint64, class OutputClass, residualMS float64, queueSource string)`; old signature delegates with empty source. Active only for service_curve + observed + guard enabled/enforce. Active key adds only `observed_hinge` or `legacy_knee_tpot_fallback`; unknown/missing neither trains nor reads a pooled bucket and retains existing min-sample fallback. OFF/invalid direct scope uses original empty source key. Snapshot reads candidate original source. Identity rollover deletes all source buckets; late old-source completion stays in its captured bucket. Parameters, clocks, lottery, quantile targets/roles, fits, admission/proof/lease remain unchanged.

Focused draft tests: old mixed-source negative case; source separation and late completion; unknown bounded keys/no pooled read; per-source min30; independent bounded rings/TTL; identity rollover; inactive direct configurations; OFF pooled correction bits and 32 lottery choices/next RNG draw. NOT RUN until root native ticket.

Only PowerShell/.NET export and source-preservation checks authorized. Go parser/gofmt/test/build/race/git-native/HTTP NOT_RUN. M0/M12 are root work; M11 original-decision source capture/completion dispatch is C work. No standalone runtime qualification before those integrations. Source-family partition does not remove drift within observed_hinge or establish P50/P99 performance; S10 remains rejected.
