// Command loadgen 是赛题"开启网关优化 vs 直连后端"对照压测的测量工具。
//
// 为什么自己写而不是直接用 wrk2 / Locust：
//
//  1. **需要逐请求的 TTFT 与 TPOT**。wrk2 只能给整体延迟分位数，
//     拿不到"首 Token 到达时刻"；而 TTFT 正是决赛的核心指标，
//     也是缓存与前缀复用唯一能直接改善的量。
//
//  2. **需要混合确定性流量**。赛题规定"50% 重复请求（考察缓存）
//     + 50% 随机新请求，持续 10 分钟"。重复请求必须来自一个**固定集合**
//     （否则无法复现），新请求必须**每次不同**（否则会污染缓存的考察）。
//     通用压测工具很难表达这个约束。
//
//  3. **需要产出可复算的原始数据**。报告里的每个百分比都必须能由
//     CSV 重算，因此这里逐请求落盘：request_id、路由实例、缓存状态、
//     TTFT、TPOT、Token 数、状态码。
//
// 同时提供 Locust 脚本（tools/locustfile.py）满足"附带压测工具配置截图"
// 的交付要求；本工具用于产出报告里的精确数据。
package main

import (
	"bufio"
	"bytes"
	"context"
	"encoding/csv"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"math/rand"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"
)

// version 由构建注入。
var version = "0.1.0"

// Config 是压测参数。
type Config struct {
	BaseURL string
	APIKey  string
	Model   string

	// Concurrency 是并发请求数。仅在未启用速率控制时决定实际负载。
	Concurrency int
	// TargetRPS 是**总**请求速率（req/s），由所有 worker 共同分摊。
	//
	// 为什么需要速率控制（开环压测）：
	//
	//	闭环压测（固定并发）下，网关因为缓存而变得更"快"，
	//	同样的 worker 会在同样的时间里发出更多请求，于是后端单位时间
	//	承接的流量反而更高，排队更深，P99 看起来更差。
	//	结果是"吞吐提升"与"延迟改善"互相干扰，无法回答
	//	"缓存到底有没有降低首字延迟"这个问题。
	//
	//	开环压测固定**供给速率**：两个面在相同时间窗内接受相同数量的请求。
	//	此时延迟差异才能干净地归因于被测系统。
	//
	// 设为 0 时退化为闭环模式（由并发数决定负载）。
	TargetRPS float64
	// DisableJitter 关闭开环模式下的派发抖动（仅用于复现问题）。
	DisableJitter bool
	// Duration 是持续时长。赛题规定 10 分钟。
	Duration time.Duration
	// Warmup 是预热时长，预热期的数据不计入统计。
	//
	// 预热的必要性：冷启动时连接未建立、实例 EWMA 信号为空、
	// 缓存未填充，这段数据会把结果系统性拉差。赛题未明确要求预热，
	// 但"先预热再分别运行"是可复现实验的基本要求。
	Warmup time.Duration

	// Drain 是阶段结束时等待在途请求跑完的宽限时长。
	//
	// 为什么需要 drain 而不是直接取消在途请求：
	//
	//	取消在途请求会让网关把"客户端离开"当成一次后端失败。
	//	实测一次窗口边界就会取消 5~10 个请求，连续 3 次即触发熔断，
	//	把一个完全健康的后端摘除 10 秒——测出来的 P99 与流量分布
	//	反映的是压测工具的行为，而不是被测系统。
	//
	// 宽限期必须有界：请求本身没有任何客户端超时（见 newHTTPClient），
	// 若某个请求永久挂起，无界等待会让压测永不结束。
	Drain time.Duration

	// RepeatRatio 是重复请求的占比。赛题规定 0.5。
	RepeatRatio float64
	// DatasetSize 是重复请求集合的大小。
	//
	// 取值很关键：太小说明热点极集中，缓存收益被高估；
	// 太大则命中率过低。用 200 条接近"高频问答"的真实形态。
	DatasetSize int

	// MaxTokens 是每个请求的最大输出长度。
	MaxTokens int
	// Stream 决定用流式还是非流式。TPOT 只有流式才能测到。
	Stream bool

	// SystemPromptTokens 控制 System Prompt 长度（用重复文本近似）。
	//
	// 赛题指定 32K 上下文。用长 System Prompt 是构造"前缀可复用"
	// 场景的关键——前缀缓存复用的就是这段内容。
	SystemPromptRepeats int

	// PrefixPool 是不同 System Prompt（前缀）的数量。
	//
	// 取 1 时全部请求共享同一个前缀；取 N>1 时请求在前 N 个前缀间随机分布，
	// 这才让"前缀亲和"有可优化的对象：不加亲和时每个前缀被分散到多个实例，
	// 每个实例都得重新 prefill；加了亲和后同前缀请求收敛到同一实例，
	// 该实例的前缀缓存命中率上升、prefill 变短。
	//
	// 实测教训：PrefixPool=1 时亲和做得好与不好在数据上完全没有差别
	// （开启 479ms、关闭 451.7ms，差异在噪声内），因为每个实例服务过一次
	// 之后就都记住了那个唯一的前缀。**用单前缀负载去评估前缀亲和是无效实验。**
	PrefixPool int

	// TenantHeader 指定租户头，用于避免压测流量被限流。
	TenantHeader string

	// CSVPath 是原始数据落盘路径。
	CSVPath string
	// Label 是本次运行的标签（例如 baseline / gateway），写入 CSV 便于对比。
	Label string

	// TracePath 非空时进入**固定轨迹回放**模式（见 trace.go）：
	// 请求内容、顺序、计划派发时刻全部来自这份 JSONL，与墙钟无关。
	TracePath string
	// TraceCount 是轨迹里计量段的请求条数（不含预热）。
	TraceCount int
	// TraceSeed 是轨迹生成的固定随机种子。它把"输入"变成常量：
	// 同样的参数在任何时刻生成逐字节相同的轨迹。
	TraceSeed int64
	// TraceTimeout 是回放的兜底超时。轨迹模式不设窗口截断，
	// 因此需要一个上限防止单个挂死请求让整轮永不结束。
	TraceTimeout time.Duration
	// TraceMode 标记本次运行是否为轨迹回放（影响汇总里的口径说明）。
	TraceMode bool
	// PlannedSpan 是轨迹的计划跨度（最后一条的计划时刻）。
	PlannedSpan time.Duration
}

// Sample 是一次请求的测量结果。
type Sample struct {
	Index      int
	RequestID  string
	Kind       string // "repeat" 或 "new"
	BackendID  string
	CacheState string
	StatusCode int
	// TTFTMS 是首 Token 延迟（毫秒）。非流式请求为总耗时。
	TTFTMS float64
	// TPOTMS 是每输出 Token 耗时（毫秒）。无法测得时为 0。
	TPOTMS float64
	// TotalMS 是请求总耗时。
	TotalMS float64
	// PromptTokens / CompletionTokens 来自 usage。
	PromptTokens     int
	CompletionTokens int
	// Error 非空表示该请求失败。
	Error string
	// InFlight 表示该请求在压测窗口结束时仍在进行，被主动取消。
	//
	// 必须与"真正的失败"区分开：测量窗口是硬边界，边界上必然有
	// 若干请求正在飞行。把它们计入失败率会让报告出现假的错误率，
	// 而且这个比例随并发升高而增大，会误导"高并发下网关不稳定"的结论。
	InFlight  bool
	StartedAt time.Time

	// TraceIndex 是这条样本对应的轨迹序号（非轨迹模式恒为 0）。
	// 它是两面配对的键：只有把"基线的第 i 条"和"网关的第 i 条"
	// 放在一起比，延迟差异才排除了输入差异。
	TraceIndex int
	// Warmup 表示该样本来自预热段：写入 CSV 以保持原始数据完整，
	// 但不参与统计。
	Warmup bool
	// DispatchLagMS 是"实际派发时刻 − 计划派发时刻"（毫秒）。
	//
	// 它回答一个容易被忽略的问题：这一面到底撑住了额定供给速率吗？
	// 持续为正且量级接近请求耗时，说明这个面已经饱和、开始积压——
	// 此时"请求数相同"仍然成立（轨迹保证），但"负载相同"已经不成立，
	// 因为积压本身就是排队延迟的来源。
	DispatchLagMS float64
}

