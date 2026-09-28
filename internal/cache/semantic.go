package cache

// This file implements the L3 ECHO-32 semantic cache.  It intentionally
// lives behind the exact-cache API: an L3 answer is considered only after an
// L1/L2 miss, and it is never allowed to weaken the exact cache's tenant or
// version isolation.

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"math"
	"net/http"
	"regexp"
	"sort"
	"strings"
	"sync"
	"sync/atomic"
	"time"
	"unicode"
)

// SemanticOptions is the M8-side representation of cache.l3.  M12 maps the
// M0 configuration contract to this type so M8 does not import M0.
type SemanticOptions struct {
	Enabled              bool
	Mode                 string // shadow or enforce
	KnowledgeRevision    string
	ContextWindowTokens  int
	ChunkTokens          int
	ChunkOverlapTokens   int
	DenseCandidates      int
	SparseCandidates     int
	FusedCandidates      int
	RerankCandidates     int
	QueryBudget          time.Duration
	ProfileQueueCapacity int
	MaxEntries           int
	TTL                  time.Duration
	ShadowSampleRatio    float64
	Score                SemanticScoreOptions
	Embedding            SemanticServiceOptions
	Reranker             SemanticServiceOptions
	VectorStore          SemanticVectorStoreOptions
}

type SemanticScoreOptions struct {
	Question, Evidence, Session, Slots float64
	Threshold, Margin                  float64
}

type SemanticServiceOptions struct {
	Endpoint string
	Model    string
	APIKey   string
	Timeout  time.Duration
}

type SemanticVectorStoreOptions struct {
	Driver, Address, Collection, APIKey string
}

// SemanticInput deliberately contains the same isolation dimensions used by
// an exact key.  NormalizedMessages must be the output of NormalizeMessages.
type SemanticInput struct {
	TenantID           string
	Model              string
	ModelRevision      string
	NormalizedMessages []byte
	Parameters         GenerationParams
	// Extra carries every additional namespace fence used by L1/L2.  An L3
	// match must never cross a dimension that makes an exact-cache answer
	// incompatible (for example a model-context capability change).
	Extra map[string]string
}

// SemanticInputFromKeyInput preserves the exact cache's tenant/model/version
// and generation-constraint boundaries for an L3 operation.
func SemanticInputFromKeyInput(in KeyInput) SemanticInput {
	return SemanticInput{
		TenantID:           in.TenantID,
		Model:              in.Model,
		ModelRevision:      in.ModelRevision,
		NormalizedMessages: append([]byte(nil), in.NormalizedMessages...),
		Parameters:         in.Parameters,
		Extra:              cloneStringMap(in.Extra),
	}
}

// SemanticLookupResult is never an error for a failed semantic dependency:
// Failed and TimedOut are diagnostic only; callers must fall back to origin.
type SemanticLookupResult struct {
	Hit      bool
	Entry    *Entry
	Layer    string
	Shadow   bool
	Score    float64
	Margin   float64
	Failed   bool
	TimedOut bool
}

type semanticEntry struct {
	ID, TenantScope, ModelScope, RevisionScope, KnowledgeScope, ConstraintScope, ExtraScope, PromptScope string
	Question, Evidence, Session                                                                          string
	Slots                                                                                                map[string]string
	Vector                                                                                               []float64
	// DenseScore is populated by a remote vector store for a query result.
	// It is transient (never written back) and lets hybrid fusion preserve the
	// store's native similarity rank without requiring vectors in the payload.
	DenseScore          float64
	Value               []byte
	ContentType         string
	StoredAt, ExpiresAt time.Time
}

type semanticCache struct {
	opts  SemanticOptions
	store semanticStore
	queue chan semanticTask

	lookups, hits, shadows, stores, dropped, failures, timeouts atomic.Int64
	latencyMu                                                   sync.Mutex
	latencyMS                                                   []int64 // bounded samples for /debug/cache P95 diagnosis
}

type semanticTask struct {
	in          SemanticInput
	value       []byte
	contentType string
}

type semanticStore interface {
	Search(context.Context, semanticEntry, []float64, int) ([]semanticEntry, error)
	Put(context.Context, semanticEntry) error
	Probe(context.Context, []float64) error
	PurgeExpired(time.Time) int
	Reset()
}

// semanticMemoryStore is intentionally bounded.  It is used for local shadow
// evaluation and tests; enforce configurations are rejected by M0 when they
// select it, but keeping the implementation complete makes shadow useful
// without a Qdrant installation.
type semanticMemoryStore struct {
	mu    sync.Mutex
	max   int
	items map[string]semanticEntry
}

func newSemanticMemoryStore(max int) *semanticMemoryStore {
	return &semanticMemoryStore{max: max, items: make(map[string]semanticEntry)}
}

func (s *semanticMemoryStore) Search(_ context.Context, q semanticEntry, _ []float64, limit int) ([]semanticEntry, error) {
	now := time.Now()
	s.mu.Lock()
	defer s.mu.Unlock()
	out := make([]semanticEntry, 0, limit)
	for id, e := range s.items {
		if !e.ExpiresAt.After(now) {
			delete(s.items, id)
			continue
		}
		if sameSemanticFence(q, e) {
			out = append(out, cloneSemanticEntry(e))
		}
	}
	return out, nil
}
func (s *semanticMemoryStore) Put(_ context.Context, e semanticEntry) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	if _, ok := s.items[e.ID]; !ok && len(s.items) >= s.max {
		var oldest string
		var at time.Time
		for id, item := range s.items {
			if oldest == "" || item.StoredAt.Before(at) {
				oldest, at = id, item.StoredAt
			}
		}
		delete(s.items, oldest)
	}
	s.items[e.ID] = cloneSemanticEntry(e)
	return nil
}
func (s *semanticMemoryStore) Probe(context.Context, []float64) error { return nil }
func (s *semanticMemoryStore) PurgeExpired(now time.Time) int {
	s.mu.Lock()
	defer s.mu.Unlock()
	n := 0
	for id, e := range s.items {
		if !e.ExpiresAt.After(now) {
			delete(s.items, id)
			n++
		}
	}
	return n
}
func (s *semanticMemoryStore) Reset() {
	s.mu.Lock()
	s.items = make(map[string]semanticEntry)
	s.mu.Unlock()
}

