package main

// 固定请求轨迹（trace）：把"请求序列"从被测系统的运行时行为里彻底剥离出来。
//
// 为什么必须有这个东西（评审指出的对照实验缺陷）：
//
//	原先的开环压测每次运行都用 time.Now().UnixNano() 播种随机源，
//	"新请求"的提示词里还嵌了墙钟时间戳。于是基线与网关两面拿到的
//	**根本不是同一批请求**——顺序不同、内容不同、System Prompt 不同，
//	两面的延迟差异里混进了输入差异，无法干净归因。
//
//	固定窗口（-duration）还会带来第二个不可控因素：窗口结束时在途请求被截断，
//	跑得慢的一面丢样本更多，"未完成"与"失败"的出现概率与被测系统的快慢相关，
//	这本身就是对慢的一面的二次惩罚。实测中第 2 轮基线出现 3 个未完成、
//	5 次失败，P99 从 1085ms 跳到 6839ms——这类数据不能作为成绩。
//
// 轨迹模式同时消除这两个问题：
//
//  1. **输入固定**：两面逐条使用同一份 Prompt / System / 顺序 / max_tokens，
//     且生成过程与墙钟无关（固定种子）。
//  2. **计划时刻固定**：派发时刻由轨迹给出，与被测系统的快慢无关（真开环）。
//     某个面跟不上计划时，worker 会"迟到"，迟到量被逐条记入 DispatchLagMS
//     ——这就是"这个面撑不住该速率"的直接证据，而不是靠事后猜。
//  3. **跑完为止**：轨迹是有限集合，不设窗口截断，因此 in_flight
//     在结构上不可能出现。"零未完成"是设计保证，不是运气。
//
// 用法：
//
//	loadgen -trace-out artifacts/trace.jsonl -rps 2 -duration 5m -warmup 30s ...
//	loadgen -trace artifacts/trace.jsonl -url http://127.0.0.1:8090 -label baseline_r1
//
// 生成与回放共用同一个二进制，避免两份实现漂移。

import (
	"bufio"
	"context"
	"encoding/json"
	"fmt"
	"math"
	"math/rand"
	"net/http"
	"os"
	"sort"
	"sync"
	"time"
)

// TraceRecord 是轨迹里的一条请求。
//
// 字段刻意保持"自解释"：任何人拿到这个 JSONL 都能看出两面收到的是什么，
// 不需要回头读生成代码。这是"可复算"的前提。
//
// ⚠️ 2026-09-25 追加了 intent_id / expected_l3_hit / expected_answer_id /
// rewrite_kind / mutation / changed_slots 六个**逐请求正确性标记**，
// 原因是旧轨迹里没有任何"这条请求应当得到什么"的信息，于是只能证明
// 判定安全，**证明不了那几千条压测请求逐条回答正确**。
// 旧字段的名与义一律未变，因此旧轨迹文件仍可被本版本回放
// （缺少标记的记录只会在 CSV 里留下空标记，不影响发送与计时）。
type TraceRecord struct {
	// I 是记录序号，也是两面配对的键。
	I int `json:"i"`
	// AtMS 是相对运行起点的**计划派发时刻**（毫秒）。
	AtMS int64 `json:"at_ms"`
	// Kind 为 repeat（重复请求，应当命中缓存）或 new（唯一新请求）。
	Kind   string `json:"kind"`
	Prompt string `json:"prompt"`
	System string `json:"system,omitempty"`
	// MaxTokens 逐条记录，便于在同一份轨迹里混不同输出长度。
	MaxTokens int  `json:"max_tokens"`
	Stream    bool `json:"stream"`
	// Warmup 为 true 的记录只用于把两面预热到各自的稳态，
	// 其样本计入 CSV 但不计入统计。
	Warmup bool `json:"warmup,omitempty"`

	// --- 逐请求正确性标记（2026-09-25 追加）---
	//
	// IntentID 是意图标识：同一次改写的不同说法共享同一个 id，
	// 因此"同一意图的多次提问"可以在 CSV 里被分组归并。
	IntentID string `json:"intent_id,omitempty"`
	// ExpectedL3Hit 表示这条请求**应当**被缓存命中并返回 ExpectedAnswerID。
	// false 的行一旦命中 L3，就是一次误命中（返回了别人的答案）。
	ExpectedL3Hit bool `json:"expected_l3_hit"`
	// ExpectedAnswerID 是这条请求应当得到的答案标识。
	ExpectedAnswerID string `json:"expected_answer_id,omitempty"`
	// RewriteKind 是这条请求相对锚点的形态：
	// anchor / rewrite_light / rewrite_medium / rewrite_heavy / negative / distinct。
	RewriteKind string `json:"rewrite_kind,omitempty"`
	// Mutation 是改动的维度（wording_* / slot_count / slot_target /
	// slot_polarity / topic）。
	Mutation string `json:"mutation,omitempty"`
	// ChangedSlots 是改动的槽位清单，分号分隔。
	ChangedSlots string `json:"changed_slots,omitempty"`

	// LengthTier 是这条请求的输出长度档位（2026-09-26 追加）。
	//
	// 为什么它必须进轨迹：轨迹是"两面拿到同一批请求"的唯一凭据，
	// 而长短分池实验的输入差异**正是 max_tokens**——只靠 max_tokens 数值
	// 看不出"这是第几档"，按档统计也就无从做起。
	//
	// 未启用 -length-mix 时本字段省略（omitempty），因此旧参数生成的轨迹
	// 文件与引入本功能之前**逐字节相同**，旧轨迹文件也仍可被本版本回放。
	LengthTier string `json:"length_tier,omitempty"`
	// InputClass is short or long when -input-length-mix=alternating. Empty preserves old traces.
	InputClass string `json:"input_class,omitempty"`
}

const longInputPad = "补充背景仅用于拉开输入长度，不改变问题槽位。缓存一致性、模型版本、温度和租户围栏仍然有效。长输入应当占用独立保留容量，而不是把短请求堵在同一条队列里。"

