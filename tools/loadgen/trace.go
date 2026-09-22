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
	"math/rand"
	"net/http"
	"os"
	"sort"
	"sync"
	"sync/atomic"
	"time"
)

// TraceRecord 是轨迹里的一条请求。
//
// 字段刻意保持"自解释"：任何人拿到这个 JSONL 都能看出两面收到的是什么，
// 不需要回头读生成代码。这是"可复算"的前提。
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
}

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
	total := warm + cfg.TraceCount
	if total <= warm {
		total = warm + 1
	}

	out := make([]TraceRecord, 0, total)
	for i := 0; i < total; i++ {
		var kind, prompt, sys string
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
			kind = "repeat"
			if n > 0 {
				prompt = dataset[idx]
			}
			if len(systemPrompts) > 0 {
				sys = systemPrompts[(i/n)%len(systemPrompts)]
			}
			out = append(out, TraceRecord{
				I:         i,
				AtMS:      int64(interval * float64(i)),
				Kind:      kind,
				Prompt:    prompt,
				System:    sys,
				MaxTokens: cfg.MaxTokens,
				Stream:    cfg.Stream,
				Warmup:    true,
			})
			continue
		}

		kind, prompt = pickTracePrompt(cfg, dataset, rnd, i)
		if len(systemPrompts) > 0 {
			// 与 runPhase 一致：每个请求独立挑一个前缀，
			// 使"前缀亲和"有可优化的对象（多前缀才有分散问题）。
			sys = systemPrompts[rnd.Intn(len(systemPrompts))]
		}
		out = append(out, TraceRecord{
			I:         i,
			AtMS:      int64(interval * float64(i)),
			Kind:      kind,
			Prompt:    prompt,
			System:    sys,
			MaxTokens: cfg.MaxTokens,
			Stream:    cfg.Stream,
		})
	}
	return out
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

// pickTracePrompt 按比例挑选重复请求或新请求（轨迹版本）。
//
// 与 pickPrompt 的唯一差别在"新请求的唯一性怎么来"：
//
//	原先用 time.Now().UnixNano()（19 位数字）做唯一后缀，恰好命中
//	缓存策略的银行卡号规则 `\b\d{16,19}\b`，于是**所有新请求都走了
//	BYPASS（不缓存）而不是 MISS**。实测网关侧 284 条新请求全部 BYPASS、
//	MISS 只有 1 条，就是这条误判造成的。
//
//	方向上的结论不变（新请求本来就不该命中），但"新请求不可缓存"应当来自
//	"内容唯一"这一设计，而不是敏感规则的误判——否则一旦规则调整，
//	实验形态会无声地改变。这里改用固定种子的 8 位十六进制标签：
//	长度不足以匹配任何一条敏感规则（手机号 11 位、银行卡 16~19 位、
//	身份证 18 位），且与墙钟无关，两面完全一致。
func pickTracePrompt(cfg Config, dataset []string, rnd *rand.Rand, i int) (kind string, prompt string) {
	if rnd.Float64() < cfg.RepeatRatio && len(dataset) > 0 {
		return "repeat", dataset[rnd.Intn(len(dataset))]
	}
	tag := uint32(i+1) * traceTagMultiplier
	return "new", fmt.Sprintf("请分析下面这个新问题并给出结论。任务号 q%08x。", tag)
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
		out = append(out, r)
	}
	if err := sc.Err(); err != nil {
		return nil, err
	}
	if len(out) == 0 {
		return nil, fmt.Errorf("轨迹为空: %s", path)
	}
	return out, nil
}

// runTraceReplay 严格按轨迹的计划时刻回放请求，直到全部跑完。
//
// 与 runPhase 的差别见文件头注释。这里额外记录 DispatchLagMS：
// 请求的**实际开始时刻 − 计划时刻**。它把"这个面跟不上供给速率"
// 从一句猜测变成一条可复算的数据。
//
// 分工：
//   - atomic 计数器把轨迹序号分给 worker，保证"第 i 条只被发出一次"；
//   - 每个 worker 在派发前等到该条的计划时刻，因此实际供给速率由轨迹
//     决定，而不是由 worker 抢步的快慢决定。这一点是"真开环"的核心：
//     跑得快的一面不会因此发出更多请求，两面收到的请求数严格相同。
func runTraceReplay(ctx context.Context, cfg Config, client *http.Client, recs []TraceRecord) []Sample {
	workers := cfg.Concurrency
	if workers < 1 {
		workers = 1
	}
	if workers > len(recs) {
		workers = len(recs)
	}

	start := time.Now()
	var (
		counter atomic.Int64
		mu      sync.Mutex
		samples []Sample
		wg      sync.WaitGroup
	)

	for w := 0; w < workers; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			local := make([]Sample, 0, 64)
			for {
				i := int(counter.Add(1)) - 1
				if i >= len(recs) || ctx.Err() != nil {
					break
				}
				rec := recs[i]

				// 等到该条的计划时刻。计划时刻已过则立即派发——
				// 这正是"这一个面已经落后于供给计划"的状态，
				// 迟到量会被记下来。
				due := start.Add(time.Duration(rec.AtMS) * time.Millisecond)
				if wait := time.Until(due); wait > 0 {
					t := time.NewTimer(wait)
					select {
					case <-ctx.Done():
					case <-t.C:
					}
					t.Stop()
				}
				// 按**实际**派发时刻算迟到量：请求真正发出的时间
				// 减去计划时间，正值表示这个面没跟上。
				lag := time.Since(due)
				if ctx.Err() != nil {
					break
				}

				s := doRequestWith(ctx, client, cfg, reqSpec{
					Index:       rec.I,
					TraceIndex:  rec.I,
					Warmup:      rec.Warmup,
					Kind:        rec.Kind,
					System:      rec.System,
					Prompt:      rec.Prompt,
					MaxTokens:   rec.MaxTokens,
					Stream:      rec.Stream,
					ScheduledAt: due,
					DispatchLag: float64(lag.Microseconds()) / 1000.0,
				})
				local = append(local, s)
			}
			mu.Lock()
			samples = append(samples, local...)
			mu.Unlock()
		}()
	}
	wg.Wait()

	// 按轨迹序号排序，使 CSV 能与轨迹文件逐行对照。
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
	if planned > 0 {
		runCfg.Duration = planned
	}
	// 轨迹自带速率：从相邻两条记录的计划间隔反推。
	//
	// 免得"忘了传 -rps"就让 rate_ok 与模式标签失真——轨迹本身就是供给计划，
	// 速率应当从计划里读出来，而不是再从命令行重复声明一次。
	if len(recs) > 1 {
		if iv := recs[1].AtMS - recs[0].AtMS; iv > 0 {
			runCfg.TargetRPS = 1000.0 / float64(iv)
		}
	}
	runCfg.TraceMode = true

	timeout := cfg.TraceTimeout
	if timeout <= 0 {
		timeout = 30 * time.Minute
	}
	rctx, cancel := context.WithTimeout(ctx, timeout)
	defer cancel()

	if !quiet {
		fmt.Printf("回放轨迹 %s：%d 条（预热 %d + 计量 %d），计划跨度 %s\n",
			cfg.TracePath, len(recs), len(recs)-measured, measured, planned)
	}

	client := newHTTPClient()
	samples := runTraceReplay(rctx, runCfg, client, recs)

	// 统计窗口的终点取"全部跑完"的时刻：轨迹模式下没有人为截断，
	// 因此总吞吐（QPS）反映的是真实完工时间。
	res := summarize(runCfg, samples, time.Now())
	res.TracePath = cfg.TracePath
	res.PlannedSpan = planned
	return res, nil
}