// Result 是一次压测的汇总。
type Result struct {
	Label       string
	BaseURL     string
	Concurrency int
	// TargetRPS 是每个 worker 的目标速率（0 表示闭环模式）。
	TargetRPS float64
	// Mode 是负载模式：open（开环，固定速率）或 closed（闭环，固定并发）。
	Mode     string
	Duration time.Duration

	Samples []Sample

	// 成功与失败
	Total    int
	Success  int
	Failed   int
	InFlight int

	// 延迟分位数（毫秒）
	TTFTMean float64
	TTFTP50  float64
	TTFTP95  float64
	TTFTP99  float64
	TPOTMean float64
	TPOTP50  float64
	TPOTP99  float64
	TotalP99 float64

	// 吞吐
	QPS          float64
	TokensPerSec float64

	// 缓存
	CacheHits   int
	CacheMerged int
	CacheMiss   int
	CacheBypass int

	// 按请求类型拆分（报告需要切片对比，防止缓存命中掩盖网关开销）
	RepeatTTFTP99 float64
	NewTTFTP99    float64
	RepeatCount   int
	NewCount      int

	// OfferedRate 是本窗口"实际派发出去"的速率（req/s）。
	//
	// 开环模式的立论前提是"两个面在相同时间窗内接受相同数量的请求"。
	// 但只要 worker 数不够，这个前提就会静默失效：
	// 每个 worker 必须等上一个请求返回才能取下一个节拍，
	// 于是实际速率被压到 workers/平均耗时，与设定的 TargetRPS 无关。
	//
	// 实测踩过这个坑：8 个 worker、请求耗时约 0.75s 时，
	// 目标 23 req/s 实际只发出 10.7 req/s；而两个面的耗时不同，
	// 发出的请求数也就不同——对照实验的公平前提被破坏，
	// 表面上却只看到"网关吞吐更高"这种像是优点的结论。
	OfferedRate float64
	// RateDeficitPct 是相对 TargetRPS 的缺口百分比。
	// 显著大于 0 说明本次运行**不是**有效的开环实验。
	RateDeficitPct float64
	// RateOK 表示实际派发速率是否达到目标的 95%。
	RateOK bool

	// WarmupSamples 是被排除在统计之外的预热样本数。
	WarmupSamples int

	// ByCache 按缓存状态拆分延迟。
	//
	// 为什么必须有这个拆分：网关面约一半请求命中缓存（一次性回放整段回答），
	// 这些请求的 TTFT 只有几毫秒，会把"整体 TTFT"整体拉低；
	// 而它们**没有逐 Token 时间序列**，所以也不进 TPOT。
	// 于是"网关 TPOT"实际只是"未命中那部分请求的 TPOT"，
	// 与基线的全体请求 TPOT 不是同一批样本。
	// 把整体与未命中分开报，是这两个指标能被正确解读的前提。
	ByCache map[string]CacheStat

	// 派发迟到量的分布（轨迹模式）。
	LagP50 float64
	LagP95 float64
	LagP99 float64
	LagMax float64

	// TracePath / TraceMode / PlannedSpan 说明本次是否轨迹回放。
	TracePath   string
	TraceMode   bool
	PlannedSpan time.Duration
}

// CacheStat 是某一缓存状态下的延迟统计。
type CacheStat struct {
	Count    int
	TTFTP50  float64
	TTFTP95  float64
	TTFTP99  float64
	TTFTMean float64
	TPOTMean float64
	TPOTP99  float64
}

// cacheAcc 是 summarize 内部按缓存状态分桶的累加器。
type cacheAcc struct {
	ttft []float64
	tpot []float64
}

func main() {
	if err := run(); err != nil {
		fmt.Fprintf(os.Stderr, "压测失败: %v\n", err)
		os.Exit(1)
	}
}