const (
	// traceTagMultiplier 是奇数，因此 i -> (i+1)*C mod 2^32 是双射，
	// 保证每条新请求的唯一标签互不相同。
	traceTagMultiplier = 2654435761
)

// traceIntervalMS 返回轨迹的出请求间隔。
//
// 闭环模式（-rps 0）下轨迹退化为"背靠背"：计划间隔取 0，
// 由 worker 数决定实际并发。此时轨迹的价值只剩"输入固定"。
func traceIntervalMS(cfg Config) float64 {
	if cfg.TargetRPS <= 0 {
		return 0
	}
	return 1000.0 / cfg.TargetRPS
}

// buildTrace 生成一份固定轨迹。
//
// 随机源用**固定种子**，与墙钟完全无关：同样的参数在任何时刻、任何机器上
// 生成的轨迹逐字节相同。这正是"两面拿到同一批请求"能够成立的原因。
func buildTrace(cfg Config) []TraceRecord {
	dataset := buildDataset(cfg)
	systemPrompts := buildSystemPrompts(cfg)
	rnd := rand.New(rand.NewSource(cfg.TraceSeed))

	interval := traceIntervalMS(cfg)
	warm := warmupRecordCount(cfg)

	// 独立安全集（-negative-share >= 0）：硬负样本按该比例**额外追加**，
	// 不占 -repeat-ratio 的份额。因此计量段 = 主序列 N 条 + 安全集 M 条。
	//
	// 插入方式：安全集条目落在 p_k = floor((k+1)·T/(M+1))（Bresenham 式均匀
	// 铺开），从而与主序列交错，而不是全部堆在尾部——堆在尾部会让"缓存已经被
	// 自己的流量填满"这一状态只出现在后半段，前半段的误命中率与后半段不可比。
	//
	// 计划间隔不变，因此总计划跨度按 (N+M)/rps 变长。这一点必须显式写明：
	// "1 分钟回放"在启用安全集后会跑 1 分钟 + M/rate 秒。
	safeSet := cfg.NegativeShare >= 0 && cfg.RepeatMode == "semantic"
	safeCount := 0
	if safeSet {
		safeCount = int(float64(cfg.TraceCount) * cfg.NegativeShare)
		if safeCount < 0 {
			safeCount = 0
		}
	}
	mainCount := cfg.TraceCount
	total := warm + mainCount + safeCount
	if total <= warm {
		total = warm + 1
	}
	warmTiers := makeLengthSchedule(cfg.LengthMix, warm, 0, cfg.LengthOrder, rnd)
	measuredTiers := makeLengthSchedule(cfg.LengthMix, total-warm, warm, cfg.LengthOrder, rnd)

	probeAt := map[int]bool{}
	if safeCount > 0 {
		span := mainCount + safeCount
		for k := 0; k < safeCount; k++ {
			probeAt[(k+1)*span/(safeCount+1)] = true
		}
	}

	out := make([]TraceRecord, 0, total)

	// semantic 模式下，重复请求换成「同一道题的另一种说法」。
	//
	// 计数器跨预热段与计量段连续递增，且轨迹生成是单线程 + 固定种子，
	// 因此整份轨迹是**确定性**的：任何时刻、任何机器上生成的结果逐字节相同
	// ——这是「两面拿到同一批请求」仍然成立的前提。
	semSeq := make([]int, len(dataset))
	negSeq := make([]int, len(dataset))
	// 重复面抽取：改写（三档幅度轮转），或在历史口径下从重复面里切出硬负样本。
	//
	// 计数在本次调用内部维护（不用包级全局）：轨迹生成必须与进程内其他
	// 状态无关，否则"同一份参数生成同一份轨迹"就不再成立。
	nextRepeat := func(idx int, roll float64) promptPick {
		if cfg.RepeatMode != "semantic" {
			return anchorPick(idx)
		}
		if !safeSet && cfg.NegativeRatio > 0 && roll < cfg.NegativeRatio {
			n := negSeq[idx]
			negSeq[idx]++
			return pickNegative(idx, n)
		}
		n := semSeq[idx]
		semSeq[idx]++
		return pickRewrite(idx, n)
	}

	// 新请求序号独立计数：它决定取哪个（主题, 任务）意图，
	// 与"这条是第几条新请求"一一对应，因此整份轨迹里同一意图不会被抽两次
	// （除非意图空间被抽干，auditSemanticTrace 会告警）。
	newSeq := 0
	nextNew := func() promptPick {
		pick := pickDistinctNew(newSeq)
		newSeq++
		return pick
	}

	// 安全集序号独立计数：negativeLayout 保证"每个（锚点题 × 探针）在一轮内
	// 只出现一次"，因此安全集内部不存在两条"问同一件事"的请求。
	probeSeq := 0
	nextProbe := func() promptPick {
		a, m, v := negativeLayout(probeSeq, len(dataset))
		probeSeq++
		return pickNegativeAt(a, m, v)
	}

	// record 把一条 pick 落成轨迹记录（两处调用点共用，避免字段漂移）。
	//
	// 长度档位在这里按**记录序号 i** 取（与开环路径同一个 requestLength）：
	// 挑档是纯函数、不消耗随机数，因此打开/关闭长度混合**不改变**任何一条
	// 请求的内容与顺序——两份轨迹可以逐条对照，差异只有 max_tokens 与档位标记。
	record := func(i int, pick promptPick, sys string, warmup bool, planned lengthTier) TraceRecord {
		tierName, maxTokens := cfg.requestLength(i)
		if planned.Name != "" {
			tierName, maxTokens = planned.Name, planned.MaxTokens
		}
		inputClass := ""
		if cfg.InputLengthMix == "alternating" && i%2 == 1 {
			sys += longInputPad
			inputClass = "long"
		} else if cfg.InputLengthMix == "alternating" {
			inputClass = "short"
		}
		return TraceRecord{
			I:                i,
			AtMS:             int64(interval * float64(i)),
			Kind:             pick.Kind,
			Prompt:           pick.Prompt,
			System:           sys,
			MaxTokens:        maxTokens,
			Stream:           cfg.Stream,
			Warmup:           warmup,
			IntentID:         pick.IntentID,
			ExpectedL3Hit:    pick.ExpectedL3Hit,
			ExpectedAnswerID: pick.ExpectedAnswerID,
			RewriteKind:      pick.RewriteKind,
			Mutation:         pick.Mutation,
			ChangedSlots:     pick.ChangedSlots,
			LengthTier:       tierName,
			InputClass:       inputClass,
		}
	}

	mainSeq := 0
	for i := 0; i < total; i++ {
		var pick promptPick
		var sys string
		if i < warm {
			// 预热段用**确定性覆盖**，而不是随机抽样。
			//
			// 为什么：预热的唯一职责是把两面带到稳态。若预热也随机抽，
			// 就可能漏掉某些重复问题——它们会在计量段的**首次出现**上
			// 记成一次 MISS。实测踩过：30s 预热（60 条、其中 30 条重复）
			// 覆盖 10 条重复问题的概率只有约 58%，于是计量段混进
			// "首次访问"样本，把命中率与 TTFT 都往下拉，而且**每一轮
			// 漏掉哪几条是随机的**——这正是对照实验里最不该有的噪声。
			//
			// 覆盖顺序按"问题 × 前缀"遍历，DatasetSize × PrefixPool 条之后
			// 保证每种组合都至少出现过一次；再多的预热记录就重复覆盖。
			n := len(dataset)
			if n <= 0 {
				n = 1
			}
			idx := i % n
			// 预热段不抽硬负样本：它的职责是"把每条锚点的答案灌进缓存"，
			// 混进不该命中的样本只会让预热段的语义变模糊。
			pick = nextRepeat(idx, 1)
			if len(systemPrompts) > 0 {
				sys = systemPrompts[(i/n)%len(systemPrompts)]
			}
			out = append(out, record(i, pick, sys, true, tierAt(warmTiers, i, cfg, i)))
			continue
		}

		// 计量段：mainSeq 是计量段内的序号，安全集按预计算的位置插入，
		// 其余走主序列（重复面 / 新请求）。两条路径都递增同一个计数器，
		// 因此插入位置与"第几条计量记录"严格对应。
		isProbe := probeAt[mainSeq]
		mainSeq++
		if isProbe {
			pick = nextProbe()
		} else {
			pick = pickTracePrompt(cfg, dataset, rnd, i, nextRepeat, nextNew)
		}
		if len(systemPrompts) > 0 {
			// 与 runPhase 一致：每个请求独立挑一个前缀，
			// 使"前缀亲和"有可优化的对象（多前缀才有分散问题）。
			sys = systemPrompts[rnd.Intn(len(systemPrompts))]
		}
		out = append(out, record(i, pick, sys, false, tierAt(measuredTiers, i-warm, cfg, i)))
	}
	audited := auditSemanticTrace(cfg, dataset, out)
	// 长度档位的自查与"按档统计的分母"打印（未启用 -length-mix 时直接返回）。
	auditLengthMix(cfg, audited)
	return audited
}

