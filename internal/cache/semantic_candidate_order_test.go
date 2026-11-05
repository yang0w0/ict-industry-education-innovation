package cache

import (
	"math/rand"
	"reflect"
	"testing"
)

func TestSemanticCandidateOrderStableAcrossShuffledMapPools(t *testing.T) {
	q := semanticEntry{Question: "alpha beta gamma", Evidence: "stable evidence"}
	base := []semanticEntry{
		{ID: "zeta", Question: "alpha", Evidence: q.Evidence, DenseScore: .9, Value: []byte("first answer")},
		{ID: "alpha", Question: "alpha beta", Evidence: q.Evidence, DenseScore: .8, Value: []byte("competing answer")},
		{ID: "irrelevant", Question: "unrelated", Evidence: q.Evidence, DenseScore: .1, Value: []byte("third answer")},
	}
	// The top two have reversed dense/lexical ranks, hence equal RRF.
	// Equal evidence gives independently equal semantic scores.
	if !(textSimilarity(q.Question, base[1].Question) > textSimilarity(q.Question, base[0].Question)) {
		t.Fatal("fixture must reverse the dense and lexical ranks")
	}
	opts := SemanticOptions{DenseCandidates: 3, SparseCandidates: 3, FusedCandidates: 2, RerankCandidates: 2,
		Score: SemanticScoreOptions{Evidence: 1}}
	for _, fused := range []int{1, 2} {
		opts.FusedCandidates = fused
		wantIDs := []string{"alpha", "zeta"}[:fused]
		wantDocuments := []string{base[1].Question + "\n" + q.Evidence, base[0].Question + "\n" + q.Evidence}[:fused]
		checkSemanticShuffledBatch(t, q, base, opts, wantIDs, wantDocuments)
	}
}

func TestSemanticCandidateOrderUsesIDOnlyForEqualScores(t *testing.T) {
	q := semanticEntry{Question: "alpha beta gamma", Evidence: "stable evidence"}
	base := []semanticEntry{
		{ID: "zeta", Question: "alpha beta", Evidence: q.Evidence, DenseScore: .9, Value: []byte("first answer")},
		{ID: "alpha", Question: "alpha", Evidence: q.Evidence, DenseScore: .8, Value: []byte("competing answer")},
	}
	// Both primary ranks prefer zeta. Equal semantic evidence must still
	// produce an ID-stable batch; unequal primary scores must retain zeta.
	for _, tc := range []struct {
		name  string
		fused int
		score SemanticScoreOptions
		ids   []string
	}{
		{"semantic_tie", 2, SemanticScoreOptions{Evidence: 1}, []string{"alpha", "zeta"}},
		{"unequal_rrf", 1, SemanticScoreOptions{Evidence: 1}, []string{"zeta"}},
		{"unequal_semantic", 2, SemanticScoreOptions{Question: 1}, []string{"zeta", "alpha"}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			opts := SemanticOptions{DenseCandidates: 2, SparseCandidates: 2, FusedCandidates: tc.fused, RerankCandidates: 2, Score: tc.score}
			documents := make([]string, len(tc.ids))
			for i, id := range tc.ids {
				for _, entry := range base {
					if entry.ID == id {
						documents[i] = entry.Question + "\n" + entry.Evidence
					}
				}
			}
			checkSemanticShuffledBatch(t, q, base, opts, tc.ids, documents)
		})
	}
}

func checkSemanticShuffledBatch(t *testing.T, q semanticEntry, base []semanticEntry, opts SemanticOptions, wantIDs, wantDocuments []string) {
	t.Helper()
	rng := rand.New(rand.NewSource(17))
	for iteration := 0; iteration < 128; iteration++ {
		pool := make(map[string]semanticEntry, len(base))
		for _, i := range rng.Perm(len(base)) {
			pool[base[i].ID] = base[i]
		}
		items := make([]semanticEntry, 0, len(pool))
		for _, entry := range pool {
			items = append(items, entry)
		}
		rng.Shuffle(len(items), func(i, j int) { items[i], items[j] = items[j], items[i] })
		before := append([]semanticEntry(nil), items...)
		candidates, tally := hybridCandidates(q, nil, items, opts)
		if tally != [semanticReasonCount]int{} {
			t.Fatalf("iteration %d: unexpected slot rejection: %v", iteration, tally)
		}
		batch := shortlistForRerank(candidates, opts.RerankCandidates)
		ids, documents := make([]string, len(batch)), make([]string, len(batch))
		for i, candidate := range batch {
			ids[i] = candidate.entry.ID
			documents[i] = candidate.entry.Question + "\n" + candidate.entry.Evidence
		}
		if !reflect.DeepEqual(ids, wantIDs) || !reflect.DeepEqual(documents, wantDocuments) {
			t.Fatalf("iteration %d: ordered batch = %v / %v, want %v / %v", iteration, ids, documents, wantIDs, wantDocuments)
		}
		if !reflect.DeepEqual(items, before) {
			t.Fatalf("iteration %d: input entries were changed", iteration)
		}
	}
}