func run() error {
	var (
		baseURL    = flag.String("url", "http://127.0.0.1:8080", "目标地址（网关或直连后端）")
		apiKey     = flag.String("key", "sk-dev-local-only", "API Key")
		model      = flag.String("model", "qwen2.5-14b-instruct", "模型名")
		conc       = flag.Int("concurrency", 8, "并发数（worker 数）")
		rps        = flag.Float64("rps", 0, "【开环】总请求速率（req/s），由所有 worker 共同分摊。0 表示闭环模式（由并发决定负载）")
		noJitter   = flag.Bool("no-jitter", false, "关闭开环模式下的派发抖动（抖动用于消除 worker 同步造成的周期性突发）")
		duration   = flag.Duration("duration", 60*time.Second, "压测持续时长")
		warmup     = flag.Duration("warmup", 10*time.Second, "预热时长（数据不计入统计）")
		drain      = flag.Duration("drain", 5*time.Second, "阶段结束时等待在途请求跑完的宽限时长（避免取消请求被网关误判为后端故障）")
		repeat     = flag.Float64("repeat-ratio", 0.5, "重复请求占比（赛题规定 0.5）")
		dataset    = flag.Int("dataset-size", 200, "重复请求集合大小")
		maxTokens  = flag.Int("max-tokens", 64, "单请求最大输出 Token 数")
		stream     = flag.Bool("stream", true, "是否使用流式请求（TPOT 需流式）")
		sysRepeat  = flag.Int("system-prompt-repeats", 40, "System Prompt 重复段数（模拟长前缀）")
		prefixPool = flag.Int("prefix-pool", 1, "不同 System Prompt（前缀）的数量。>1 才能有效评估前缀亲和的价值")
		tenant     = flag.String("tenant", "loadtest", "租户头，避免被限流")
		csvPath    = flag.String("csv", "", "原始数据输出路径（CSV）；相对路径会相对 -out-dir 解析，留空则落在 -out-dir 下")
		label      = flag.String("label", "run", "本次运行标签，写入 CSV")
		quiet      = flag.Bool("quiet", false, "减少输出")
		outDir     = flag.String("out-dir", "", "产物目录（必须是绝对路径）。留空时依次取 MAAS_GATEWAY_ARTIFACTS_ROOT、可执行文件同级的 artifacts 目录")

		tracePath    = flag.String("trace", "", "【固定轨迹】回放这份 JSONL 轨迹（与 -rps/-duration 的随机流量互斥）。生成见 -trace-out")
		traceOut     = flag.String("trace-out", "", "【固定轨迹】只生成轨迹文件到该路径，不发压")
		traceCount   = flag.Int("trace-count", 0, "轨迹里计量段请求条数（0 = 按 -rps × -duration 推导）")
		traceSeed    = flag.Int64("trace-seed", 20260919, "轨迹生成的固定随机种子（与墙钟无关，保证可复现）")
		traceTimeout = flag.Duration("trace-timeout", 30*time.Minute, "轨迹回放的兜底超时（轨迹模式不设窗口截断，仅防单个请求挂死）")
	)
	flag.Parse()

	// 产物目录必须是绝对路径：压测可能从任意工作目录启动，
	// 用相对路径会让 CSV/轨迹散落在不可预期的地方（对应 path-and-naming-standard 的绝对路径政策）。
	artifactsDir, err := resolveArtifactsDir(*outDir)
	if err != nil {
		return err
	}
	fmt.Fprintf(os.Stderr, "[loadgen] 产物目录（绝对路径）: %s\n", artifactsDir)
	if err := os.MkdirAll(artifactsDir, 0o755); err != nil {
		return err
	}

	if *csvPath == "" {
		*csvPath = filepath.Join(artifactsDir, fmt.Sprintf("load_%s.csv", *label))
	} else if !filepath.IsAbs(*csvPath) {
		*csvPath = filepath.Join(artifactsDir, *csvPath)
	}
	// 轨迹文件的相对路径同样相对产物目录解析，绝不落到当前工作目录。
	if *traceOut != "" && !filepath.IsAbs(*traceOut) {
		*traceOut = filepath.Join(artifactsDir, *traceOut)
	}
	if *tracePath != "" && !filepath.IsAbs(*tracePath) {
		*tracePath = filepath.Join(artifactsDir, *tracePath)
	}

	cfg := Config{
		BaseURL:             strings.TrimRight(*baseURL, "/"),
		APIKey:              *apiKey,
		Model:               *model,
		Concurrency:         *conc,
		TargetRPS:           *rps,
		DisableJitter:       *noJitter,
		Duration:            *duration,
		Warmup:              *warmup,
		Drain:               *drain,
		RepeatRatio:         *repeat,
		DatasetSize:         *dataset,
		MaxTokens:           *maxTokens,
		Stream:              *stream,
		SystemPromptRepeats: *sysRepeat,
		PrefixPool:          *prefixPool,
		TenantHeader:        *tenant,
		CSVPath:             *csvPath,
		Label:               *label,
		TracePath:           *tracePath,
		TraceCount:          *traceCount,
		TraceSeed:           *traceSeed,
		TraceTimeout:        *traceTimeout,
	}
	if cfg.TraceCount <= 0 && cfg.TargetRPS > 0 {
		cfg.TraceCount = int(cfg.TargetRPS * cfg.Duration.Seconds())
	}

	// --- 轨迹生成：只把"输入"固化成工件，不发压 ---
	//
	// 生成与回放分开，是为了让"我们测的是什么"成为一份可以被评审直接查看、
	// 逐行 diff 的文件，而不是压测工具内部的随机数状态。
	if *traceOut != "" {
		recs := buildTrace(cfg)
		if err := writeTrace(recs, *traceOut); err != nil {
			return fmt.Errorf("写轨迹失败: %w", err)
		}
		warm := warmupRecordCount(cfg)
		fmt.Printf("轨迹已生成: %s\n", *traceOut)
		fmt.Printf("  总条数=%d（预热 %d + 计量 %d）  计划速率=%.2f req/s  间隔=%.0fms\n",
			len(recs), warm, len(recs)-warm, cfg.TargetRPS, traceIntervalMS(cfg))
		fmt.Printf("  重复请求占比=%.0f%%  重复集合=%d  前缀池=%d  max_tokens=%d  种子=%d\n",
			cfg.RepeatRatio*100, cfg.DatasetSize, cfg.PrefixPool, cfg.MaxTokens, cfg.TraceSeed)
		return nil
	}

	var res *Result
	// err 已在上方解析产物目录时声明，这里直接复用。
	if cfg.TracePath != "" {
		res, err = RunTrace(context.Background(), cfg, *quiet)
	} else {
		res, err = Run(context.Background(), cfg, *quiet)
	}
	if err != nil {
		return err
	}

	PrintResult(res, *quiet)

	if err := writeCSV(res, cfg.CSVPath); err != nil {
		return fmt.Errorf("写 CSV 失败: %w", err)
	}
	if !*quiet {
		fmt.Printf("\n原始数据已写入: %s（%d 条请求级记录）\n", cfg.CSVPath, len(res.Samples))
	}

	// 汇总也落盘一份 JSON，便于后续脚本自动绘图与对比。
	summaryPath := strings.TrimSuffix(cfg.CSVPath, ".csv") + "_summary.json"
	if err := writeSummary(res, summaryPath); err != nil {
		return fmt.Errorf("写汇总失败: %w", err)
	}
	if !*quiet {
		fmt.Printf("汇总已写入: %s\n", summaryPath)
	}
	return nil
}

// Run 执行一次压测。
func Run(ctx context.Context, cfg Config, quiet bool) (*Result, error) {
	dataset := buildDataset(cfg)
	systemPrompts := buildSystemPrompts(cfg)

	client := newHTTPClient()

	// 预热：让连接池建立、实例信号收敛、缓存填充。
	// 预热数据全部丢弃。
	//
	// 两个 context 的分工（这是修复"窗口边界取消请求"的关键）：
	//
	//	dispatchCtx 只控制"还能不能派发新请求"，到点即结束；
	//	reqCtx      是请求自身的生命周期，比 dispatchCtx 多留 Drain 宽限，
	//	            使窗口结束时**在途请求自然跑完**。
	//
	// 曾经两者是同一个 context：窗口一到，所有在途请求被取消，
	// 网关侧看到的是客户端断开。若网关把它记成后端失败，
	// 每次窗口边界都会给后端投 5~10 票失败，足以熔断健康实例。
	if cfg.Warmup > 0 {
		if !quiet {
			fmt.Printf("预热 %s ...\n", cfg.Warmup)
		}
		warmDispatch, cancelWarm := context.WithTimeout(ctx, cfg.Warmup)
		warmReq, cancelWarmReq := context.WithTimeout(ctx, cfg.Warmup+cfg.Drain)
		runPhase(warmDispatch, warmReq, cfg, client, dataset, systemPrompts, true)
		cancelWarmReq()
		cancelWarm()
	}

	if !quiet {
		if cfg.TargetRPS > 0 {
			fmt.Printf("正式压测 %s【开环】总速率 %.1f req/s（%d workers 共同分摊，重复请求占比 %.0f%%）...\n",
				cfg.Duration, cfg.TargetRPS, cfg.Concurrency, cfg.RepeatRatio*100)
		} else {
			fmt.Printf("正式压测 %s【闭环】并发 %d（重复请求占比 %.0f%%）...\n",
				cfg.Duration, cfg.Concurrency, cfg.RepeatRatio*100)
		}
	}

	deadline := time.Now().Add(cfg.Duration)
	runDispatch, cancelRun := context.WithDeadline(ctx, deadline)
	// 请求 context 额外留出 Drain：窗口结束前发出的请求要能跑完，
	// 否则它们既丢失了有效样本，又会在网关侧制造一批假故障。
	runReq, cancelRunReq := context.WithDeadline(ctx, deadline.Add(cfg.Drain))
	defer cancelRunReq()

	samples := runPhase(runDispatch, runReq, cfg, client, dataset, systemPrompts, false)
	cancelRun()
	return summarize(cfg, samples, deadline), nil
}