func tierAt(schedule []lengthTier, position int, cfg Config, legacyIndex int) lengthTier {
	if position >= 0 && position < len(schedule) {
		return schedule[position]
	}
	if cfg.LengthOrder == "legacy" || cfg.LengthOrder == "" {
		name, maxTokens := cfg.requestLength(legacyIndex)
		return lengthTier{Name: name, MaxTokens: maxTokens}
	}
	return lengthTier{}
}

// makeLengthSchedule creates a fixed-composition tier sequence. balanced mode
// spreads each tier across the two parity classes consumed by round-robin; it
// minimizes request-count imbalance first, then max-token-work imbalance.
func makeLengthSchedule(mix *lengthMix, n, absoluteStart int, mode string, rnd *rand.Rand) []lengthTier {
	if mix == nil || n <= 0 || (mode != "shuffled" && mode != "balanced") {
		return nil
	}
	counts := make([]int, len(mix.Tiers))
	fractions := make([]float64, len(mix.Tiers))
	used := 0
	for i, tier := range mix.Tiers {
		exact := tier.Share * float64(n)
		counts[i] = int(math.Floor(exact))
		fractions[i] = exact - float64(counts[i])
		used += counts[i]
	}
	for used < n {
		best := 0
		for i := 1; i < len(fractions); i++ {
			if fractions[i] > fractions[best] {
				best = i
			}
		}
		counts[best]++
		fractions[best] = -1
		used++
	}

	if mode == "shuffled" {
		out := make([]lengthTier, 0, n)
		for i, count := range counts {
			for j := 0; j < count; j++ {
				out = append(out, mix.Tiers[i])
			}
		}
		rnd.Shuffle(len(out), func(i, j int) { out[i], out[j] = out[j], out[i] })
		return out
	}

	positions := [2][]int{}
	for i := 0; i < n; i++ {
		positions[(absoluteStart+i)&1] = append(positions[(absoluteStart+i)&1], i)
	}
	odd := []int{}
	for i, count := range counts {
		if count%2 != 0 {
			odd = append(odd, i)
		}
	}
	bestMask, bestScore := 0, math.MaxFloat64
	for mask := 0; mask < 1<<len(odd); mask++ {
		parityCounts := [2]int{}
		work := [2]int64{}
		for i, count := range counts {
			base := count / 2
			for parity := 0; parity < 2; parity++ {
				parityCounts[parity] += base
				work[parity] += int64(base) * int64(mix.Tiers[i].MaxTokens)
			}
		}
		for j, i := range odd {
			parity := (mask >> j) & 1
			parityCounts[parity]++
			work[parity] += int64(mix.Tiers[i].MaxTokens)
		}
		countDiff := absInt(parityCounts[0]-parityCounts[1]) - absInt(len(positions[0])-len(positions[1]))
		if countDiff < 0 {
			countDiff = -countDiff
		}
		workDiff := work[0] - work[1]
		if workDiff < 0 {
			workDiff = -workDiff
		}
		score := float64(countDiff)*1e12 + float64(workDiff)
		if score < bestScore || (score == bestScore && rnd.Intn(2) == 0) {
			bestScore, bestMask = score, mask
		}
	}
	byParity := [2][]lengthTier{}
	for i, count := range counts {
		base := count / 2
		for parity := 0; parity < 2; parity++ {
			for j := 0; j < base; j++ {
				byParity[parity] = append(byParity[parity], mix.Tiers[i])
			}
		}
	}
	for j, i := range odd {
		parity := (bestMask >> j) & 1
		byParity[parity] = append(byParity[parity], mix.Tiers[i])
	}
	for parity := 0; parity < 2; parity++ {
		rnd.Shuffle(len(byParity[parity]), func(i, j int) { byParity[parity][i], byParity[parity][j] = byParity[parity][j], byParity[parity][i] })
	}
	out := make([]lengthTier, n)
	seen := [2]int{}
	for i := range out {
		parity := (absoluteStart + i) & 1
		out[i] = byParity[parity][seen[parity]]
		seen[parity]++
	}
	return out
}