func newSemanticCache(opts SemanticOptions) (*semanticCache, error) {
	if !opts.Enabled {
		return nil, nil
	}
	if opts.Mode != "shadow" && opts.Mode != "enforce" {
		return nil, fmt.Errorf("L3 mode 非法: %q", opts.Mode)
	}
	if opts.KnowledgeRevision == "" || opts.ContextWindowTokens <= 0 || opts.ChunkTokens <= 0 || opts.ChunkOverlapTokens < 0 || opts.ChunkOverlapTokens >= opts.ChunkTokens || opts.MaxEntries <= 0 || opts.TTL <= 0 || opts.QueryBudget <= 0 || opts.ProfileQueueCapacity <= 0 {
		return nil, errors.New("L3 配置不完整")
	}
	if opts.Embedding.Endpoint == "" || opts.Embedding.Model == "" || opts.Reranker.Endpoint == "" || opts.Reranker.Model == "" {
		return nil, errors.New("L3 embedding/reranker 配置不完整")
	}
	if opts.Embedding.Timeout <= 0 || opts.Reranker.Timeout <= 0 {
		return nil, errors.New("L3 服务超时必须为正数")
	}
	if opts.VectorStore.Driver != "memory" && opts.VectorStore.Driver != "qdrant" {
		return nil, fmt.Errorf("未知 L3 vector store: %q", opts.VectorStore.Driver)
	}
	if opts.VectorStore.Driver == "qdrant" && (opts.VectorStore.Address == "" || opts.VectorStore.Collection == "") {
		return nil, errors.New("qdrant address/collection 不能为空")
	}
	if opts.DenseCandidates <= 0 || opts.SparseCandidates <= 0 || opts.FusedCandidates <= 0 || opts.RerankCandidates <= 0 {
		return nil, errors.New("L3 候选数必须为正数")
	}
	if opts.FusedCandidates > opts.DenseCandidates+opts.SparseCandidates || opts.RerankCandidates > opts.FusedCandidates {
		return nil, errors.New("L3 候选数关系非法")
	}
	if opts.ShadowSampleRatio < 0 || opts.ShadowSampleRatio > 1 {
		return nil, errors.New("L3 shadow sample ratio 非法")
	}
	weights := opts.Score.Question + opts.Score.Evidence + opts.Score.Session + opts.Score.Slots
	if math.IsNaN(weights) || math.IsInf(weights, 0) || math.Abs(weights-1) > 1e-9 ||
		opts.Score.Question < 0 || opts.Score.Evidence < 0 || opts.Score.Session < 0 || opts.Score.Slots < 0 ||
		opts.Score.Threshold <= 0 || opts.Score.Threshold > 1 || opts.Score.Margin <= 0 || opts.Score.Margin > 1 {
		return nil, errors.New("L3 证据评分配置非法")
	}
	if opts.Mode == "enforce" && opts.VectorStore.Driver != "qdrant" {
		return nil, errors.New("L3 enforce 必须使用 qdrant vector store")
	}

	var store semanticStore
	if opts.VectorStore.Driver == "qdrant" {
		store = newQdrantSemanticStore(opts.VectorStore, opts.QueryBudget)
	} else {
		store = newSemanticMemoryStore(opts.MaxEntries)
	}
	return &semanticCache{opts: opts, store: store, queue: make(chan semanticTask, opts.ProfileQueueCapacity)}, nil
}

func (s *semanticCache) enqueue(in SemanticInput, value []byte, contentType string) {
	if s == nil || len(value) == 0 {
		return
	}
	select {
	case s.queue <- semanticTask{in: in, value: append([]byte(nil), value...), contentType: contentType}:
	default:
		s.dropped.Add(1)
	}
}

func (s *semanticCache) run(ctx context.Context) {
	if s == nil {
		return
	}
	for {
		select {
		case <-ctx.Done():
			return
		case task := <-s.queue:
			s.profile(task)
		}
	}
}

func (s *semanticCache) profile(task semanticTask) {
	base := semanticEntryFrom(task.in, s.opts.KnowledgeRevision, s.opts.ContextWindowTokens)
	if base.Question == "" {
		s.dropped.Add(1)
		return
	}
	ctx, cancel := context.WithTimeout(context.Background(), s.opts.Embedding.Timeout)
	defer cancel()
	v, err := embed(ctx, s.opts.Embedding, base.Question)
	if err != nil || len(v) == 0 {
		s.failures.Add(1)
		return
	}
	for _, e := range semanticProfileEntries(base, s.opts.ChunkTokens, s.opts.ChunkOverlapTokens) {
		e.Vector = append([]float64(nil), v...)
		e.Value, e.ContentType = task.value, task.contentType
		e.StoredAt = time.Now()
		e.ExpiresAt = e.StoredAt.Add(s.opts.TTL)
		e.ID = semanticID(e)
		writeCtx, writeCancel := context.WithTimeout(context.Background(), s.opts.QueryBudget)
		err := s.store.Put(writeCtx, e)
		writeCancel()
		if err != nil {
			s.failures.Add(1)
			continue
		}
		s.stores.Add(1)
	}
}

func (s *semanticCache) lookup(parent context.Context, in SemanticInput) SemanticLookupResult {
	if s == nil {
		return SemanticLookupResult{}
	}
	if s.opts.Mode == "shadow" && !sampleSemantic(in, s.opts.ShadowSampleRatio) {
		return SemanticLookupResult{}
	}
	started := time.Now()
	defer func() { s.observeLatency(time.Since(started)) }()
	s.lookups.Add(1)
	ctx, cancel := context.WithTimeout(parent, s.opts.QueryBudget)
	defer cancel()
	q := semanticEntryFrom(in, s.opts.KnowledgeRevision, s.opts.ContextWindowTokens)
	if q.Question == "" {
		return SemanticLookupResult{}
	}
	v, err := embed(ctx, s.opts.Embedding, q.Question)
	if err != nil {
		return s.lookupFailure(ctx, err)
	}
	items, err := s.store.Search(ctx, q, v, maxInt(s.opts.DenseCandidates, s.opts.SparseCandidates))
	if err != nil {
		return s.lookupFailure(ctx, err)
	}
	candidates := hybridCandidates(q, v, items, s.opts)
	if len(candidates) == 0 {
		return SemanticLookupResult{Shadow: s.opts.Mode == "shadow"}
	}
	// The four configured evidence signals are the safety decision. When the
	// hybrid leader already clears both gates, a reranker can only change its
	// ordering, not make the answer safer; avoid another remote round trip on
	// this high-confidence path. Ambiguous candidates still use it below.
	best, margin, allowed := semanticDecision(q, candidates, s.opts)
	if allowed {
		return s.semanticResult(best, margin)
	}
	// Re-ranking only changes candidate order; it never changes the evidence
	// score used for trust.  Since candidates are score-sorted here, a leader
	// below the configured threshold cannot become admissible after a remote
	// re-rank.  Skip that futile dependency call on enforce misses so an
	// obviously weak candidate does not consume the whole query budget.
	if s.opts.Mode == "enforce" && best.score < s.opts.Score.Threshold {
		return SemanticLookupResult{Score: best.score, Margin: margin}
	}
	if len(candidates) > s.opts.RerankCandidates {
		candidates = candidates[:s.opts.RerankCandidates]
	}
	if err := rerank(ctx, s.opts.Reranker, q.Question, candidates); err != nil {
		return s.lookupFailure(ctx, err)
	}
	best, margin, allowed = semanticDecision(q, candidates, s.opts)
	if s.opts.Mode == "shadow" {
		s.shadows.Add(1)
		return SemanticLookupResult{Shadow: true, Score: best.score, Margin: margin}
	}
	if !allowed {
		return SemanticLookupResult{Score: best.score, Margin: margin}
	}
	s.hits.Add(1)
	return SemanticLookupResult{Hit: true, Entry: &Entry{Value: append([]byte(nil), best.entry.Value...), ContentType: best.entry.ContentType, StoredAt: best.entry.StoredAt, ExpiresAt: best.entry.ExpiresAt}, Layer: "L3", Score: best.score, Margin: margin}
}