// runPhase 执行一个阶段的并发请求。
//
// 两个 context 参数的分工：
//
//	dispatchCtx 决定"还能不能派发新请求"，到点即停止派发；
//	reqCtx      是每个请求自身的生命周期，通常比 dispatchCtx 多留一段
//	            宽限，使阶段结束时在途请求能自然跑完（drain）。
//
// 分成两个而不是共用一个：共用时窗口一到就会取消在途请求，
// 网关会把这种"客户端离开"误判成后端故障并投熔断票。
//
// 两种负载模式：
//
//	闭环（cfg.TargetRPS == 0）：每个 worker 一拿到响应就发下一个请求。
//	    实际速率由系统速度决定。适合测"最大吞吐能力"。
//
//	开环（cfg.TargetRPS > 0）：用一个统一节拍器按固定速率派发请求，
//	    每个 worker 发完一个请求后回到节拍器等待下一个节拍。
//	    实际速率由节拍器决定，与系统快慢无关。
//	    适合测"额定负载下的延迟"，也是对照实验应当采用的方式。
func runPhase(
	dispatchCtx context.Context,
	reqCtx context.Context,
	cfg Config,
	client *http.Client,
	dataset []string,
	systemPrompts []string,
	discard bool,
) []Sample {
	var (
		mu      sync.Mutex
		samples []Sample
		counter atomic.Int64
		wg      sync.WaitGroup
	)

	// 构造统一节拍器。
	//
	// 关键实现细节：节拍器是**全局**的——一个 ticker，一个 channel，
	// 所有 worker 从同一个 channel 里抢节拍。因此 ticker 的周期就是
	// **整体**请求间隔，总速率恰好等于 1/interval。
	//
	// 曾经写成"每个 worker 一个 ticker"的等价形式（共享 channel 但按
	// per-worker 速率计算周期），结果是所有 worker 抢同一个 channel，
	// 每个节拍只有一个 worker 拿到 → 实际速率只有设定的 1/N。
	// 这类错误在压测工具里很隐蔽：数据看起来正常，只是量级不对。
	//
	// 加入抖动（jitter）的原因：不加抖动时所有 worker 会被 ticker 同步，
	// 每次节拍同时释放 N 个请求，形成周期性突发。
	// 在 16 并发 + 14 req/s 下这会造成后端瞬时并发尖峰，
	// 把 P99 抬高到不反映真实负载的水平——实测中出现过 1200ms 的尖峰，
	// 而稳态只有约 670ms。
	//
	// 真实流量不会是完美同步的。抖动把派发时刻均匀化，
	// 既保留总速率不变（抖动是对称的），又消除人为突发。
	var tick <-chan time.Time
	var jitterMax time.Duration
	if cfg.TargetRPS > 0 {
		interval := time.Duration(float64(time.Second) / cfg.TargetRPS)
		if interval < time.Microsecond {
			interval = time.Microsecond
		}
		ticker := time.NewTicker(interval)
		defer ticker.Stop()
		tick = ticker.C

		// 抖动幅度 = 一个节拍间隔，可配置为 0 以关闭（便于复现问题）。
		if !cfg.DisableJitter {
			jitterMax = interval
		}
	}

	// 每个 worker 用独立随机源：共享一个 rand 会有锁竞争，
	// 而锁竞争会污染延迟测量——测出来的可能是压测工具自己的开销。
	for w := 0; w < cfg.Concurrency; w++ {
		wg.Add(1)
		go func(worker int) {
			defer wg.Done()
			rnd := rand.New(rand.NewSource(time.Now().UnixNano() + int64(worker)*7919))
			local := make([]Sample, 0, 256)

			for {
				if dispatchCtx.Err() != nil {
					break
				}

				// 开环模式：等待下一个节拍，再加一点抖动。
				//
				// 抖动的作用是把"同时释放 N 个请求"摊开成随机分布，
				// 与真实流量一致。不加抖动时 ticker 会把所有 worker 同步，
				// 形成周期性突发——那是压测工具的人为产物，不是真实形态。
				//
				// 抖动的期望为 interval/2，因此平均派发间隔仍然是 interval；
				// 虽然会引入极小的速率偏差（因为间隙与延迟无关），
				// 但它消除突发的收益远大于这点偏差。
				if tick != nil {
					select {
					case <-dispatchCtx.Done():
						break
					case <-tick:
					}
					if dispatchCtx.Err() != nil {
						break
					}
					if jitterMax > 0 {
						select {
						case <-dispatchCtx.Done():
							break
						case <-time.After(time.Duration(rnd.Int63n(int64(jitterMax)))):
						}
						if dispatchCtx.Err() != nil {
							break
						}
					}
				}

				idx := int(counter.Add(1))
				kind, prompt := pickPrompt(cfg, dataset, rnd)

				// 每个请求独立挑一个前缀。
				//
				// 前缀分布是"前缀亲和"有没有可优化对象的前提：
				// 多个前缀时，请求随机落点会让每个前缀分散到多个实例，
				// 亲和的价值才体现得出来。单前缀时所有实例都记住了它，
				// 亲和的效果恒为零——那样的实验无法证明任何结论。
				sysPrompt := ""
				if len(systemPrompts) > 0 {
					sysPrompt = systemPrompts[rnd.Intn(len(systemPrompts))]
				}

				// 请求用 reqCtx：它与派发窗口解耦，
				// 因此在窗口结束时仍能跑完，而不是被取消。
				// 取消会在网关侧被记成一次后端故障（见 Config.Drain）。
				s := doRequest(reqCtx, client, cfg, sysPrompt, prompt, kind, idx)
				local = append(local, s)
			}

			if discard {
				return
			}
			mu.Lock()
			samples = append(samples, local...)
			mu.Unlock()
		}(w)
	}
	wg.Wait()

	return samples
}

// pickPrompt 按比例挑选重复请求或新请求。
//
// 这个函数是压测公平性的核心：
//   - 重复请求必须从**固定集合**中取，且整轮压测内保持一致，
//     否则"缓存"这一考察对象就不成立；
//   - 新请求必须每次都不同，否则它们也会命中缓存，
//     人为抬高命中率、低估网关的未命中开销。
func pickPrompt(cfg Config, dataset []string, rnd *rand.Rand) (kind string, prompt string) {
	if rnd.Float64() < cfg.RepeatRatio {
		return "repeat", dataset[rnd.Intn(len(dataset))]
	}
	// 新请求：时间戳 + 随机数保证全局唯一。
	return "new", fmt.Sprintf(
		"请分析下面这个新问题并给出结论。问题编号 %d-%d-%d。",
		time.Now().UnixNano(), rnd.Int63(), rnd.Intn(1_000_000))
}

// buildDataset 构造固定的重复请求集合。
//
// 集合内容在进程内固定（由索引派生），因此同一份代码每次运行
// 产生的数据集完全一致——这是"结论可复现"的前提。
func buildDataset(cfg Config) []string {
	out := make([]string, 0, cfg.DatasetSize)
	for i := 0; i < cfg.DatasetSize; i++ {
		out = append(out, fmt.Sprintf(
			"高频问答第 %d 题：请简要说明该主题的三个要点。", i))
	}
	return out
}

// buildSystemPrompts 构造 PrefixPool 个**不同**的长 System Prompt。
//
// 为什么需要多个不同前缀（而不是一个）：
//
//	前缀亲和优化要解决的问题是"同一个前缀被分散到了多个实例，
//	导致每个实例都要重新 prefill"。若整个压测只有**一个**前缀，
//	每个实例服务过一次之后就都记住了它，亲和做得好与不好没有区别
//	——实测正是如此：开启与关闭亲和的 P99 分别是 479ms 与 451.7ms，
//	差异落在噪声内，无法证明亲和的价值。
//
//	真实流量一定有多个不同的系统提示 / 多轮会话前缀。用 PrefixPool
//	模拟这一点，亲和才有可优化的对象：不加亲和时请求随机落到各实例，
//	每个前缀被分散；加上亲和后同前缀请求会收敛到同一实例，
//	该实例的前缀缓存命中率显著提高，prefill 延迟随之下降。
func buildSystemPrompts(cfg Config) []string {
	if cfg.SystemPromptRepeats <= 0 {
		return nil
	}
	n := cfg.PrefixPool
	if n <= 0 {
		n = 1
	}

	paragraph := "规范要求：回答需结构清晰、先给结论再展开、避免冗余表述、数据必须可验证。" +
		"在多级缓存场景下，还需要说明缓存一致性、失效策略与命中率之间的关系。\n"

	out := make([]string, 0, n)
	for k := 0; k < n; k++ {
		var sb strings.Builder
		// 角色描述里带上编号，使每个前缀**确实不同**——
		// 否则 n 份前缀内容完全一样，等于又退化成一个前缀。
		fmt.Fprintf(&sb, "你是第 %d 号资深技术专家，请严格按规范回答问题。\n", k+1)
		for i := 0; i < cfg.SystemPromptRepeats; i++ {
			sb.WriteString(paragraph)
		}
		out = append(out, sb.String())
	}
	return out
}