func absInt(v int) int {
	if v < 0 {
		return -v
	}
	return v
}

// auditSemanticTrace 自查这份轨迹是否"问的是我们以为的问题"。
//
// 三项自查，任何一项不通过都会让结论失去意义，因此都打印出来：
//
//  1. **字节唯一性**：模板池是有限的。若池子不够大，模板会绕回来，
//     出现两条完全相同的请求——它们命中 L1/L2 精确缓存，于是"语义重复"
//     的结论里又混进了精确重复。旧版曾实测 1258 条重复请求里 1018 条同名。
//  2. **意图空间**：新请求的（主题, 任务）组合数有限，抽干之后会重复
//     同一个意图 —— 那时"新请求"不再新，误命中率会被自己造出来的
//     近似重复污染。
//  3. **改写档位覆盖**：三档改写各自的池子是否够用（每档的抽取次数不能
//     超过池子大小，否则同档内会出现完全相同的改写）。
//
// 只警告不报错：把判断交给使用者，同时给出达到"零重复"所需的最小参数，
// 避免靠猜。
func auditSemanticTrace(cfg Config, dataset []string, recs []TraceRecord) []TraceRecord {
	if len(recs) == 0 {
		return recs
	}

	// 0) 锚点语料自查（2026-09-26 新增）。
	//
	//    两项都直接决定结论能不能成立：
	//      a. 主题**两两不同**：`-dataset-size` 超过主题池时主题会绕回，
	//         两道"不同题"其实问的是同一件事——那正是被本轮修掉的旧语料缺陷，
	//         绕回等于把它重新引进来；
	//      b. 主题长度不越过 Mock 回答的 40-rune 区分窗口：越界意味着两条不同
	//         主题可能得到**逐字节相同**的答案，"每个锚点的答案确实不同"失效。
	anchorDup, anchorLong, firstLongSubject := 0, 0, ""
	seenSubject := map[string]int{}
	for i := range dataset {
		s := anchorSubject(i)
		if n, ok := seenSubject[s]; ok {
			anchorDup++
			if anchorDup == 1 {
				fmt.Printf("[trace] ⚠️ 锚点主题绕回：第 %d 题与第 %d 题都是「%s」，"+
					"建议 -dataset-size <= %d。\n", n, i, s, len(anchorSubjects))
			}
			continue
		}
		seenSubject[s] = i
		if anchorPromptSubjectUnsafe(i) {
			anchorLong++
			if firstLongSubject == "" {
				firstLongSubject = s
			}
		}
	}
	fmt.Printf("[trace] 锚点语料自查: 主题去重=%d/%d  超长主题=%d（上限 %d rune）",
		len(seenSubject), len(dataset), anchorLong, anchorSubjectMaxRunes)
	if anchorDup == 0 && anchorLong == 0 {
		fmt.Printf(" → 通过（锚点两两主题不同，且主题完整落在 Mock 的 40-rune 区分窗口内）\n")
	} else {
		fmt.Printf(" → ⚠️ 不通过")
		if anchorLong > 0 {
			fmt.Printf("（首个超长主题「%s」）", firstLongSubject)
		}
		fmt.Printf("\n")
	}

	// 1) 字节唯一性：整份轨迹（含新请求）里不允许出现完全相同的文本。
	//    新请求带 8 位十六进制标签，标签与轨迹序号双射，因此结构上唯一；
	//    这里仍然实测一遍——"结构上应该唯一"和"实际唯一"是两件事。
	seen := make(map[string]int, len(recs))
	duplicate := 0
	firstDup := ""
	for _, r := range recs {
		if n, ok := seen[r.Prompt]; ok {
			duplicate++
			if firstDup == "" {
				firstDup = fmt.Sprintf("i=%d 与 i=%d 完全相同", n, r.I)
			}
			continue
		}
		seen[r.Prompt] = r.I
	}

	// 2) 分类计数 + 改写档位覆盖 + 期望命中分布。
	counts := map[string]int{}
	expectedTrue, expectedFalse := 0, 0
	repeatRows, newRows := 0, 0
	newIntents := map[string]struct{}{}
	// 池子是**按题**建索引的（pool[within%len]），所以"会不会绕回来"
	// 取决于**同一道题在同一档上的抽取次数**，而不是全轨迹的抽取次数。
	// 用全局次数判会误报（实测：全轨迹 340 次 > 95 条的 light 池，
	// 但摊到每题只有 34 次，并没有绕回）。
	perIntentKind := map[string]map[string]int{}
	// 安全集自查用：每个（锚点题 × 探针）被抽了几次。
	negProbeSeen := map[string]int{}
	negProbeDup := 0
	firstProbeDup := ""
	for _, r := range recs {
		counts[r.RewriteKind]++
		if r.ExpectedL3Hit {
			expectedTrue++
		} else {
			expectedFalse++
		}
		switch r.Kind {
		case "repeat":
			repeatRows++
		case "new":
			newRows++
		}
		if r.Kind == "new" && r.IntentID != "" {
			newIntents[r.IntentID] = struct{}{}
		}
		m := perIntentKind[r.RewriteKind]
		if m == nil {
			m = map[string]int{}
			perIntentKind[r.RewriteKind] = m
		}
		m[r.IntentID]++
		if r.RewriteKind == rewriteKindNeg {
			// 同一个（锚点题 × 探针）被发两次 ⇒ 安全集里出现了两条"问同一件事"
			// 的请求，后者命中前者是**正确行为**，不能再算误命中。
			key := r.IntentID + "|" + r.Mutation
			negProbeSeen[key]++
			if negProbeSeen[key] > 1 {
				negProbeDup++
				if firstProbeDup == "" {
					firstProbeDup = key
				}
			}
		}
	}

	fmt.Printf("[trace] 字节唯一性自查: 总条数=%d 重复文本=%d", len(recs), duplicate)
	if duplicate == 0 {
		fmt.Printf(" → 通过\n")
	} else {
		fmt.Printf(" → ⚠️ 不通过（%s）\n", firstDup)
	}

	fmt.Printf("[trace] 分类: repeat=%d（改写 %d + 硬负样本 %d + 锚点 %d）  new=%d\n",
		repeatRows,
		counts[rewriteKindLight]+counts[rewriteKindMedium]+counts[rewriteKindHeavy],
		counts[rewriteKindNeg], counts[rewriteKindAnchor], newRows)
	fmt.Printf("[trace] expected_l3_hit: true=%d  false=%d\n", expectedTrue, expectedFalse)
	fmt.Printf("[trace] 新请求意图: 唯一 intent_id=%d  可用意图空间=%d（主题 %d × 任务 %d）\n",
		len(newIntents), newIntentSpace(), len(newIntentSubjects), len(newIntentTasks))
	if len(newIntents) < newRows {
		fmt.Printf("[trace] ⚠️ 有 %d 条新请求重复使用了已有意图（意图空间已抽干），"+
			"它们彼此语义相同，会污染误命中率。\n", newRows-len(newIntents))
	}
	if len(newIntents) == newRows && newRows > 0 {
		fmt.Printf("[trace] 新请求自查: %d 条请求两两来自不同（主题 × 任务）意图 → 通过\n", newRows)
	}

	// 2b) 独立安全集自查：每个（锚点题 × 探针）在一轮内只出现一次。
	if counts[rewriteKindNeg] > 0 {
		safe := negativeSafeSetSize(len(dataset))
		fmt.Printf("[trace] 安全集自查: 硬负样本 %d 条  组合重复 %d 条  「只问一次」容量=%d",
			counts[rewriteKindNeg], negProbeDup, safe)
		switch {
		case negProbeDup == 0:
			fmt.Printf(" → 通过（没有任何两个（锚点题 × 探针）组合被问两次）\n")
		case cfg.NegativeShare >= 0:
			fmt.Printf(" → ⚠️ 安全集已绕回（首个重复组合 %s）：第 %d 条之后的负样本会命中"+
				"先前同组合的条目，那是**正确行为**，不应再计入误命中。\n",
				firstProbeDup, safe+1)
		default:
			// 历史口径（-negative-ratio）本身就把同一探针的多个礼貌变体当作
			// 同一意图发送，重复是预期行为，不能按缺陷报。
			fmt.Printf(" → 说明: 历史口径（-negative-ratio）下同一探针会发多个礼貌变体，" +
				"重复是预期行为；要拿到「每个问题只问一次」的安全集请用 -negative-share。\n")
		}
	}

	// 3) 池子容量：每道题在每一档上的抽取次数不得超过该档池子大小。
	pools := map[string]int{
		rewriteKindLight:  len(semanticLightTemplates),
		rewriteKindMedium: len(semanticRepeatTemplates),
		rewriteKindHeavy:  len(semanticHeavyTemplates),
		rewriteKindNeg:    negativePoolSize(len(dataset)),
	}
	wrapWarn := false
	for _, kind := range append(append([]string{}, rewriteKinds...), rewriteKindNeg) {
		worst, worstIntent := 0, ""
		for intent, n := range perIntentKind[kind] {
			if n > worst {
				worst, worstIntent = n, intent
			}
		}
		pool := pools[kind]
		if pool > 0 && worst > pool {
			wrapWarn = true
			fmt.Printf("[trace] ⚠️ %s 池子 %d 条，但 %s 被抽了 %d 次：同一档内会出现完全相同的样本，"+
				"会被精确缓存命中。\n", kind, pool, worstIntent, worst)
		}
		if pool > 0 {
			fmt.Printf("[trace] 池子容量: %-15s 单题最多抽 %-4d / 池子 %-4d\n", kind, worst, pool)
		}
	}
	if !wrapWarn {
		fmt.Printf("[trace] 池子容量自查 → 通过（没有任何一档绕回）\n")
	}

	// 旧口径的自查（exact 模式或整份轨迹全是锚点时）也要保留：
	// 那时重复请求就是同一批锚点原句，字节重复是**预期行为**，
	// 因此只在 semantic 模式下把重复文本判为缺陷。
	if cfg.RepeatMode != "semantic" {
		if duplicate > 0 {
			fmt.Printf("[trace] 说明: exact 模式下锚点原句重复是预期行为，"+
				"上面的 %d 条重复文本不计为缺陷。\n", duplicate)
		}
		return recs
	}
	if duplicate > 0 {
		need := len(dataset) + 1
		if t := len(semanticRepeatTemplates); t > 0 && counts[rewriteKindMedium]+counts[rewriteKindLight]+counts[rewriteKindHeavy] > 0 {
			need = (counts[rewriteKindMedium]+counts[rewriteKindLight]+counts[rewriteKindHeavy]+t-1)/t + 1
		}
		fmt.Printf("[trace]    建议 -dataset-size >= %d（当前 %d），或加大模板池。\n", need, len(dataset))
	}
	return recs
}

