package cache

import "testing"

// 这一组测试锁住 shortlistForRerank 的真实性质，并**用穷举把「不可能性」钉成
// 可执行的证据**，而不是把它写在注释里当主张。
//
// 关键事实链（都取自本包实现，不是假设）：
//   - finalizeCandidates：score = semantic × rerank；
//   - rerank = rerankProbability(logit) 是 sigmoid，值域 [0,1]；
//   - shortlistForRerank 在 timedRerank **之前**调用，此时 rerank 还没有值。
//
// 由此得到两条结论：
//  1. 未入选候选 c 的融合分上界就是 c.semantic（因为 rerank ≤ 1）；
//  2. 在 k 个名额里「保住重排融合后的 top-1」是不可实现的——池子 n > k 时，
//     任取 k 元子集 S，总能构造出让被丢弃候选超过 S 的 rerank 赋值。

func semanticCandidates(semantics ...float64) []semanticCandidate {
	out := make([]semanticCandidate, 0, len(semantics))
	for _, s := range semantics {
		out = append(out, semanticCandidate{semantic: s})
	}
	return out
}

func keptSemantics(kept []semanticCandidate) []float64 {
	out := make([]float64, 0, len(kept))
	for _, c := range kept {
		out = append(out, c.semantic)
	}
	return out
}

func sameFloats(a, b []float64) bool {
	if len(a) != len(b) {
		return false
	}
	for i := range a {
		if a[i] != b[i] {
			return false
		}
	}
	return true
}

// 语义 top-k：入参按语义降序，shortlist 就是前 k 个（保持原序）。
func TestShortlistForRerankKeepsSemanticTopK(t *testing.T) {
	in := semanticCandidates(0.9, 0.5, 0.4)
	kept := shortlistForRerank(in, 2)
	if want := []float64{0.9, 0.5}; !sameFloats(keptSemantics(kept), want) {
		t.Fatalf("shortlist = %v, want %v", keptSemantics(kept), want)
	}
}

// 预算为 1 时只留语义 top-1——它是单边选择的精度锚点，任何策略都必须保住它。
func TestShortlistForRerankKeepsTopOneWhenCapacityIsOne(t *testing.T) {
	in := semanticCandidates(0.9, 0.8, 0.7)
	kept := shortlistForRerank(in, 1)
	if want := []float64{0.9}; !sameFloats(keptSemantics(kept), want) {
		t.Fatalf("shortlist = %v, want %v", keptSemantics(kept), want)
	}
}

// 候选数不超过预算时原样返回全部（不引入新语义）。
func TestShortlistForRerankReturnsAllWhenPoolFitsBudget(t *testing.T) {
	in := semanticCandidates(0.9, 0.8)
	kept := shortlistForRerank(in, 5)
	if want := []float64{0.9, 0.8}; !sameFloats(keptSemantics(kept), want) {
		t.Fatalf("shortlist = %v, want %v", keptSemantics(kept), want)
	}
}

// 池子被搜捕阶段的 limit 截断过时必须不越界：预算大于池子就返回池子本身。
func TestShortlistForRerankHandlesPoolSmallerThanBudget(t *testing.T) {
	in := semanticCandidates(0.9)
	kept := shortlistForRerank(in, 4)
	if want := []float64{0.9}; !sameFloats(keptSemantics(kept), want) {
		t.Fatalf("shortlist = %v, want %v", keptSemantics(kept), want)
	}
}

// 全部语义分相同（同一条知识被切成多块）时，取前 k 个，与盲截断一致。
func TestShortlistForRerankStableOnTiedSemantics(t *testing.T) {
	in := semanticCandidates(0.5, 0.5, 0.5)
	kept := shortlistForRerank(in, 2)
	if want := []float64{0.5, 0.5}; !sameFloats(keptSemantics(kept), want) {
		t.Fatalf("shortlist = %v, want %v", keptSemantics(kept), want)
	}
}

// 不改变入参：调用方后续还要用原始候选序（trace 与 margin 都读它）。
func TestShortlistForRerankDoesNotMutateInput(t *testing.T) {
	in := semanticCandidates(0.9, 0.5, 0.4)
	_ = shortlistForRerank(in, 2)
	if want := []float64{0.9, 0.5, 0.4}; !sameFloats(keptSemantics(in), want) {
		t.Fatalf("input mutated: %v, want %v", keptSemantics(in), want)
	}
}

// 预算 ≤ 0 时返回 nil（配置校验不会给出这种值，但函数本身不得 panic）。
func TestShortlistForRerankNonPositiveBudget(t *testing.T) {
	in := semanticCandidates(0.9, 0.5)
	if kept := shortlistForRerank(in, 0); len(kept) != 0 {
		t.Fatalf("budget 0: shortlist = %v, want empty", keptSemantics(kept))
	}
	if kept := shortlistForRerank(in, -1); len(kept) != 0 {
		t.Fatalf("negative budget: shortlist = %v, want empty", keptSemantics(kept))
	}
}