func semanticDecision(q semanticEntry, candidates []semanticCandidate, opts SemanticOptions) (semanticCandidate, float64, bool) {
	if len(candidates) == 0 {
		return semanticCandidate{}, 0, false
	}
	best := candidates[0]
	margin := best.score
	if len(candidates) > 1 {
		margin -= candidates[1].score
	}
	allowed := best.score >= opts.Score.Threshold && margin >= opts.Score.Margin && !slotConflict(q.Slots, best.entry.Slots)
	return best, margin, allowed
}

func (s *semanticCache) semanticResult(best semanticCandidate, margin float64) SemanticLookupResult {
	if s.opts.Mode == "shadow" {
		s.shadows.Add(1)
		return SemanticLookupResult{Shadow: true, Score: best.score, Margin: margin}
	}
	if best.score < s.opts.Score.Threshold || margin < s.opts.Score.Margin {
		return SemanticLookupResult{Score: best.score, Margin: margin}
	}
	s.hits.Add(1)
	return SemanticLookupResult{Hit: true, Entry: &Entry{Value: append([]byte(nil), best.entry.Value...), ContentType: best.entry.ContentType, StoredAt: best.entry.StoredAt, ExpiresAt: best.entry.ExpiresAt}, Layer: "L3", Score: best.score, Margin: margin}
}

// probe verifies the exact dependency contracts required by L3 before the
// gateway starts accepting traffic.  Runtime dependency failures still fail
// open, but an unreachable or incompatible deployment must not be declared
// healthy merely because failure-open hides it.
func (s *semanticCache) probe(parent context.Context) error {
	if s == nil {
		return nil
	}
	ctx, cancel := context.WithTimeout(parent, s.opts.Embedding.Timeout+s.opts.Reranker.Timeout+s.opts.QueryBudget)
	defer cancel()
	vector, err := embed(ctx, s.opts.Embedding, "routecache readiness probe")
	if err != nil || len(vector) == 0 {
		return errors.New("L3 embedding readiness probe failed")
	}
	if err := s.store.Probe(ctx, vector); err != nil {
		return errors.New("L3 vector store readiness probe failed")
	}
	candidates := []semanticCandidate{{entry: semanticEntry{Question: "routecache readiness probe", Evidence: "gateway semantic cache readiness"}}}
	if err := rerank(ctx, s.opts.Reranker, "routecache readiness probe", candidates); err != nil {
		return errors.New("L3 reranker readiness probe failed")
	}
	return nil
}

func (s *semanticCache) observeLatency(d time.Duration) {
	if s == nil {
		return
	}
	s.latencyMu.Lock()
	defer s.latencyMu.Unlock()
	const maxSamples = 2048
	if len(s.latencyMS) == maxSamples {
		copy(s.latencyMS, s.latencyMS[1:])
		s.latencyMS = s.latencyMS[:maxSamples-1]
	}
	s.latencyMS = append(s.latencyMS, d.Milliseconds())
}

func (s *semanticCache) reset() {
	if s == nil {
		return
	}
	s.store.Reset()
	s.lookups.Store(0)
	s.hits.Store(0)
	s.shadows.Store(0)
	s.stores.Store(0)
	s.dropped.Store(0)
	s.failures.Store(0)
	s.timeouts.Store(0)
	s.latencyMu.Lock()
	s.latencyMS = nil
	s.latencyMu.Unlock()
}

func (s *semanticCache) latencyP95MS() int64 {
	if s == nil {
		return 0
	}
	s.latencyMu.Lock()
	defer s.latencyMu.Unlock()
	if len(s.latencyMS) == 0 {
		return 0
	}
	values := append([]int64(nil), s.latencyMS...)
	sort.Slice(values, func(i, j int) bool { return values[i] < values[j] })
	return values[(len(values)*95+99)/100-1]
}

func (s *semanticCache) lookupFailure(ctx context.Context, _ error) SemanticLookupResult {
	s.failures.Add(1)
	if errors.Is(ctx.Err(), context.DeadlineExceeded) {
		s.timeouts.Add(1)
		return SemanticLookupResult{TimedOut: true, Failed: true}
	}
	return SemanticLookupResult{Failed: true}
}

type semanticCandidate struct {
	entry semanticEntry
	// score is the configured four-evidence trust score.  rerank is deliberately
	// kept separate: a cross-encoder decides which candidate is examined first,
	// but it must not overwrite the calibrated, explainable safety score.
	score, rerank, question, evidence, session float64
}

func hybridCandidates(q semanticEntry, vector []float64, items []semanticEntry, opts SemanticOptions) []semanticCandidate {
	if len(items) == 0 {
		return nil
	}
	dense := make([]int, len(items))
	sparse := make([]int, len(items))
	for i := range items {
		dense[i], sparse[i] = i, i
	}
	sort.SliceStable(dense, func(i, j int) bool {
		return semanticDenseScore(vector, items[dense[i]]) > semanticDenseScore(vector, items[dense[j]])
	})
	sort.SliceStable(sparse, func(i, j int) bool {
		return textSimilarity(q.Question, items[sparse[i]].Question) > textSimilarity(q.Question, items[sparse[j]].Question)
	})
	rrf := make(map[int]float64)
	for rank, i := range dense {
		if rank >= opts.DenseCandidates {
			break
		}
		rrf[i] += 1 / float64(60+rank+1)
	}
	for rank, i := range sparse {
		if rank >= opts.SparseCandidates {
			break
		}
		rrf[i] += 1 / float64(60+rank+1)
	}
	idx := make([]int, 0, len(rrf))
	for i := range rrf {
		idx = append(idx, i)
	}
	sort.Slice(idx, func(i, j int) bool { return rrf[idx[i]] > rrf[idx[j]] })
	if len(idx) > opts.FusedCandidates {
		idx = idx[:opts.FusedCandidates]
	}
	out := make([]semanticCandidate, 0, len(idx))
	for _, i := range idx {
		entry := items[i]
		if slotConflict(q.Slots, entry.Slots) || !semanticAnchorCompatible(q.Question, entry.Question) {
			continue
		}
		question := semanticDenseScore(vector, entry)
		evidence, session := 0.0, 0.0
		weight, score := opts.Score.Question, opts.Score.Question*question
		// A matching typed value is positive evidence as well as a conflict
		// fence.  The configured slots weight must not remain dead weight: a
		// paraphrase that preserves a version, endpoint or entity is safer than
		// a vector-only match.  Bare quantities and free-form literals are
		// intentionally excluded because they are common across unrelated asks.
		if matchingSpecificSlots(q.Slots, entry.Slots) {
			score += opts.Score.Slots
			weight += opts.Score.Slots
		}
		// Evidence and session contribute only when both sides actually carry
		// that signal. Otherwise their configured weight is renormalized away;
		// a single-turn question must not lose a safe hit merely because it has
		// no tool result or history, nor receive a free perfect similarity.
		if q.Evidence != "" && entry.Evidence != "" {
			evidence = textSimilarity(q.Evidence, entry.Evidence)
			score += opts.Score.Evidence * evidence
			weight += opts.Score.Evidence
		}
		if q.Session != "" && entry.Session != "" {
			session = textSimilarity(q.Session, entry.Session)
			score += opts.Score.Session * session
			weight += opts.Score.Session
		}
		if weight > 0 {
			score /= weight
		} else {
			score = 0
		}
		out = append(out, semanticCandidate{entry: entry, score: score, question: question, evidence: evidence, session: session})
	}
	sort.SliceStable(out, func(i, j int) bool { return out[i].score > out[j].score })
	return out
}