// warmupRecordCount 把预热时长换算成预热记录条数。
//
// 预热也走轨迹、也占用计划时刻，因此两面连"预热发了哪几条、什么时候发"
// 都完全一致。这一点很关键：预热决定了网关缓存被填充成什么样，
// 若两面预热不同，正式段的命中率就没有可比性。
func warmupRecordCount(cfg Config) int {
	if cfg.Warmup <= 0 || cfg.TargetRPS <= 0 {
		return 0
	}
	n := int(cfg.Warmup.Seconds() * cfg.TargetRPS)
	if n < 0 {
		return 0
	}
	return n
}

func plannedTraceRPS(recs []TraceRecord) float64 {
	if len(recs) < 2 {
		return 0
	}
	spanMS := recs[len(recs)-1].AtMS - recs[0].AtMS
	if spanMS <= 0 {
		return 0
	}
	return float64(len(recs)-1) * 1000 / float64(spanMS)
}

// pickTracePrompt 按比例挑选重复请求或新请求（轨迹版本）。
//
// 与 pickPrompt 的差别有两点：
//
//  1. **新请求的唯一性怎么来**。原先用 time.Now().UnixNano()（19 位数字）做
//     唯一后缀，恰好命中缓存策略的银行卡号规则 `\b\d{16,19}\b`，于是**所有
//     新请求都走了 BYPASS（不缓存）而不是 MISS**。实测网关侧 284 条新请求
//     全部 BYPASS、MISS 只有 1 条，就是这条误判造成的。轨迹路径改用固定种子
//     的 8 位十六进制标签：长度不足以匹配任何一条敏感规则（手机号 11 位、
//     银行卡 16~19 位、身份证 18 位），且与墙钟无关，两面完全一致。
//     （开环路径仍保留时间戳口径 —— 那是被测试脚本依赖的既有形态。）
//
//  2. **新请求的语义内容**。2026-09-25 起改用 newIntentSubjects ×
//     newIntentTasks 的组合式语料：每条新请求是一个**语义不同的真实问题**
//     （不同主题 + 不同分析任务），不再是同一个句子模板换编号。
//     旧口径实测 1182 条 new 请求 30 个字符里 21 个是公共前缀，
//     语义模型看它们几乎是同一句话，L3 消融里因此出现大量"new 命中"。
//
// nextRepeat / nextNew 由 buildTrace 提供，使计数状态完全落在一次轨迹生成内部。
func pickTracePrompt(
	cfg Config,
	dataset []string,
	rnd *rand.Rand,
	i int,
	nextRepeat func(int, float64) promptPick,
	nextNew func() promptPick,
) promptPick {
	if rnd.Float64() < cfg.RepeatRatio && len(dataset) > 0 {
		idx := rnd.Intn(len(dataset))
		// 硬负样本也属于「重复面」（它针对的是同一道锚点题），
		// 因此 kind 仍是 repeat —— 对外两值契约不变，
		// "该不该命中"由 expected_l3_hit 与 rewrite_kind 表达。
		return nextRepeat(idx, rnd.Float64())
	}
	pick := nextNew()
	tag := uint32(i+1) * traceTagMultiplier
	pick.Prompt = fmt.Sprintf("%s 任务号 q%08x。", pick.Prompt, tag)
	return pick
}