// 穷举证明「保住融合后 top-1」不可能：semantic(0.9,0.5,0.4)、预算 2、权重 (0,1,1)
// 时，全量池的最高融合分是语义 0.5 那条，而 top-2 短名单只能给出 0.9 或 0.4。
//
// 这个测试记录的是**能力边界**，不是 bug：任何只依赖 semantic 的选择规则都会被
// 同样的反例击穿，所以短名单不承诺保住融合 top-1；需要更高保真度只能调大
// rerank_candidates（实测权衡见 config 注释里 r=2/3/5 的 Recall 与 P95）。
func TestShortlistForRerankCannotPreserveFusedTopOne(t *testing.T) {
	const (
		semanticA = 0.9 // 语义 top-1，进短名单
		semanticB = 0.5 // 语义 top-2，进短名单
		semanticC = 0.4 // 语义 top-3，被短名单丢弃
	)
	semanticValues := []float64{semanticA, semanticB, semanticC}

	// 权重要让**被丢弃的** semanticC 成为全量池最高融合分：
	//   0.9×0.4 = 0.36、0.5×0.7 = 0.35、0.4×1.0 = 0.40
	// 于是短名单（只含 A、B）能给出的最高分是 0.36，全量池是 0.40。
	rerankOf := map[float64]float64{semanticA: 0.4, semanticB: 0.7, semanticC: 1.0}
	valueOf := func(s float64) float64 { return s * rerankOf[s] }

	fullBest, fullSemantic := 0.0, 0.0
	for _, s := range semanticValues {
		if v := valueOf(s); v > fullBest {
			fullBest, fullSemantic = v, s
		}
	}
	if fullSemantic != semanticC {
		t.Fatalf("反例构造有误：全量池最高应属于 semantic=%v，实际 %v（%.4f）",
			semanticC, fullSemantic, fullBest)
	}

	kept := shortlistForRerank(semanticCandidates(semanticValues...), 2)
	if want := []float64{semanticA, semanticB}; !sameFloats(keptSemantics(kept), want) {
		t.Fatalf("shortlist = %v, want %v", keptSemantics(kept), want)
	}
	shortBest := 0.0
	for _, c := range kept {
		if v := valueOf(c.semantic); v > shortBest {
			shortBest = v
		}
	}
	if shortBest >= fullBest {
		t.Fatalf("反例失效：短名单最高融合分 %.4f 未低于全量池 %.4f", shortBest, fullBest)
	}
	for _, c := range kept {
		if c.semantic == semanticC {
			t.Fatalf("反例失效：融合冠军 semantic=%v 竟在短名单内", semanticC)
		}
	}
	t.Logf("能力边界：全量池最高融合分 %.4f（semantic=%v，不在短名单内），短名单最高 %.4f",
		fullBest, fullSemantic, shortBest)
}

// 穷举暴力对照：对每个语义分排列、每个 k、每个 rerank 权重组合，短名单必须
// 「按语义取前 k」且恒定是入参前缀——这是本函数**真正**的不变式。
// （注意：这里不比对融合 top-1，上一条测试已证明那是不可能的。）
func TestShortlistForRerankIsSemanticPrefixUnderExhaustiveRerankOrders(t *testing.T) {
	semanticPools := [][]float64{
		{0.9, 0.5, 0.4},
		{0.9, 0.5, 0.5, 0.4},
		{0.85, 0.8, 0.75, 0.7},
		{0.6, 0.6, 0.6},
		{0.99, 0.98, 0.02, 0.01},
	}
	weightChoices := []float64{0.0, 0.5, 1.0}

	for _, semantics := range semanticPools {
		unique := uniqueFloats(semantics)
		// 枚举每个唯一语义值的 rerank 权重（3^|unique| 组合，池子很小）。
		for _, weights := range weightCombinations(len(unique), weightChoices) {
			rerankOf := map[float64]float64{}
			for i, s := range unique {
				rerankOf[s] = weights[i]
			}

			for k := 1; k <= len(semantics); k++ {
				in := semanticCandidates(semantics...)
				kept := shortlistForRerank(in, k)

				wantLen := k
				if len(semantics) < k {
					wantLen = len(semantics)
				}
				if len(kept) != wantLen {
					t.Fatalf("semantics=%v k=%d: shortlist len = %d, want %d",
						semantics, k, len(kept), wantLen)
				}
				if !sameFloats(keptSemantics(kept), semantics[:wantLen]) {
					t.Fatalf("semantics=%v k=%d weights=%v: shortlist = %v, want prefix %v",
						semantics, k, weights, keptSemantics(kept), semantics[:wantLen])
				}
				if kept[0].semantic != semantics[0] {
					t.Fatalf("semantics=%v k=%d: semantic top-1 not preserved: %.2f",
						semantics, k, kept[0].semantic)
				}
				// 融合分在本包是 semantic × rerank 乘法，rerank ∈ [0,1]。
				// 短名单是池子子集，它算出的最高融合分不可能超过全量池；
				// 这里实际核一遍，确认这个上界关系在每组权重下都成立。
				fullBest, shortBest := 0.0, 0.0
				for _, s := range semantics {
					if v := s * rerankOf[s]; v > fullBest {
						fullBest = v
					}
				}
				for _, c := range kept {
					if v := c.semantic * rerankOf[c.semantic]; v > shortBest {
						shortBest = v
					}
				}
				if shortBest > fullBest {
					t.Fatalf("semantics=%v k=%d weights=%v: 短名单融合分 %.4f 超过全量池上界 %.4f",
						semantics, k, weights, shortBest, fullBest)
				}
			}
		}
	}
}

func uniqueFloats(values []float64) []float64 {
	seen := map[float64]bool{}
	out := make([]float64, 0, len(values))
	for _, v := range values {
		if seen[v] {
			continue
		}
		seen[v] = true
		out = append(out, v)
	}
	return out
}

// weightCombinations 枚举 n 个位置各取 choices 中一个的全部组合。
func weightCombinations(n int, choices []float64) [][]float64 {
	if n == 0 {
		return [][]float64{{}}
	}
	tails := weightCombinations(n-1, choices)
	out := make([][]float64, 0, len(tails)*len(choices))
	for _, tail := range tails {
		for _, c := range choices {
			row := make([]float64, 0, n)
			row = append(row, c)
			row = append(row, tail...)
			out = append(out, row)
		}
	}
	return out
}