// buildSystemPrompt 保留单前缀版本，供不关心前缀分布的调用方使用。
//
// 长度是前缀缓存能否见效的关键：System Prompt 越长，
// prefill 阶段的开销占比越高，前缀复用的收益越明显。
// 赛题指定 32K 上下文，这里用重复段落近似构造一个长前缀。
func buildSystemPrompt(cfg Config) string {
	prompts := buildSystemPrompts(cfg)
	if len(prompts) == 0 {
		return ""
	}
	return prompts[0]
}

// newHTTPClient 创建压测用的 HTTP 客户端。
//
// 关键取舍：不设置 Client.Timeout。大模型流式生成可能持续数十秒，
// 客户端总超时会切断连接并污染 TPOT 统计。超时由 context 控制。
func newHTTPClient() *http.Client {
	return &http.Client{
		Transport: &http.Transport{
			MaxIdleConns:        512,
			MaxIdleConnsPerHost: 256,
			IdleConnTimeout:     90 * time.Second,
			// 关闭压缩：避免解压开销混入延迟测量。
			DisableCompression: true,
		},
	}
}

// reqSpec 描述"要发哪一条请求"。
//
// 抽出来的原因：轨迹回放需要逐条指定 Prompt / System / max_tokens / stream，
// 而开环与闭环模式这些字段来自 Config。若给两条路径各写一份 HTTP 逻辑，
// 两面（以及两种模式）的测量口径迟早会漂移——那正是对照实验最怕的事。
type reqSpec struct {
	Index      int
	TraceIndex int
	Warmup     bool
	Kind       string
	System     string
	Prompt     string
	MaxTokens  int
	Stream     bool
	// CacheCtl 是 Cache-Control 请求头，用于显式要求绕过缓存（BYPASS 对照）。
	CacheCtl string
	// ScheduledAt / DispatchLag 记录"计划派发时刻"与迟到量。
	ScheduledAt time.Time
	DispatchLag float64
}

// doRequest 执行一次请求并测量指标（由当前负载模式推导请求参数）。
func doRequest(
	ctx context.Context,
	client *http.Client,
	cfg Config,
	systemPrompt, prompt, kind string,
	idx int,
) Sample {
	return doRequestWith(ctx, client, cfg, reqSpec{
		Index:     idx,
		Kind:      kind,
		System:    systemPrompt,
		Prompt:    prompt,
		MaxTokens: cfg.MaxTokens,
		Stream:    cfg.Stream,
	})
}

// doRequestWith 执行一次请求并测量指标。
func doRequestWith(
	ctx context.Context,
	client *http.Client,
	cfg Config,
	spec reqSpec,
) Sample {
	s := Sample{
		Index:         spec.Index,
		TraceIndex:    spec.TraceIndex,
		Warmup:        spec.Warmup,
		Kind:          spec.Kind,
		StartedAt:     time.Now(),
		DispatchLagMS: spec.DispatchLag,
	}

	messages := make([]map[string]string, 0, 2)
	if spec.System != "" {
		messages = append(messages, map[string]string{"role": "system", "content": spec.System})
	}
	messages = append(messages, map[string]string{"role": "user", "content": spec.Prompt})

	payload := map[string]any{
		"model":       cfg.Model,
		"messages":    messages,
		"temperature": 0, // temperature>0 会被缓存门控拒绝，压测必须用 0 才测得到缓存
		"max_tokens":  spec.MaxTokens,
		"stream":      spec.Stream,
	}

	// 流式请求必须显式要求返回 usage。
	//
	// 这是 OpenAI 规范的行为：流式响应默认**不**在末尾附带 usage 块，
	// 只有 stream_options.include_usage=true 时才会带。
	//
	// 这个疏漏的后果不是"少一个字段"，而是**整个 TPOT 指标报废**：
	// TPOT 必须用真实的 completion_tokens 计算（分片数取决于引擎的分块策略，
	// 用它算出的值跨引擎不可比），拿不到 usage 就只能留 0。
	//
	// 实测踩过：接真机（llama.cpp）后 TPOT 与 tokens/s 全为 0，
	// 而接自研 Mock 时正常——因为 Mock 无条件附带 usage，
	// 把"客户端没要"这个差异掩盖掉了。**只有换成真机才会暴露**。
	if spec.Stream {
		payload["stream_options"] = map[string]any{"include_usage": true}
	}
	body, err := json.Marshal(payload)
	if err != nil {
		s.Error = err.Error()
		return s
	}

	start := time.Now()
	req, err := http.NewRequestWithContext(ctx, http.MethodPost,
		cfg.BaseURL+"/v1/chat/completions", bytes.NewReader(body))
	if err != nil {
		s.Error = err.Error()
		return s
	}
	req.Header.Set("Content-Type", "application/json")
	if cfg.APIKey != "" {
		req.Header.Set("Authorization", "Bearer "+cfg.APIKey)
	}
	if cfg.TenantHeader != "" {
		req.Header.Set("X-Tenant-Id", cfg.TenantHeader)
	}
	if spec.Stream {
		req.Header.Set("Accept", "text/event-stream")
	}
	if spec.CacheCtl != "" {
		req.Header.Set("Cache-Control", spec.CacheCtl)
	}

	resp, err := client.Do(req)
	if err != nil {
		s.TotalMS = msSince(start)
		s.TTFTMS = s.TotalMS
		if ctx.Err() != nil {
			// 请求 context 结束 = Drain 宽限已过仍未返回。
			// 这类样本的耗时被窗口截断，不代表真实延迟，
			// 因此单独标记为 InFlight，不参与延迟与失败率统计。
			//
			// 正常情况下走不到这里：窗口结束只停止**派发**，
			// 在途请求会用 Drain 的宽限跑完（见 Config.Drain）。
			s.InFlight = true
			s.Error = "Drain 宽限内仍未返回"
		} else {
			s.Error = err.Error()
		}
		return s
	}
	defer func() { _ = resp.Body.Close() }()

	s.StatusCode = resp.StatusCode
	s.RequestID = resp.Header.Get("X-Request-Id")
	s.BackendID = resp.Header.Get("X-Backend-Id")
	s.CacheState = resp.Header.Get("X-Cache-Status")

	if spec.Stream {
		measureStream(resp.Body, &s, start)
	} else {
		measureWhole(resp.Body, &s, start)
	}
	return s
}