// writeTrace 把轨迹写成 JSONL。
//
// 用 JSONL 而不是 CSV：System Prompt 里有换行与逗号，CSV 转义后人类不可读，
// 而"能直接被眼睛检查"是轨迹存在的意义之一。
func writeTrace(recs []TraceRecord, path string) error {
	f, err := os.Create(path)
	if err != nil {
		return err
	}
	defer func() { _ = f.Close() }()

	w := bufio.NewWriterSize(f, 1<<20)
	defer func() { _ = w.Flush() }()

	enc := json.NewEncoder(w)
	for _, r := range recs {
		if err := enc.Encode(r); err != nil {
			return err
		}
	}
	return nil
}

// readTrace 读回轨迹。
func readTrace(path string) ([]TraceRecord, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer func() { _ = f.Close() }()

	var out []TraceRecord
	systems := make(map[string]string)
	sc := bufio.NewScanner(f)
	sc.Buffer(make([]byte, 0, 1<<20), 8<<20)
	for sc.Scan() {
		line := sc.Bytes()
		if len(line) == 0 {
			continue
		}
		var r TraceRecord
		if err := json.Unmarshal(line, &r); err != nil {
			return nil, fmt.Errorf("轨迹第 %d 行解析失败: %w", len(out)+1, err)
		}
		if shared, ok := systems[r.System]; ok {
			r.System = shared
		} else {
			systems[r.System] = r.System
		}
		out = append(out, r)
	}
	if err := sc.Err(); err != nil {
		return nil, err
	}
	if len(out) == 0 {
		return nil, fmt.Errorf("轨迹为空: %s", path)
	}
	if err := validateTraceIdentity(out); err != nil {
		return nil, err
	}
	return out, nil
}

