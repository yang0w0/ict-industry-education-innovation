"""Apply only the HTTP timing seams to the frozen parent sources."""


def replace(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"Frozen rerank timing anchor differs: {old.splitlines()[0]}")
    return source.replace(old, new, 1)


def terminal(source):
    signature = "func rerankWithClient(ctx context.Context, service SemanticServiceOptions, query string, candidates []semanticCandidate, client *http.Client) error {"
    source = replace(source, signature, signature.removesuffix("error {") + "(resultErr error) {")
    return replace(
        source,
        """	semanticRecordRPC(ctx, semanticRPCRerank)
	resp, err := doSemanticHTTP(client, req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
""",
        """	lane, ordinal := semanticRecordRPC(ctx, semanticRPCRerank)
	timing := semanticRerankHTTPTrace
	var attempt semanticRerankHTTPAttempt
	if timing != nil {
		attempt = timing.begin(ctx, lane, ordinal)
	}
	resp, err := doSemanticHTTP(client, req)
	if err != nil {
		if timing != nil {
			timing.finish(attempt, err)
		}
		return err
	}
	defer resp.Body.Close()
	if timing != nil {
		defer func() { timing.finish(attempt, resultErr) }()
	}
""",
    )


def ordinal(source):
    return replace(
        source,
        """func semanticRecordRPC(ctx context.Context, kind int) {
	if state, ok := ctx.Value(semanticRPCContextKey{}).(semanticRPCContext); ok {
		lane := 0
		if state.background {
			lane = 1
		}
		state.counters[lane][kind].Add(1)
	}
}
""",
        """func semanticRecordRPC(ctx context.Context, kind int) (lane int, ordinal int64) {
	if state, ok := ctx.Value(semanticRPCContextKey{}).(semanticRPCContext); ok {
		if state.background {
			lane = 1
		}
		return lane, state.counters[lane][kind].Add(1)
	}
	return -1, 0
}
""",
    )


def admission(source):
    return replace(
        source,
        """func admittedSemanticRerank(ctx context.Context, opts SemanticOptions, query string, candidates []semanticCandidate, admission ...semanticDependencyAdmission) error {
	if len(candidates) == 0 {
		return nil
	}
	release, err := acquireSemanticDependency(ctx, admission)
""",
        """func admittedSemanticRerank(ctx context.Context, opts SemanticOptions, query string, candidates []semanticCandidate, admission ...semanticDependencyAdmission) error {
	if len(candidates) == 0 {
		return nil
	}
	if semanticRerankHTTPTrace != nil {
		ctx = context.WithValue(ctx, semanticRerankHTTPAdmissionKey{}, time.Now())
	}
	release, err := acquireSemanticDependency(ctx, admission)
""",
    )


PATCHES = {
    "semantic.go": terminal,
    "semantic_rpc_stats.go": ordinal,
    "semantic_dependency_admission.go": admission,
}