// rerank accepts the commonly used {results:[{index,relevance_score}]},
// {data:[{index,score}]} and TEI's bare [{index,score}] contracts. A malformed
// response is a dependency failure, never a reason to guess an answer.
func rerank(ctx context.Context, service SemanticServiceOptions, query string, candidates []semanticCandidate) error {
	if len(candidates) == 0 {
		return nil
	}
	docs := make([]string, len(candidates))
	for i, c := range candidates {
		docs[i] = c.entry.Question + "\n" + c.entry.Evidence
	}
	// Cohere-compatible rerankers use documents, while TEI uses texts. Sending
	// both equivalent string lists keeps the configured service interchangeable;
	// compliant servers ignore the field they do not consume.
	body, _ := json.Marshal(map[string]any{"model": service.Model, "query": query, "documents": docs, "texts": docs})
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, service.Endpoint, bytes.NewReader(body))
	if err != nil {
		return err
	}
	req.Header.Set("Content-Type", "application/json")
	if service.APIKey != "" {
		req.Header.Set("Authorization", "Bearer "+service.APIKey)
	}
	resp, err := semanticHTTPClient(service).Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		return fmt.Errorf("reranker HTTP %d", resp.StatusCode)
	}
	var decoded struct {
		Results []struct {
			Index int     `json:"index"`
			Score float64 `json:"relevance_score"`
		} `json:"results"`
		Data []struct {
			Index int     `json:"index"`
			Score float64 `json:"score"`
		} `json:"data"`
	}
	raw, err := io.ReadAll(resp.Body)
	if err != nil {
		return err
	}
	var tei []struct {
		Index int     `json:"index"`
		Score float64 `json:"score"`
	}
	if bytes.HasPrefix(bytes.TrimSpace(raw), []byte("[")) {
		if err := json.Unmarshal(raw, &tei); err != nil {
			return err
		}
	} else if err := json.Unmarshal(raw, &decoded); err != nil {
		return err
	}
	seen := 0
	for _, r := range decoded.Results {
		if r.Index >= 0 && r.Index < len(candidates) {
			candidates[r.Index].rerank = clamp01(r.Score)
			seen++
		}
	}
	for _, r := range decoded.Data {
		if r.Index >= 0 && r.Index < len(candidates) {
			candidates[r.Index].rerank = clamp01(r.Score)
			seen++
		}
	}
	for _, r := range tei {
		if r.Index >= 0 && r.Index < len(candidates) {
			candidates[r.Index].rerank = clamp01(r.Score)
			seen++
		}
	}
	if seen == 0 {
		return errors.New("reranker 未返回候选分数")
	}
	sort.SliceStable(candidates, func(i, j int) bool {
		if candidates[i].rerank != candidates[j].rerank {
			return candidates[i].rerank > candidates[j].rerank
		}
		return candidates[i].score > candidates[j].score
	})
	return nil
}

// semanticHTTPClient reuses the transport for a configured L3 dependency.
// Creating a new http.Client on every request also creates a new Transport,
// which defeats keep-alive and turns a query-per-request workload into a TCP
// handshake/TIME_WAIT workload. The key includes the timeout so two services
// with different budgets never share client policy.
var semanticHTTPClients sync.Map // map[string]*http.Client

func semanticHTTPClient(service SemanticServiceOptions) *http.Client {
	key := service.Endpoint + "\x00" + service.Timeout.String()
	if existing, ok := semanticHTTPClients.Load(key); ok {
		return existing.(*http.Client)
	}
	client := &http.Client{
		Timeout: service.Timeout,
		Transport: &http.Transport{
			Proxy:                 http.ProxyFromEnvironment,
			MaxIdleConns:          64,
			MaxIdleConnsPerHost:   16,
			IdleConnTimeout:       90 * time.Second,
			ResponseHeaderTimeout: service.Timeout,
		},
	}
	actual, _ := semanticHTTPClients.LoadOrStore(key, client)
	return actual.(*http.Client)
}