// runTraceReplay 严格按轨迹的计划时刻回放请求，直到全部跑完。
//
// 与 runPhase 的差别见文件头注释。这里额外记录 DispatchLagMS：
// 请求的**实际开始时刻 − 计划时刻**。它把"这个面跟不上供给速率"
// 从一句猜测变成一条可复算的数据。
//
// 每条记录独立等待计划时刻，再取得并发额度；目标选择只由轨迹身份决定。
// 计划等待、并发等待及取消均保留审计行，不根据 goroutine 执行顺序分配目标。
func runTraceReplay(ctx context.Context, cfg Config, client *http.Client, recs []TraceRecord) []Sample {
	if cfg.TraceWorkerShards {
		return runShardedTraceReplay(ctx, cfg, client, recs)
	}
	limit := cfg.Concurrency
	if limit < 1 {
		limit = 1
	}
	if limit > len(recs) {
		limit = len(recs)
	}

	samples := make([]Sample, len(recs))
	queue := limit
	if cfg.TraceSendFor > 0 {
		queue = 1
	}
	jobs := make(chan int, queue)
	var wg sync.WaitGroup
	start := time.Now()
	dispatchCtx := ctx
	if cfg.Control != nil {
		ctx = cfg.Control.requests
		dispatchCtx = cfg.Control.dispatch
	}
	if cfg.TraceSendFor > 0 {
		var stopDispatch context.CancelFunc
		dispatchCtx, stopDispatch = context.WithTimeout(ctx, cfg.TraceSendFor)
		defer stopDispatch()
	}
	makeSpec := func(rec TraceRecord) reqSpec {
		return traceSpec(rec, start)
	}
	// Only HTTP workers and one pacing timer remain live, independent of trace
	// length. FIFO dispatch preserves scheduled times and records overload lag.
	for worker := 0; worker < limit; worker++ {
		wg.Go(func() {
			for index := range jobs {
				spec := makeSpec(recs[index])
				if cfg.Control != nil {
					at, granted := cfg.Control.grant(spec.TraceIndex)
					if !granted {
						samples[index] = controlNotDispatched(cfg, spec)
					} else {
						samples[index] = doRequestWith(ctx, client, cfg, spec)
						cfg.Control.terminal(&samples[index], at)
						if cfg.LifecycleSink.terminal(samples[index]) != nil {
							cfg.Control.controlFailure("lifecycle_write_failed")
						}
						cfg.ResponseEvidence.publish(samples[index])
						if cfg.ResponseEvidence.failure() != nil {
							cfg.Control.controlFailure("response_evidence_index_failed")
						}
					}
				} else if cfg.TraceSendFor > 0 && time.Since(start) >= cfg.TraceSendFor && ctx.Err() == nil {
					samples[index] = outsideSendWindowSample(cfg, spec)
				} else if ctx.Err() != nil {
					samples[index] = cancelledTraceSample(cfg, spec)
				} else {
					samples[index] = doRequestWith(ctx, client, cfg, spec)
				}
				cfg.LiveSink.write(samples[index])
			}
		})
	}
	timer := time.NewTimer(time.Hour)
	timer.Stop()
	defer timer.Stop()
	next := 0
dispatch:
	for next < len(recs) {
		due := start.Add(time.Duration(recs[next].AtMS) * time.Millisecond)
		if wait := time.Until(due); wait > 0 {
			timer.Reset(wait)
			select {
			case <-dispatchCtx.Done():
				break dispatch
			case <-timer.C:
			}
		}
		select {
		case <-dispatchCtx.Done():
			break dispatch
		case jobs <- next:
			next++
		}
	}
	close(jobs)
	for index := next; index < len(recs); index++ {
		if cfg.Control != nil {
			samples[index] = controlNotDispatched(cfg, makeSpec(recs[index]))
		} else if cfg.TraceSendFor > 0 && ctx.Err() == nil {
			samples[index] = outsideSendWindowSample(cfg, makeSpec(recs[index]))
		} else {
			samples[index] = cancelledTraceSample(cfg, makeSpec(recs[index]))
		}
		cfg.LiveSink.write(samples[index])
	}
	wg.Wait()
	if cfg.Control != nil {
		cfg.Control.finishReplay(samples)
	}

	// 按轨迹序号排序，使 CSV 能与轨迹文件逐行对照。
	sort.Slice(samples, func(a, b int) bool { return samples[a].TraceIndex < samples[b].TraceIndex })
	return samples
}

// traceSpec builds the frozen request identity for one trace record.
//
// The correctness markers travel with the record: they are the only source of
// "what this request should receive". start is the replay clock origin.
func traceSpec(rec TraceRecord, start time.Time) reqSpec {
	return reqSpec{
		Index:       rec.I,
		TraceIndex:  rec.I,
		Warmup:      rec.Warmup,
		Kind:        rec.Kind,
		System:      rec.System,
		Prompt:      rec.Prompt,
		MaxTokens:   rec.MaxTokens,
		LengthTier:  rec.LengthTier,
		Stream:      rec.Stream,
		ScheduledAt: start.Add(time.Duration(rec.AtMS) * time.Millisecond),
		DispatchLag: 0,
		Pick: promptPick{
			Prompt:           rec.Prompt,
			IntentID:         rec.IntentID,
			ExpectedL3Hit:    rec.ExpectedL3Hit,
			ExpectedAnswerID: rec.ExpectedAnswerID,
			RewriteKind:      rec.RewriteKind,
			Mutation:         rec.Mutation,
			ChangedSlots:     rec.ChangedSlots,
		},
	}
}