// measureStream 逐行读取 SSE，记录首 Token 时刻与总时长。
func measureStream(r io.Reader, s *Sample, start time.Time) {
	reader := bufio.NewReaderSize(r, 64<<10)
	var (
		firstTokenAt time.Time
		lastTokenAt  time.Time
		completion   int
		prompt       int
		seenDone     bool
	)

	for {
		line, err := reader.ReadBytes('\n')
		if len(line) > 0 {
			trimmed := bytes.TrimSpace(line)
			if bytes.HasPrefix(trimmed, []byte("data: ")) {
				payload := bytes.TrimPrefix(trimmed, []byte("data: "))
				if bytes.Equal(payload, []byte("[DONE]")) {
					seenDone = true
				} else if firstTokenAt.IsZero() {
					// 首个数据块到达即视为首 Token。
					//
					// 这里刻意不解析 JSON 判断是否有 content：
					// OpenAI 流的首个 chunk 只带 role、不带正文。
					// 若等到有正文才算 TTFT，会系统性高估首 Token 延迟，
					// 而且高估幅度取决于引擎的分块策略，不可比。
					firstTokenAt = time.Now()
				} else {
					lastTokenAt = time.Now()
				}
				if p, c, ok := extractUsage(payload); ok {
					prompt, completion = p, c
				}
			}
		}
		if err != nil {
			break
		}
	}

	end := time.Now()
	s.TotalMS = float64(end.Sub(start).Microseconds()) / 1000.0
	if !firstTokenAt.IsZero() {
		s.TTFTMS = float64(firstTokenAt.Sub(start).Microseconds()) / 1000.0
	} else {
		s.TTFTMS = s.TotalMS
	}

	s.PromptTokens = prompt
	s.CompletionTokens = completion

	// TPOT = (最后 Token 时刻 − 首 Token 时刻) / (输出 Token 数 − 1)
	//
	// 只有在拿到 usage 时才计算。拿不到 usage 就用分片数近似是不行的：
	// 分片边界取决于引擎的分块策略，用它算出的 TPOT 跨引擎不可比。
	if completion > 1 && !lastTokenAt.IsZero() {
		genMS := float64(lastTokenAt.Sub(firstTokenAt).Microseconds()) / 1000.0
		if genMS > 0 {
			s.TPOTMS = genMS / float64(completion-1)
		}
	}

	if s.StatusCode != 200 {
		s.Error = "HTTP " + strconv.Itoa(s.StatusCode)
	} else if !seenDone {
		// 缺 [DONE] 说明流被截断，数据不可用。
		s.Error = "流未正常结束（缺少 [DONE]）"
	}
}

// measureWhole 读取完整响应体。
func measureWhole(r io.Reader, s *Sample, start time.Time) {
	data, err := io.ReadAll(io.LimitReader(r, 32<<20))
	end := time.Now()
	s.TotalMS = float64(end.Sub(start).Microseconds()) / 1000.0
	// 非流式拿不到真实首 Token 时刻，用总耗时作为上界。
	// 这个口径与网关内部的记录保持一致，保证可比。
	s.TTFTMS = s.TotalMS

	if err != nil {
		s.Error = err.Error()
		return
	}
	if p, c, ok := extractUsage(data); ok {
		s.PromptTokens = p
		s.CompletionTokens = c
	}
	// 非流式无法测 TPOT：没有逐 Token 的时间信息。
	// 留 0 而不是用 total/completion 近似——那会把 TTFT 也算进生成阶段，
	// 系统性低估 TPOT，写进报告会误导结论。
	if s.StatusCode != 200 {
		s.Error = "HTTP " + strconv.Itoa(s.StatusCode)
	}
}

// extractUsage 从 JSON 中提取 usage。
func extractUsage(data []byte) (prompt, completion int, ok bool) {
	if !bytes.Contains(data, []byte(`"usage"`)) {
		return 0, 0, false
	}
	var doc struct {
		Usage *struct {
			PromptTokens     int `json:"prompt_tokens"`
			CompletionTokens int `json:"completion_tokens"`
		} `json:"usage"`
	}
	if err := json.Unmarshal(data, &doc); err != nil || doc.Usage == nil {
		return 0, 0, false
	}
	return doc.Usage.PromptTokens, doc.Usage.CompletionTokens, true
}

func msSince(t time.Time) float64 {
	return float64(time.Since(t).Microseconds()) / 1000.0
}

// summarize 计算汇总统计。
func summarize(cfg Config, samples []Sample, deadline time.Time) *Result {
	res := &Result{
		Label:       cfg.Label,
		BaseURL:     cfg.BaseURL,
		Concurrency: cfg.Concurrency,
		TargetRPS:   cfg.TargetRPS,
		Mode:        modeOf(cfg),
		Duration:    cfg.Duration,
		Samples:     samples,
		Total:       len(samples),
		TracePath:   cfg.TracePath,
		TraceMode:   cfg.TraceMode,
		PlannedSpan: cfg.PlannedSpan,
	}

	var (
		ttfts    []float64
		tpots    []float64
		totals   []float64
		repTTFT  []float64
		newTTFT  []float64
		lags     []float64
		allToken int
	)
	// 按缓存状态分桶：整体延迟与"未命中延迟"必须能分开报告。
	byCache := map[string]*cacheAcc{}

	for _, s := range samples {
		if s.Warmup {
			// 预热样本写入 CSV（原始数据要完整、可审计），但不进统计。
			res.WarmupSamples++
			continue
		}
		if s.InFlight {
			// 压测窗口边界上仍在飞行的请求：单独计数，不计入失败率，
			// 也不参与延迟统计（它们的耗时被窗口截断，不代表真实延迟）。
			//
			// 轨迹模式下不应出现：轨迹是有限集合，跑完为止。
			// 若这里非零，说明触发了 -trace-timeout 兜底，本轮数据不可用。
			res.InFlight++
			continue
		}
		if s.Error != "" {
			res.Failed++
			continue
		}
		res.Success++
		ttfts = append(ttfts, s.TTFTMS)
		totals = append(totals, s.TotalMS)
		lags = append(lags, s.DispatchLagMS)
		if s.TPOTMS > 0 {
			tpots = append(tpots, s.TPOTMS)
		}
		allToken += s.PromptTokens + s.CompletionTokens

		key := s.CacheState
		if key == "" {
			// 直连后端不会返回 X-Cache-Status：这些请求等价于"全部未命中"。
			key = "NONE"
		}
		acc := byCache[key]
		if acc == nil {
			acc = &cacheAcc{}
			byCache[key] = acc
		}
		acc.ttft = append(acc.ttft, s.TTFTMS)
		if s.TPOTMS > 0 {
			acc.tpot = append(acc.tpot, s.TPOTMS)
		}

		switch s.CacheState {
		case "HIT":
			res.CacheHits++
		case "MERGED":
			res.CacheMerged++
		case "MISS":
			res.CacheMiss++
		case "BYPASS":
			res.CacheBypass++
		}

		if s.Kind == "repeat" {
			repTTFT = append(repTTFT, s.TTFTMS)
			res.RepeatCount++
		} else {
			newTTFT = append(newTTFT, s.TTFTMS)
			res.NewCount++
		}
	}

	// 总数只算参与统计的样本：预热被排除在外，否则 offered rate 会被稀释。
	res.Total = res.Success + res.Failed + res.InFlight

	res.ByCache = make(map[string]CacheStat, len(byCache))
	for k, acc := range byCache {
		res.ByCache[k] = CacheStat{
			Count:    len(acc.ttft),
			TTFTMean: mean(acc.ttft),
			TTFTP50:  percentile(acc.ttft, 50),
			TTFTP95:  percentile(acc.ttft, 95),
			TTFTP99:  percentile(acc.ttft, 99),
			TPOTMean: mean(acc.tpot),
			TPOTP99:  percentile(acc.tpot, 99),
		}
	}

	res.LagP50 = percentile(lags, 50)
	res.LagP95 = percentile(lags, 95)
	res.LagP99 = percentile(lags, 99)
	res.LagMax = percentile(lags, 100)

	res.TTFTMean = mean(ttfts)
	res.TTFTP50 = percentile(ttfts, 50)
	res.TTFTP95 = percentile(ttfts, 95)
	res.TTFTP99 = percentile(ttfts, 99)
	res.TotalP99 = percentile(totals, 99)
	res.TPOTMean = mean(tpots)
	res.TPOTP50 = percentile(tpots, 50)
	res.TPOTP99 = percentile(tpots, 99)

	res.RepeatTTFTP99 = percentile(repTTFT, 99)
	res.NewTTFTP99 = percentile(newTTFT, 99)

	// 吞吐按实际压测窗口计算，而不是用标称时长。
	// 标称时长会低估 QPS（收尾阶段请求数变少），让数据看起来更差。
	if len(samples) > 0 {
		first := samples[0].StartedAt
		last := deadline
		for _, s := range samples {
			if s.StartedAt.Before(first) {
				first = s.StartedAt
			}
		}
		window := last.Sub(first).Seconds()
		if window > 0 {
			res.QPS = float64(res.Total) / window
			res.TokensPerSec = float64(allToken) / window
		}
	}

	// 开环模式的有效性校验：实际派发速率是否真的达到了设定值。
	//
	// 这一项必须显式报出来。不报的话，"worker 数不够导致速率被截断"
	// 会伪装成"被测系统很慢"，而且两个面被截断的程度不同，
	// 对照实验的比较前提已经在无声中失效——这是最难察觉的一类测量错误。
	if cfg.TargetRPS > 0 {
		if cfg.TraceMode && cfg.Duration > 0 && res.Total > 1 {
			// 轨迹模式：供给速率 = 相邻派发间隔的倒数 = (n-1)/计划跨度。
			// 用 n/跨度会低估（第一条在 t=0，不占用它前面的间隔），
			// 40 条 0.5s 间隔的轨迹会被算成 1.54 req/s 而不是 2.00，
			// 并让 rate_ok 假报警。
			res.OfferedRate = float64(res.Total-1) / cfg.Duration.Seconds()
		} else {
			res.OfferedRate = float64(res.Total) / cfg.Duration.Seconds()
		}
		res.RateDeficitPct = (cfg.TargetRPS - res.OfferedRate) / cfg.TargetRPS * 100
		res.RateOK = res.OfferedRate >= cfg.TargetRPS*0.95
		if !res.RateOK {
			// 刻意不理会 -quiet：这是"本次数据是否有效"的警告，
			// 被静默掉的无效数据比没有数据更危险。
			fmt.Printf("\n[警告] 开环速率未达标：目标 %.1f req/s，实际 %.2f req/s（缺口 %.1f%%）。\n"+
				"  这通常意味着 worker 数不足：每个 worker 必须等上一个请求返回才能取下一个节拍，\n"+
				"  实际速率被压到 并发数÷平均耗时。本次运行**不能**作为有效的开环对照数据。\n"+
				"  建议：-concurrency 至少取 目标速率×平均耗时×2（当前 %d，建议 ≥ %d）。\n",
				cfg.TargetRPS, res.OfferedRate, res.RateDeficitPct,
				cfg.Concurrency, suggestWorkers(cfg.TargetRPS, res.QPS, cfg.Concurrency))
		}
	}

	return res
}