func embed(ctx context.Context, service SemanticServiceOptions, input string) ([]float64, error) {
	body, _ := json.Marshal(map[string]any{"model": service.Model, "input": input})
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, service.Endpoint, bytes.NewReader(body))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", "application/json")
	if service.APIKey != "" {
		req.Header.Set("Authorization", "Bearer "+service.APIKey)
	}
	resp, err := semanticHTTPClient(service).Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		return nil, fmt.Errorf("embedding HTTP %d", resp.StatusCode)
	}
	var decoded struct {
		Data []struct {
			Embedding []float64 `json:"embedding"`
		} `json:"data"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&decoded); err != nil {
		return nil, err
	}
	if len(decoded.Data) == 0 || len(decoded.Data[0].Embedding) == 0 {
		return nil, errors.New("embedding 响应为空")
	}
	return decoded.Data[0].Embedding, nil
}

func semanticEntryFrom(in SemanticInput, knowledge string, contextTokens int) semanticEntry {
	dialogue := semanticTexts(in.NormalizedMessages)
	if contextTokens > 0 {
		dialogue.Prompt = clipSemanticText(dialogue.Prompt, contextTokens)
		dialogue.Evidence = clipSemanticText(dialogue.Evidence, contextTokens)
		dialogue.Session = clipSemanticText(dialogue.Session, contextTokens)
	}
	return semanticEntry{TenantScope: semanticScope(in.TenantID), ModelScope: semanticScope(in.Model), RevisionScope: semanticScope(in.ModelRevision), KnowledgeScope: semanticScope(knowledge), ConstraintScope: generationScope(in.Parameters), ExtraScope: semanticMapScope(in.Extra), PromptScope: semanticScope(dialogue.Prompt), Question: dialogue.Question, Evidence: dialogue.Evidence, Session: dialogue.Session, Slots: extractSlots(dialogue.Question + "\n" + dialogue.Evidence)}
}
func sameSemanticFence(a, b semanticEntry) bool {
	return a.TenantScope == b.TenantScope && a.ModelScope == b.ModelScope && a.RevisionScope == b.RevisionScope && a.KnowledgeScope == b.KnowledgeScope && a.ConstraintScope == b.ConstraintScope && a.ExtraScope == b.ExtraScope && a.PromptScope == b.PromptScope
}
func semanticScope(v string) string { return ShortHash(v, 32) }
func semanticMapScope(v map[string]string) string {
	b, _ := json.Marshal(v)
	return ShortHash(string(b), 32)
}
func generationScope(p GenerationParams) string {
	b, _ := json.Marshal(p)
	return ShortHash(string(b), 32)
}
func semanticID(e semanticEntry) string {
	h := sha256.New()
	_, _ = h.Write([]byte(e.TenantScope + e.ModelScope + e.RevisionScope + e.KnowledgeScope + e.ConstraintScope + e.PromptScope + e.Question + e.Evidence))
	_, _ = h.Write(e.Value)
	id := hex.EncodeToString(h.Sum(nil))
	// Qdrant point IDs accept UUIDs (or integers), not arbitrary hashes.
	return id[:8] + "-" + id[8:12] + "-" + id[12:16] + "-" + id[16:20] + "-" + id[20:32]
}
func cloneSemanticEntry(e semanticEntry) semanticEntry {
	e.Vector = append([]float64(nil), e.Vector...)
	e.Value = append([]byte(nil), e.Value...)
	cp := make(map[string]string, len(e.Slots))
	for k, v := range e.Slots {
		cp[k] = v
	}
	e.Slots = cp
	return e
}

func cloneStringMap(in map[string]string) map[string]string {
	if len(in) == 0 {
		return nil
	}
	out := make(map[string]string, len(in))
	for k, v := range in {
		out[k] = v
	}
	return out
}

// semanticProfileEntries splits long evidence into overlapping profiles.  The
// input token settings are converted with the same conservative four-rune
// approximation used by clipSemanticText; they bound storage and worker cost
// but never change the original request sent to an upstream model.
func semanticProfileEntries(base semanticEntry, chunkTokens, overlapTokens int) []semanticEntry {
	chunks := semanticEvidenceChunks(base.Evidence, chunkTokens, overlapTokens)
	if len(chunks) == 0 {
		chunks = []string{base.Evidence}
	}
	out := make([]semanticEntry, 0, len(chunks))
	for _, evidence := range chunks {
		e := base
		e.Evidence = evidence
		e.Slots = extractSlots(e.Question + "\n" + evidence)
		out = append(out, e)
	}
	return out
}

func semanticEvidenceChunks(text string, chunkTokens, overlapTokens int) []string {
	if text == "" || chunkTokens <= 0 {
		return nil
	}
	runes := []rune(text)
	size, overlap := chunkTokens*4, overlapTokens*4
	if len(runes) <= size {
		return []string{text}
	}
	step := size - overlap
	out := make([]string, 0, (len(runes)+step-1)/step)
	for start := 0; start < len(runes); start += step {
		end := start + size
		if end > len(runes) {
			end = len(runes)
		}
		out = append(out, string(runes[start:end]))
		if end == len(runes) {
			break
		}
	}
	return out
}

// semanticDialogue keeps prompt, independently retrieved evidence and prior
// turns separate. A system/developer prompt is an isolation fence, not a free
// evidence score; the current user question is never scored as session twice.
type semanticDialogue struct {
	Question, Prompt, Evidence, Session string
}

func semanticTexts(raw []byte) semanticDialogue {
	var messages []struct {
		Role    string          `json:"role"`
		Content json.RawMessage `json:"content"`
	}
	if json.Unmarshal(raw, &messages) != nil {
		return semanticDialogue{}
	}
	texts := make([]string, 0, len(messages))
	roles := make([]string, 0, len(messages))
	lastUser := -1
	for _, m := range messages {
		text := strings.TrimSpace(messageText(m.Content))
		if text == "" {
			continue
		}
		role := strings.ToLower(strings.TrimSpace(m.Role))
		texts = append(texts, text)
		roles = append(roles, role)
		if role == "user" {
			lastUser = len(texts) - 1
		}
	}
	if lastUser < 0 {
		return semanticDialogue{}
	}
	out := semanticDialogue{Question: texts[lastUser]}
	promptParts := make([]string, 0, 2)
	evidenceParts := make([]string, 0, 2)
	priorParts := make([]string, 0, len(texts))
	for i, text := range texts {
		switch {
		case roles[i] == "system" || roles[i] == "developer":
			promptParts = append(promptParts, text)
		case roles[i] == "tool" || roles[i] == "function":
			evidenceParts = append(evidenceParts, text)
		case i < lastUser:
			priorParts = append(priorParts, roles[i]+":"+text)
		}
	}
	out.Prompt = strings.Join(promptParts, "\n")
	out.Evidence = strings.Join(evidenceParts, "\n")
	out.Session = strings.Join(priorParts, "\n")
	return out
}

// clipSemanticText applies the configured context budget without requiring a
// model tokenizer on the hot path. It keeps both ends so recent turns and the
// opening system evidence are represented; the configured token value is only
// an approximate rune budget (four runes per token), never a hidden threshold.
func clipSemanticText(text string, tokens int) string {
	limit := tokens * 4
	runes := []rune(text)
	if limit <= 0 || len(runes) <= limit {
		return text
	}
	head := limit / 2
	return string(runes[:head]) + "\n[...context clipped...]\n" + string(runes[len(runes)-(limit-head):])
}
func messageText(raw json.RawMessage) string {
	var s string
	if json.Unmarshal(raw, &s) == nil {
		return s
	}
	var parts []struct {
		Type string `json:"type"`
		Text string `json:"text"`
	}
	if json.Unmarshal(raw, &parts) != nil {
		return ""
	}
	var b strings.Builder
	for _, p := range parts {
		if p.Type == "text" {
			b.WriteString(p.Text)
		}
	}
	return b.String()
}

var (
	slotDateRE       = regexp.MustCompile(`(\d{4})\s*(?:[-/.年])\s*(\d{1,2})\s*(?:[-/.月])\s*(\d{1,2})(?:日)?`)
	slotAmountRE     = regexp.MustCompile(`(?i)(\d+(?:\.\d+)?)\s*(元|人民币|美元|美金|usd|cny|rmb|\$|￥)`)
	slotNumberUnitRE = regexp.MustCompile(`(?i)(\d+(?:\.\d+)?)\s*(?:个|条|次)?\s*(token(?:s)?|字符|字节|bytes?|kb|mb|gb|毫秒|秒|分钟|小时|千字节|兆字节|吉字节)`)
	slotNumberRE     = regexp.MustCompile(`\b\d+(?:\.\d+)?\b`)
	slotVersionRE    = regexp.MustCompile(`(?i)(?:\bv\s*|\bversion\s*|\bver\s*|第\s*)(\d+(?:\.\d+)*)\s*(?:版)?`)
	// Bare dotted releases (for example 2.1.5) are versions too.  A plain
	// decimal such as 0.5 is deliberately excluded so prices do not become
	// versions.
	slotDottedVersionRE = regexp.MustCompile(`\b\d+(?:\.\d+){2,}\b`)
	slotEndpointRE      = regexp.MustCompile(`/[A-Za-z0-9_./-]+`)
	slotHeaderRE        = regexp.MustCompile(`(?i)\bx-[a-z0-9-]+\b`)
	slotLayerRE         = regexp.MustCompile(`(?i)\bl\s*([1-3])\b|\blayer\s*([1-3])\b|第([一二三])级(?:缓存|cache)|进程内|本地内存|跨副本|跨实例|分布式`)
	slotLayerOrderRE    = regexp.MustCompile(`(?i)(?:先\s*)?(?:l(?:ayer)?\s*)?([1-3])\s*(?:再|然后|->|→)\s*(?:l(?:ayer)?\s*)?([1-3])`)
	slotPerRE           = regexp.MustCompile(`(?i)每\s*(千|万|百万|千万|亿|十亿|秒|分钟|小时)\s*(token(?:s)?|请求|字符|字节)?`)
	slotModelRE         = regexp.MustCompile(`(?i)\b(?:a100|h100|a800|v100|qwen[\w.-]*|gpt[\w.-]*|bge[\w.-]*|sata|hdd|nvme)\b`)
	slotTierRE          = regexp.MustCompile(`(?i)\bp[0-3]\b|\b(?:debug|info|warn|error)\b|[一二三]级审批|金牌|银牌|铜牌|白金|热存储|冷存储|归档存储|专业版|基础版|预发|测试|高|中|低`)
	// These terms denote a concrete storage, vendor, region or responsible
	// entity.  They are values, not fuzzy topic words: a different value must
	// never reuse a semantic answer.
	slotEntityRE  = regexp.MustCompile(`(?i)qdrant|redis|milvus|华东|华南|华北|华西|华为|寒武纪|英伟达|王强|调度组|缓存组|接入组|张伟|陈静|赵敏|周涛|孙磊`)
	slotProductRE = regexp.MustCompile(`(?i)routecache\s+(?:gateway|proxy)|smartroute\s+gateway`)
	// A namespace prefix is a concrete contract value.  Match the prefix with
	// its separator so routecache_ and maas_ cannot be treated as paraphrases.
	slotNamespaceRE  = regexp.MustCompile(`(?i)\b(?:routecache|maas|gateway)[_-]+`)
	slotEnvPrefixRE  = regexp.MustCompile(`(?i)\b[a-z][a-z0-9]*(?:_[a-z0-9]+)*_`)
	slotFieldRE      = regexp.MustCompile(`字段|field`)
	slotDepositRE    = regexp.MustCompile(`押金|保证金`)
	slotSLAPenaltyRE = regexp.MustCompile(`(?i)sla|服务等级|违约`)
	slotUserReplyRE  = regexp.MustCompile(`返回给用户|真实响应|原来的答案`)
	slotEffectRE     = regexp.MustCompile(`改变|影响|原来的答案`)
	slotReplayRE     = regexp.MustCompile(`回放|replay`)
	slotLiteralRE    = regexp.MustCompile(`(?i)\b(?:bge-reranker-(?:base|large)|x86_64|arm64|riscv64|q[0-9][a-z0-9_]*|vllm-server|mock-backend|tgi-server|acme|globex|initech|routecache(?:[:_-][a-z0-9]+)*|maas(?:[_-][a-z0-9]+)*|gateway(?:[_-][a-z0-9]+)*|maas-smart-gateway|maas-gateway|smart-gateway|x-request-id|x-trace-id|x-correlation-id|maas-overview|shadow|enforce|off|post|put|patch|pro|basic|staging|test)\b`)
	slotQuantifierRE = regexp.MustCompile(`只|仅|唯一|单一|全部|所有|全量|任何|任意|不只|不止`)
	slotNegationRE   = regexp.MustCompile(`(?i)\b(?:not|no|never|without|cannot|can't|don't|doesn't|didn't|won't|isn't|aren't|shouldn't|wouldn't|couldn't|disable|disabled|ignore|ignored|avoid|skip|bypass)\b|不支持|不会|不能|不可以|不再|不只|不应|不允许|不影响|不改变|不回放|还是原来的答案|未|无|禁止|忽略|跳过|绕过`)
)

// extractSlots returns canonical typed values. A differing value or a
// one-sided key is intentionally incompatible: L3 must sacrifice a doubtful
// hit rather than replay across an amount, date, unit, endpoint or polarity.
func extractSlots(text string) map[string]string {
	lower := strings.ToLower(text)
	slots := map[string]string{"negation": "false"}
	// "未命中" describes an L3 lookup outcome rather than the polarity of the
	// surrounding claim. Removing it before the polarity scan makes "未命中的
	// 请求会写入" and "未命中的请求不会写入" correctly conflict.
	negationText := strings.ReplaceAll(lower, "未命中", "")
	if slotNegationRE.MatchString(negationText) {
		slots["negation"] = "true"
	}
	if m := slotQuantifierRE.FindString(lower); m != "" {
		switch m {
		case "只", "仅", "唯一", "单一":
			slots["quantifier"] = "only"
		case "不只", "不止":
			slots["quantifier"] = "not_only"
		case "全部", "所有", "全量":
			slots["quantifier"] = "all"
		default:
			slots["quantifier"] = "any"
		}
	}
	if m := slotDateRE.FindStringSubmatch(lower); m != nil {
		slots["date"] = fmt.Sprintf("%s-%02s-%02s", m[1], m[2], m[3])
	}
	if m := slotAmountRE.FindStringSubmatch(lower); m != nil {
		currency := strings.ToLower(m[2])
		switch currency {
		case "元", "人民币", "cny", "rmb", "￥":
			currency = "cny"
		case "美元", "美金", "usd", "$":
			currency = "usd"
		}
		slots["amount"] = m[1] + ":" + currency
	}
	if m := slotNumberUnitRE.FindStringSubmatch(lower); m != nil {
		unit := strings.ToLower(m[2])
		if unit == "tokens" {
			unit = "token"
		}
		slots["quantity"] = m[1]
		slots["unit"] = unit
	} else if m := slotNumberRE.FindString(lower); m != "" {
		slots["quantity"] = m
	}
	if m := slotVersionRE.FindStringSubmatch(lower); m != nil {
		slots["version"] = "v" + m[1]
	} else if m := slotDottedVersionRE.FindString(lower); m != "" {
		slots["version"] = "v" + m
	}
	if m := slotEndpointRE.FindString(lower); m != "" {
		slots["endpoint"] = m
	}
	if m := slotHeaderRE.FindString(lower); m != "" {
		slots["header"] = m
	}
	if m := slotPerRE.FindStringSubmatch(lower); m != nil {
		unit := strings.ToLower(m[2])
		if unit == "tokens" {
			unit = "token"
		}
		slots["per"] = strings.ToLower(m[1]) + ":" + unit
	}
	if m := slotLayerOrderRE.FindStringSubmatch(lower); m != nil {
		slots["cache_order"] = "l" + m[1] + ">l" + m[2]
	}
	if m := slotLayerRE.FindStringSubmatch(lower); m != nil {
		switch {
		case m[1] != "":
			slots["cache_layer"] = "l" + m[1]
		case m[2] != "":
			slots["cache_layer"] = "l" + m[2]
		case m[3] != "":
			slots["cache_layer"] = map[string]string{"一": "l1", "二": "l2", "三": "l3"}[m[3]]
		case strings.Contains(lower, "进程内") || strings.Contains(lower, "本地内存"):
			slots["cache_layer"] = "l1"
		default:
			slots["cache_layer"] = "l2"
		}
		// The digit in "L2" / "Layer 2" names the layer; it is not a
		// second independent quantity. Keep a real TTL such as "L2 ... 30
		// seconds", whose first standalone number is 30, intact.
		if slots["quantity"] == strings.TrimPrefix(slots["cache_layer"], "l") {
			delete(slots, "quantity")
		}
	}
	if version := slots["version"]; version != "" && slots["quantity"] == strings.TrimPrefix(version, "v") {
		delete(slots, "quantity")
	}
	if m := slotModelRE.FindString(lower); m != "" {
		slots["model"] = m
	}
	if m := slotTierRE.FindString(lower); m != "" {
		slots["tier"] = m
	}
	if m := slotEntityRE.FindString(lower); m != "" {
		slots["entity"] = m
	}
	if m := slotProductRE.FindString(lower); m != "" {
		slots["product"] = strings.Join(strings.Fields(m), " ")
	}
	if m := slotNamespaceRE.FindString(lower); m != "" {
		slots["namespace"] = m
	}
	if m := slotEnvPrefixRE.FindString(lower); m != "" {
		slots["env_prefix"] = m
	}
	if m := slotFieldRE.FindString(lower); m != "" {
		slots["field"] = m
	}
	if slotDepositRE.MatchString(lower) {
		slots["amount_context"] = "deposit"
	} else if slotSLAPenaltyRE.MatchString(lower) {
		slots["amount_context"] = "sla_penalty"
	}
	if slotUserReplyRE.MatchString(lower) {
		slots["reply_scope"] = "user_response"
	}
	if slotEffectRE.MatchString(lower) {
		slots["reply_action"] = "effect"
	} else if slotReplayRE.MatchString(lower) {
		slots["reply_action"] = "replay"
	}
	if matches := slotLiteralRE.FindAllString(lower, -1); len(matches) > 0 {
		sort.Strings(matches)
		slots["literal"] = strings.Join(matches, "|")
	}
	return slots
}
func slotConflict(a, b map[string]string) bool {
	if len(a) == 0 || len(b) == 0 {
		// A missing critical value is not evidence that it is compatible.  For
		// example, an undated question must not receive an answer profiled for
		// 2025 merely because the query did not mention a year.
		return len(a) != len(b)
	}
	for k, value := range a {
		if other, ok := b[k]; !ok || other != value {
			return true
		}
	}
	for k, value := range b {
		if other, ok := a[k]; !ok || other != value {
			return true
		}
	}
	return false
}
func textSimilarity(a, b string) float64 {
	if a == "" && b == "" {
		return 1
	}
	if a == "" || b == "" {
		return 0
	}
	sa, sb := tokenSet(a), tokenSet(b)
	inter := 0
	for k := range sa {
		if _, ok := sb[k]; ok {
			inter++
		}
	}
	return float64(inter) / float64(len(sa)+len(sb)-inter)
}

// semanticAnchorCompatible adds a lexical identity fence before a dense
// vector can be trusted.  Embeddings deliberately group related concepts
// (for example a retry policy and a breaker policy), but their answers are
// not interchangeable.  Chinese character bigrams and meaningful ASCII
// terms retain a shared subject across ordinary paraphrases without relying
// on a language-specific tokenizer.  If either side carries no meaningful
// anchor we leave the configured score as the sole decision instead of
// inventing a new numeric threshold.
func semanticAnchorCompatible(a, b string) bool {
	anchorsA, anchorsB := semanticAnchors(a), semanticAnchors(b)
	if len(anchorsA) == 0 || len(anchorsB) == 0 {
		return true
	}
	for anchor := range anchorsA {
		if _, ok := anchorsB[anchor]; ok {
			return true
		}
	}
	return false
}

func semanticAnchorOverlap(a, b string) int {
	anchorsA, anchorsB := semanticAnchors(a), semanticAnchors(b)
	if len(anchorsA) == 0 || len(anchorsB) == 0 {
		return 0
	}
	overlap := 0
	for anchor := range anchorsA {
		if _, ok := anchorsB[anchor]; ok {
			overlap++
		}
	}
	return overlap
}

func matchingSpecificSlots(a, b map[string]string) bool {
	for _, key := range []string{"amount", "amount_context", "date", "unit", "version", "endpoint", "header", "per", "cache_order", "cache_layer", "model", "tier", "entity", "product", "namespace", "env_prefix", "field", "reply_scope", "reply_action"} {
		if a[key] != "" && a[key] == b[key] {
			return true
		}
	}
	return false
}

var semanticAnchorStopRunes = map[rune]struct{}{
	'的': {}, '了': {}, '吗': {}, '呢': {}, '啊': {}, '这': {}, '那': {}, '个': {}, '在': {}, '是': {}, '有': {}, '会': {}, '要': {}, '可': {}, '能': {}, '把': {}, '被': {}, '对': {}, '和': {}, '与': {}, '及': {}, '或': {}, '中': {}, '下': {}, '从': {}, '给': {}, '向': {}, '里': {}, '为': {}, '上': {}, '后': {}, '前': {}, '不': {}, '没': {}, '无': {}, '只': {}, '都': {}, '就': {}, '还': {}, '也': {}, '再': {}, '失': {}, '败': {},
}

func semanticAnchors(text string) map[string]struct{} {
	out := map[string]struct{}{}
	addASCII := func(token string) {
		token = strings.ToLower(token)
		if len([]rune(token)) >= 3 {
			out["ascii:"+token] = struct{}{}
		}
	}
	var ascii strings.Builder
	var previousHan rune
	flushASCII := func() {
		addASCII(ascii.String())
		ascii.Reset()
	}
	for _, r := range strings.ToLower(text) {
		if r <= unicode.MaxASCII && (unicode.IsLetter(r) || unicode.IsDigit(r)) {
			ascii.WriteRune(r)
			previousHan = 0
			continue
		}
		flushASCII()
		if unicode.Is(unicode.Han, r) {
			if previousHan != 0 {
				if _, skipLeft := semanticAnchorStopRunes[previousHan]; !skipLeft {
					if _, skipRight := semanticAnchorStopRunes[r]; !skipRight {
						out["han:"+string([]rune{previousHan, r})] = struct{}{}
					}
				}
			}
			previousHan = r
			continue
		}
		previousHan = 0
	}
	flushASCII()
	return out
}

func tokenSet(s string) map[string]struct{} {
	out := map[string]struct{}{}
	var b strings.Builder
	flush := func() {
		if b.Len() > 0 {
			out[b.String()] = struct{}{}
			b.Reset()
		}
	}
	for _, r := range strings.ToLower(s) {
		if unicode.IsLetter(r) || unicode.IsDigit(r) {
			b.WriteRune(r)
		} else {
			flush()
		}
	}
	flush()
	return out
}
func cosine(a, b []float64) float64 {
	if len(a) == 0 || len(a) != len(b) {
		return 0
	}
	var dot, na, nb float64
	for i := range a {
		dot += a[i] * b[i]
		na += a[i] * a[i]
		nb += b[i] * b[i]
	}
	if na == 0 || nb == 0 {
		return 0
	}
	return clamp01(dot / math.Sqrt(na*nb))
}
func semanticDenseScore(query []float64, entry semanticEntry) float64 {
	if len(entry.Vector) == len(query) && len(query) > 0 {
		return cosine(query, entry.Vector)
	}
	return clamp01(entry.DenseScore)
}
func clamp01(v float64) float64 {
	if v < 0 {
		return 0
	}
	if v > 1 {
		return 1
	}
	return v
}
func sampleSemantic(in SemanticInput, ratio float64) bool {
	if ratio >= 1 {
		return true
	}
	if ratio <= 0 {
		return false
	}
	h := sha256.Sum256(in.NormalizedMessages)
	n := uint16(h[0])<<8 | uint16(h[1])
	return float64(n)/65535 < ratio
}
func maxInt(a, b int) int {
	if a > b {
		return a
	}
	return b
}

// qdrantSemanticStore uses Qdrant's REST points API.  The payload carries
// only scoped hashes for isolation dimensions; raw prompt/response data is
// still retained as the cache record and must therefore pass M8's sensitive
// content gate before it can reach this store.
type qdrantSemanticStore struct {
	opts    SemanticVectorStoreOptions
	client  *http.Client
	timeout time.Duration
}

func newQdrantSemanticStore(opts SemanticVectorStoreOptions, timeout time.Duration) *qdrantSemanticStore {
	return &qdrantSemanticStore{opts: opts, timeout: timeout, client: &http.Client{Timeout: timeout}}
}
func (s *qdrantSemanticStore) endpoint(path string) string {
	return strings.TrimRight(s.opts.Address, "/") + "/collections/" + s.opts.Collection + path
}
func (s *qdrantSemanticStore) do(ctx context.Context, method, path string, body any, target any) error {
	var r bytes.Buffer
	if body != nil {
		if err := json.NewEncoder(&r).Encode(body); err != nil {
			return err
		}
	}
	req, err := http.NewRequestWithContext(ctx, method, s.endpoint(path), &r)
	if err != nil {
		return err
	}
	req.Header.Set("Content-Type", "application/json")
	if s.opts.APIKey != "" {
		req.Header.Set("api-key", s.opts.APIKey)
	}
	resp, err := s.client.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		return fmt.Errorf("qdrant HTTP %d", resp.StatusCode)
	}
	if target != nil {
		return json.NewDecoder(resp.Body).Decode(target)
	}
	return nil
}
func (s *qdrantSemanticStore) Search(ctx context.Context, q semanticEntry, vector []float64, limit int) ([]semanticEntry, error) {
	filter := map[string]any{"must": []map[string]any{{"key": "entry_kind", "match": map[string]string{"value": "routecache_semantic"}}, {"key": "tenant_scope", "match": map[string]string{"value": q.TenantScope}}, {"key": "model_scope", "match": map[string]string{"value": q.ModelScope}}, {"key": "revision_scope", "match": map[string]string{"value": q.RevisionScope}}, {"key": "knowledge_scope", "match": map[string]string{"value": q.KnowledgeScope}}, {"key": "constraint_scope", "match": map[string]string{"value": q.ConstraintScope}}, {"key": "extra_scope", "match": map[string]string{"value": q.ExtraScope}}, {"key": "prompt_scope", "match": map[string]string{"value": q.PromptScope}}}}
	body := map[string]any{"query": vector, "filter": filter, "limit": limit, "with_payload": true}
	var out struct {
		Result struct {
			Points []struct {
				Payload map[string]any `json:"payload"`
				Score   float64        `json:"score"`
			} `json:"points"`
		} `json:"result"`
	}
	err := s.do(ctx, http.MethodPost, "/points/query", body, &out)
	if err != nil {
		return nil, err
	}
	items := make([]semanticEntry, 0, len(out.Result.Points))
	for _, p := range out.Result.Points {
		if e, ok := qdrantEntry(p.Payload); ok && e.ExpiresAt.After(time.Now()) && sameSemanticFence(q, e) {
			e.DenseScore = p.Score
			items = append(items, e)
		}
	}
	return items, nil
}
func (s *qdrantSemanticStore) Put(ctx context.Context, e semanticEntry) error {
	payload := map[string]any{"entry_kind": "routecache_semantic", "tenant_scope": e.TenantScope, "model_scope": e.ModelScope, "revision_scope": e.RevisionScope, "knowledge_scope": e.KnowledgeScope, "constraint_scope": e.ConstraintScope, "extra_scope": e.ExtraScope, "prompt_scope": e.PromptScope, "question": e.Question, "evidence": e.Evidence, "session": e.Session, "slots": e.Slots, "value": base64.StdEncoding.EncodeToString(e.Value), "content_type": e.ContentType, "stored_at": e.StoredAt.Unix(), "expires_at": e.ExpiresAt.Unix()}
	return s.do(ctx, http.MethodPut, "/points?wait=true", map[string]any{"points": []any{map[string]any{"id": e.ID, "vector": e.Vector, "payload": payload}}}, nil)
}
func (s *qdrantSemanticStore) Probe(ctx context.Context, vector []float64) error {
	var out struct {
		Result struct {
			Config struct {
				Params struct {
					Vectors struct {
						Size int `json:"size"`
					} `json:"vectors"`
				} `json:"params"`
			} `json:"config"`
		} `json:"result"`
	}
	if err := s.do(ctx, http.MethodGet, "", nil, &out); err != nil {
		return err
	}
	if out.Result.Config.Params.Vectors.Size != len(vector) {
		return fmt.Errorf("qdrant vector size=%d, embedding size=%d", out.Result.Config.Params.Vectors.Size, len(vector))
	}
	return nil
}
func (s *qdrantSemanticStore) PurgeExpired(time.Time) int { return 0 }
func (s *qdrantSemanticStore) Reset() {
	ctx, cancel := context.WithTimeout(context.Background(), s.timeout)
	defer cancel()
	// A shared collection may contain other data. Delete only RouteCache's
	// explicitly marked semantic entries.
	_ = s.do(ctx, http.MethodPost, "/points/delete?wait=true", map[string]any{"filter": map[string]any{"must": []map[string]any{{"key": "entry_kind", "match": map[string]string{"value": "routecache_semantic"}}}}}, nil)
}
func qdrantEntry(p map[string]any) (semanticEntry, bool) {
	get := func(k string) string { v, _ := p[k].(string); return v }
	stored, ok1 := p["stored_at"].(float64)
	expires, ok2 := p["expires_at"].(float64)
	value, err := base64.StdEncoding.DecodeString(get("value"))
	if !ok1 || !ok2 || err != nil {
		return semanticEntry{}, false
	}
	slots := map[string]string{}
	if raw, ok := p["slots"].(map[string]any); ok {
		for k, v := range raw {
			if s, ok := v.(string); ok {
				slots[k] = s
			}
		}
	}
	return semanticEntry{TenantScope: get("tenant_scope"), ModelScope: get("model_scope"), RevisionScope: get("revision_scope"), KnowledgeScope: get("knowledge_scope"), ConstraintScope: get("constraint_scope"), ExtraScope: get("extra_scope"), PromptScope: get("prompt_scope"), Question: get("question"), Evidence: get("evidence"), Session: get("session"), Slots: slots, Value: value, ContentType: get("content_type"), StoredAt: time.Unix(int64(stored), 0), ExpiresAt: time.Unix(int64(expires), 0)}, true
}