// runShardedTraceReplay is the frozen closed-loop scheduler.
//
// Record position p belongs to worker p % workers, so every worker's input
// sequence is a deterministic function of the trace and the concurrency level:
// worker w receives positions w, w+workers, w+2*workers, ... in that order.
// At most one request per worker is in flight, so the actual HTTP concurrency
// can never exceed the configured worker count. Dispatch stops at the send
// window; records not reached are kept as outside_send_window samples.
func runShardedTraceReplay(ctx context.Context, cfg Config, client *http.Client, recs []TraceRecord) []Sample {
	workers := cfg.Concurrency
	if workers < 1 {
		workers = 1
	}
	if workers > len(recs) {
		workers = len(recs)
	}
	samples := make([]Sample, len(recs))
	start := time.Now()
	requestCtx := ctx
	if cfg.Control != nil {
		requestCtx = cfg.Control.requests
	}
	window := cfg.TraceSendFor
	var wg sync.WaitGroup
	for worker := 0; worker < workers; worker++ {
		wg.Go(func() {
			for position := worker; position < len(recs); position += workers {
				spec := traceSpec(recs[position], start)
				spec.WorkerIndex = worker + 1
				if time.Since(start) >= window {
					samples[position] = outsideSendWindowSample(cfg, spec)
					cfg.LiveSink.write(samples[position])
					continue
				}
				if cfg.Control != nil {
					at, granted := cfg.Control.grant(spec.TraceIndex)
					if !granted {
						samples[position] = controlNotDispatched(cfg, spec)
					} else {
						samples[position] = doRequestWith(requestCtx, client, cfg, spec)
						cfg.Control.terminal(&samples[position], at)
						if cfg.LifecycleSink.terminal(samples[position]) != nil {
							cfg.Control.controlFailure("lifecycle_write_failed")
						}
						cfg.ResponseEvidence.publish(samples[position])
						if cfg.ResponseEvidence.failure() != nil {
							cfg.Control.controlFailure("response_evidence_index_failed")
						}
					}
				} else if requestCtx.Err() != nil {
					samples[position] = cancelledTraceSample(cfg, spec)
				} else {
					samples[position] = doRequestWith(requestCtx, client, cfg, spec)
				}
				cfg.LiveSink.write(samples[position])
			}
		})
	}
	wg.Wait()
	if cfg.Control != nil {
		cfg.Control.finishReplay(samples)
	}
	sort.Slice(samples, func(a, b int) bool { return samples[a].TraceIndex < samples[b].TraceIndex })
	return samples
}

// RunTrace 回放一份固定轨迹并汇总。
//
// 与 Run 的差别：
//   - 不做"按 -duration 截断窗口"这件事，轨迹跑完为止；
//   - 因此 in_flight 只可能来自 -trace-timeout 兜底（请求真的挂死），
//     而不是窗口边界；
//   - offered rate 按轨迹的**计划跨度**计算，而不是按 -duration，
//     这样"这个面是否撑住了额定供给速率"才有明确基准。
func RunTrace(ctx context.Context, cfg Config, quiet bool) (*Result, error) {
	recs, err := readTrace(cfg.TracePath)
	if err != nil {
		return nil, err
	}

	// 计划跨度 = 第一条与最后一条**计量**记录的计划时刻之差。
	//
	// 为什么用计量段而不是整条轨迹：预热段也被排除在统计之外，
	// 若跨度里含预热，供给速率会被系统性低估。
	//
	// 为什么是 (n-1) 而不是 n 个间隔：第一条记录在 t=0，它前面没有间隔。
	// 40 条 0.5s 间隔的轨迹跨度为 19.5s，用 n/跨度 会算成 1.54 req/s
	// 而不是真实的 2.00 req/s，并让 rate_ok 假报警。
	planned := time.Duration(0)
	measured := 0
	firstAt, lastAt := int64(-1), int64(0)
	for _, r := range recs {
		if r.Warmup {
			continue
		}
		if firstAt < 0 {
			firstAt = r.AtMS
		}
		lastAt = r.AtMS
		measured++
	}
	if firstAt >= 0 && lastAt > firstAt {
		planned = time.Duration(lastAt-firstAt) * time.Millisecond
	}

	runCfg := cfg
	// 档位表随轨迹一起回放：命令行没重复写 -length-mix 时，从轨迹还原
	// （否则按档统计会静默变空表，见 lengthMixFromTrace 的说明）。
	if runCfg.LengthMix == nil {
		if mix := lengthMixFromTrace(recs); mix != nil {
			runCfg.LengthMix = mix
			runCfg.LengthMixSpec = mix.Spec
			if !quiet {
				fmt.Printf("轨迹自带输出长度档位：%d 档（上限 %s），按档统计已启用\n",
					len(mix.Tiers), lengthCeilingList(mix))
			}
		}
	}
	if planned > 0 {
		runCfg.Duration = planned
	}
	// 轨迹自带速率：从完整计划跨度反推平均间隔。
	//
	// 免得"忘了传 -rps"就让 rate_ok 与模式标签失真——轨迹本身就是供给计划，
	// 速率应当从计划里读出来，而不是再从命令行重复声明一次。
	if rate := plannedTraceRPS(recs); rate > 0 {
		runCfg.TargetRPS = rate
	}
	runCfg.TraceMode = true
	if runCfg.TraceTimeout <= 0 {
		runCfg.TraceTimeout = 30 * time.Minute
	}
	if err := prepareProtocol(&runCfg, recs); err != nil {
		return nil, err
	}

	timeout := cfg.TraceTimeout
	if timeout <= 0 {
		timeout = 30 * time.Minute
	}
	if cfg.TraceSendFor > 0 {
		drain := cfg.Drain
		if drain <= 0 {
			drain = 30 * time.Second
		}
		window := cfg.TraceSendFor + drain
		if window < timeout {
			timeout = window
		}
	}
	rctx, cancel := context.WithTimeout(ctx, timeout)
	defer cancel()
	if cfg.Control != nil {
		watch := context.AfterFunc(rctx, func() { cfg.Control.stop("trace_timeout_or_parent_cancel") })
		defer watch()
	}

	if !quiet {
		fmt.Printf("回放轨迹 %s：%d 条（预热 %d + 计量 %d），计划跨度 %s\n",
			cfg.TracePath, len(recs), len(recs)-measured, measured, planned)
	}

	client := newProtocolHTTPClient(cfg)
	if err := warmTraceConnections(rctx, client, runCfg); err != nil {
		return nil, err
	}
	samples := runTraceReplay(rctx, runCfg, client, recs)

	// 统计窗口的终点取"全部跑完"的时刻：轨迹模式下没有人为截断，
	// 因此总吞吐（QPS）反映的是真实完工时间。
	res := summarize(runCfg, samples, time.Now())
	res.Control = cfg.Control
	res.TracePath = cfg.TracePath
	res.PlannedSpan = planned
	return res, nil
}