// suggestWorkers 给出让开环速率达标的建议并发数。
//
// 估算依据：单请求平均耗时 ≈ 并发数 ÷ 实际速率（利特尔法则）。
// 有了它就能反推"要撑起目标速率需要多少 worker"。
// 取 2 倍余量，使耗时的瞬时波动不会再次把速率截断。
func suggestWorkers(targetRPS, achievedQPS float64, workers int) int {
	if achievedQPS <= 0 || workers <= 0 {
		return workers * 2
	}
	avgLatency := float64(workers) / achievedQPS
	need := int(targetRPS*avgLatency*2) + 1
	if need < workers {
		return workers
	}
	return need
}

// modeOf 返回负载模式名称。
func modeOf(cfg Config) string {
	if cfg.TargetRPS > 0 {
		return "open"
	}
	return "closed"
}

// mean 计算均值。
func mean(xs []float64) float64 {
	if len(xs) == 0 {
		return 0
	}
	var sum float64
	for _, x := range xs {
		sum += x
	}
	return sum / float64(len(xs))
}

// percentile 计算分位数（线性插值）。
//
// 用线性插值而不是"取第 k 个元素"：请求数不多时（例如几百条），
// 取整会让 P99 落在某一个具体请求上，抖动很大，跑三轮得到的结论
// 可能完全相反。插值让分位数对样本量不那么敏感。
func percentile(xs []float64, p float64) float64 {
	if len(xs) == 0 {
		return 0
	}
	cp := make([]float64, len(xs))
	copy(cp, xs)
	sort.Float64s(cp)

	if len(cp) == 1 {
		return cp[0]
	}
	rank := (p / 100.0) * float64(len(cp)-1)
	lo := int(rank)
	hi := lo + 1
	if hi >= len(cp) {
		return cp[len(cp)-1]
	}
	frac := rank - float64(lo)
	return cp[lo]*(1-frac) + cp[hi]*frac
}

// writeCSV 把请求级原始数据落盘。
//
// 这是"数据可复算"的载体：报告里的每个百分比都应该能由这份 CSV
// 重新计算出来。因此字段要足够全——缺少路由实例或缓存状态，
// 就无法解释"为什么这一轮更快"。
func writeCSV(res *Result, path string) error {
	f, err := os.Create(path)
	if err != nil {
		return err
	}
	defer func() { _ = f.Close() }()

	w := csv.NewWriter(f)
	defer w.Flush()

	header := []string{
		"label", "index", "trace_index", "kind", "request_id", "backend_id", "cache_status",
		"status_code", "ttft_ms", "tpot_ms", "total_ms",
		"prompt_tokens", "completion_tokens", "error", "in_flight", "started_at",
		"warmup", "dispatch_lag_ms",
	}
	if err := w.Write(header); err != nil {
		return err
	}

	for _, s := range res.Samples {
		row := []string{
			res.Label,
			strconv.Itoa(s.Index),
			strconv.Itoa(s.TraceIndex),
			s.Kind,
			s.RequestID,
			s.BackendID,
			s.CacheState,
			strconv.Itoa(s.StatusCode),
			formatFloat(s.TTFTMS),
			formatFloat(s.TPOTMS),
			formatFloat(s.TotalMS),
			strconv.Itoa(s.PromptTokens),
			strconv.Itoa(s.CompletionTokens),
			s.Error,
			strconv.FormatBool(s.InFlight),
			s.StartedAt.Format(time.RFC3339Nano),
			strconv.FormatBool(s.Warmup),
			formatFloat(s.DispatchLagMS),
		}
		if err := w.Write(row); err != nil {
			return err
		}
	}
	return nil
}

// writeSummary 把汇总结果写成 JSON。
func writeSummary(res *Result, path string) error {
	doc := map[string]any{
		"label":            res.Label,
		"base_url":         res.BaseURL,
		"concurrency":      res.Concurrency,
		"target_rps":       res.TargetRPS,
		"mode":             res.Mode,
		"duration_s":       res.Duration.Seconds(),
		"total":            res.Total,
		"success":          res.Success,
		"failed":           res.Failed,
		"in_flight":        res.InFlight,
		"qps":              res.QPS,
		"offered_rate":     res.OfferedRate,
		"rate_deficit_pct": res.RateDeficitPct,
		"rate_ok":          res.RateOK,
		"tokens_per_sec":   res.TokensPerSec,
		"ttft_ms": map[string]any{
			"mean": res.TTFTMean,
			"p50":  res.TTFTP50,
			"p95":  res.TTFTP95,
			"p99":  res.TTFTP99,
		},
		"tpot_ms": map[string]any{
			"mean": res.TPOTMean,
			"p50":  res.TPOTP50,
			"p99":  res.TPOTP99,
		},
		"total_ms": map[string]any{
			"p99": res.TotalP99,
		},
		"cache": map[string]any{
			"hit":    res.CacheHits,
			"merged": res.CacheMerged,
			"miss":   res.CacheMiss,
			"bypass": res.CacheBypass,
		},
		"by_kind": map[string]any{
			"repeat_count":    res.RepeatCount,
			"new_count":       res.NewCount,
			"repeat_ttft_p99": res.RepeatTTFTP99,
			"new_ttft_p99":    res.NewTTFTP99,
		},
		// 缓存状态拆分：整体 TTFT 与"未命中 TTFT"分开报的依据。
		// NONE 表示直连后端（没有 X-Cache-Status 头）。
		"by_cache": cacheStatJSON(res.ByCache),
		"trace": map[string]any{
			"mode":             res.TraceMode,
			"path":             res.TracePath,
			"planned_span_ms":  res.PlannedSpan.Milliseconds(),
			"warmup_excluded":  res.WarmupSamples,
			"dispatch_lag_p50": res.LagP50,
			"dispatch_lag_p95": res.LagP95,
			"dispatch_lag_p99": res.LagP99,
			"dispatch_lag_max": res.LagMax,
			"runnable_samples": res.Success + res.Failed + res.InFlight,
		},
		"version": version,
	}

	data, err := json.MarshalIndent(doc, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(path, data, 0o644)
}

func formatFloat(v float64) string {
	return strconv.FormatFloat(v, 'f', 3, 64)
}

// cacheStatJSON 把按缓存状态拆分的统计转成可序列化形式。
func cacheStatJSON(m map[string]CacheStat) map[string]any {
	out := make(map[string]any, len(m))
	for k, v := range m {
		out[k] = map[string]any{
			"count": v.Count,
			"ttft_ms": map[string]any{
				"mean": v.TTFTMean,
				"p50":  v.TTFTP50,
				"p95":  v.TTFTP95,
				"p99":  v.TTFTP99,
			},
			"tpot_ms": map[string]any{
				"mean": v.TPOTMean,
				"p99":  v.TPOTP99,
			},
		}
	}
	return out
}

// PrintResult 输出人类可读的汇总。
func PrintResult(res *Result, quiet bool) {
	fmt.Printf("\n================ 压测结果 [%s] ================\n", res.Label)
	fmt.Printf("目标: %s\n", res.BaseURL)
	if res.TraceMode {
		fmt.Printf("模式: 固定轨迹回放（计划速率 %.2f req/s，%d workers，跑完为止）\n",
			res.TargetRPS, res.Concurrency)
	} else if res.Mode == "open" {
		fmt.Printf("模式: 开环（总速率 %.2f req/s，%d workers）\n", res.TargetRPS, res.Concurrency)
	} else {
		fmt.Printf("模式: 闭环（固定并发 %d）\n", res.Concurrency)
	}
	fmt.Printf("并发: %d   总请求: %d   成功: %d   失败: %d   窗口边界未完成: %d\n",
		res.Concurrency, res.Total, res.Success, res.Failed, res.InFlight)
	fmt.Printf("\n--- 核心指标 ---\n")
	fmt.Printf("  TTFT  : mean=%.1fms  P50=%.1fms  P95=%.1fms  P99=%.1fms\n",
		res.TTFTMean, res.TTFTP50, res.TTFTP95, res.TTFTP99)
	if res.TPOTMean > 0 {
		fmt.Printf("  TPOT  : mean=%.2fms  P50=%.2fms  P99=%.2fms\n",
			res.TPOTMean, res.TPOTP50, res.TPOTP99)
	} else {
		fmt.Printf("  TPOT  : 无数据（需流式请求且上游返回 usage）\n")
	}
	fmt.Printf("  总耗时: P99=%.1fms\n", res.TotalP99)
	fmt.Printf("  吞吐  : %.2f req/s   %.0f tokens/s\n", res.QPS, res.TokensPerSec)

	fmt.Printf("\n--- 缓存 ---\n")
	fmt.Printf("  命中=%d  合并=%d  未命中=%d  绕过=%d\n",
		res.CacheHits, res.CacheMerged, res.CacheMiss, res.CacheBypass)
	if denom := res.CacheHits + res.CacheMerged + res.CacheMiss; denom > 0 {
		fmt.Printf("  命中率（(命中+合并)/可缓存请求）= %.1f%%\n",
			100*float64(res.CacheHits+res.CacheMerged)/float64(denom))
	}

	// 按缓存状态拆分：这是"整体 TTFT"与"未命中 TTFT"能被分开解读的依据。
	// 命中请求一次性回放整段回答，TTFT 只有几毫秒，且**没有逐 Token 时间序列**
	// （因此不进 TPOT）。不拆分就会误读成"网关把 TPOT 也降低了"。
	if len(res.ByCache) > 0 {
		keys := make([]string, 0, len(res.ByCache))
		for k := range res.ByCache {
			keys = append(keys, k)
		}
		sort.Strings(keys)
		fmt.Printf("\n--- 按缓存状态拆分（NONE=直连后端，无缓存头）---\n")
		for _, k := range keys {
			c := res.ByCache[k]
			fmt.Printf("  %-7s n=%-4d  TTFT mean=%8.1f  P50=%8.1f  P99=%9.1f   TPOT mean=%6.2f\n",
				k, c.Count, c.TTFTMean, c.TTFTP50, c.TTFTP99, c.TPOTMean)
		}
	}

	if res.TraceMode {
		fmt.Printf("\n--- 轨迹回放 ---\n")
		fmt.Printf("  预热样本（不计入统计）: %d\n", res.WarmupSamples)
		fmt.Printf("  派发迟到量: P50=%.1fms  P95=%.1fms  P99=%.1fms  max=%.1fms\n",
			res.LagP50, res.LagP95, res.LagP99, res.LagMax)
		fmt.Printf("  迟到量持续接近单请求耗时 = 该面已跟不上额定供给速率（积压）\n")
	}

	fmt.Printf("\n--- 按请求类型拆分（防止缓存命中掩盖网关开销）---\n")
	fmt.Printf("  重复请求: %d 条  TTFT P99=%.1fms\n", res.RepeatCount, res.RepeatTTFTP99)
	fmt.Printf("  新请求  : %d 条  TTFT P99=%.1fms\n", res.NewCount, res.NewTTFTP99)
	fmt.Printf("==============================================\n")
}

// resolveArtifactsDir 解析产物目录，保证结果落在绝对路径上。
//
// 优先级：-out-dir（必须绝对）> MAAS_GATEWAY_ARTIFACTS_ROOT（必须绝对）> 可执行文件同级的 artifacts。
//
// 刻意不使用当前工作目录：压测既可能从仓库根调用，也可能由测试脚本从别处拉起，
// 用 CWD 相对路径会让 CSV 与轨迹落到不可预期的位置，事后无法保证"报告能由原始数据重算"。
func resolveArtifactsDir(explicit string) (string, error) {
	if v := strings.TrimSpace(explicit); v != "" {
		if !filepath.IsAbs(v) {
			return "", fmt.Errorf("-out-dir 必须是绝对路径，实际为 %q", v)
		}
		return filepath.Clean(v), nil
	}
	if v := strings.TrimSpace(os.Getenv("MAAS_GATEWAY_ARTIFACTS_ROOT")); v != "" {
		if !filepath.IsAbs(v) {
			return "", fmt.Errorf("环境变量 MAAS_GATEWAY_ARTIFACTS_ROOT 必须是绝对路径，实际为 %q", v)
		}
		return filepath.Clean(v), nil
	}
	exe, err := os.Executable()
	if err != nil {
		return "", fmt.Errorf("无法通过可执行文件定位默认产物目录，请显式传入 -out-dir: %w", err)
	}
	return filepath.Join(filepath.Dir(exe), "artifacts"), nil
}
