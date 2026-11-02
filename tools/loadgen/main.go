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
	"crypto/sha256"
	"encoding/csv"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"hash"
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
var version = "0.1.1"

var sourceRevision = "unknown"

// Config 是压测参数。
type Config struct {
	Control           *runControl
	BaseURL           string
	DirectTargets     []string
	DirectPhase       int
	DirectWarmupPhase int
	RequestTimeout    time.Duration
	RunID             string
	Protocol          map[string]any
	APIKey            string `json:"-"`
	Model             string

	// Concurrency 是并发请求数。仅在未启用速率控制时决定实际负载。
	Concurrency     int
	ConnectionWarm  int
	DialConcurrency int
	HTTP2           bool
	HTTP2Shards     int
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
	// 宽限期必须有界：逐请求期限之外，阶段 drain 还限制整个阶段收尾，
	// 若某个请求永久挂起，无界等待会让压测永不结束。
	Drain time.Duration

	// RepeatRatio 是重复请求的占比。赛题规定 0.5。
	RepeatRatio float64
	// DatasetSize 是重复请求集合的大小。
	//
	// 取值很关键：太小说明热点极集中，缓存收益被高估；
	// 太大则命中率过低。用 200 条接近"高频问答"的真实形态。
	DatasetSize int

	// RepeatMode 决定「重复请求」是精确重复还是语义重复。
	//
	//	exact    —— 逐字节相同的重复（默认，历史口径）。命中的是 L1/L2 精确缓存。
	//	semantic —— 同一道题换一种说法，且整轮内 (题号, 模板) 不重复。
	//	            精确匹配必定 MISS，唯一可能命中的是语义缓存。
	//
	// 赛题原文把 50% 重复请求放在「Exploit 分支消化重复前缀」的语境下，
	// 但未排除改写形态。两种口径必须分别测量——否则会把 L1/L2 的收益
	// 误记成语义缓存的收益，得出无法复现的结论。
	RepeatMode string

	// NegativeRatio 是重复请求里「硬负样本」的占比（仅 semantic 模式生效）。
	//
	// 硬负样本 = 与某道锚点题**同主题但改了关键槽位**的请求（换个要点条数、
	// 把「要点」换成「风险」、把肯定改成否定）。它们的正确答案与锚点不同，
	// 因此**不允许**命中语义缓存。没有这一类样本时，轨迹里只有「应当命中」
	// 的改写，无法算出误命中率——而误命中（把别人的答案返回给用户）
	// 才是语义缓存真正危险的方向。
	//
	// 默认 0：保持 historical 口径（重复面全是改写），要拿到误命中率必须显式传值。
	NegativeRatio float64

	// NegativeShare 是**独立安全集**占总请求的比例（新口径，2026-09-26 新增）。
	//
	// 与 NegativeRatio 的区别（这是两种互斥的口径）：
	//
	//	NegativeRatio —— 硬负样本从**重复面内部**切分（历史口径）。
	//	                 此时 repeat 分母 = 改写 + 硬负样本，`-repeat-ratio 0.5`
	//	                 意味着"真正语义改写"只占总请求的 0.5×(1-ratio) 份。
	//	NegativeShare —— 硬负样本作为**独立安全集**，按总请求的比例**额外追加**，
	//	                 不占 `-repeat-ratio` 的份额。此时 repeat 面 100% 是真正的
	//	                 语义改写，`-repeat-ratio 0.5` 就是"真正语义改写占总请求 50%"。
	//
	// 取负值（默认 -1）表示未启用，走 NegativeRatio 的历史路径。
	//
	// 为什么需要它：上一轮把硬负样本混在 50% 重复分母里，于是同一份轨迹里
	// "标称 repeat 50.6%"与"真正语义改写 40.6%"是两个数，命中率的分母说不清。
	// 拆开之后，"真正语义改写占比"与"hard-negative 独立计量"各有一份可复算的分母。
	NegativeShare float64

	// MaxTokens 是每个请求的最大输出长度。
	//
	// ⚠️ 启用长度混合（LengthMix != nil）后它**不再参与请求构造**：
	// 那时每条请求的 max_tokens 由所属档位给出（见 length.go）。
	// 保留它是因为它是历史契约（未启用混合长度时必须逐字节不变）。
	MaxTokens int

	// LengthMix 是解析完成的输出长度档位表（-length-mix）。
	//
	//	nil = 未启用混合长度 = **历史行为**（全部请求用 MaxTokens，单一长度）。
	//
	// 为什么需要它：分池调度的命题是"长短请求互相干扰"，而单一长度的负载里
	// 根本不存在"长请求"与"短请求"这两类对象，任何分池策略都测不出差别。
	LengthMix *lengthMix
	// InputLengthMix is empty or "alternating". Empty keeps historical system prompts.
	InputLengthMix string
	// LengthMixSpec 是 -length-mix 的原始文本（写进汇总 JSON，使这批数据
	// "是什么负载构成"自解释）。
	LengthMixSpec string
	// LengthOrder controls how mixed output tiers are assigned in generated traces.
	// legacy preserves index-locked low-discrepancy order; shuffled randomizes a
	// fixed-composition tier list; balanced additionally balances each tier across
	// alternating round-robin positions.
	LengthOrder string
	// LengthConfigPath 是 -length-config 给出的档位表文件（可为空）。
	LengthConfigPath string
	// MockStatusURL 非空时，启动阶段探测该地址的 /admin/status，
	// 用后端**实际**的 tokens 区间判定各档能否被区分（见 probeLengthMixAgainstMock）。
	MockStatusURL string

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
	CSVPath                 string
	LiveSink                *liveSampleWriter  `json:"-"`
	LifecycleSink           *httpLifecycleSink `json:"-"`
	PresentationSink        *presentationSink  `json:"-"`
	TokenObservationProfile string
	ResponseEvidence        *responseEvidenceSink `json:"-"`
	// DiagSink 是实时诊断事件通道（默认关闭，见 diagnostic_events.go）。
	//
	// 它是**旁路**：只登记传输错误与长等待候选，不参与任何结果统计，
	// 也不写入正式 CSV。未设置时热路径上没有任何额外开销。
	DiagSink *diagSink `json:"-"`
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
	// TraceSendFor stops new dispatches after this interval. Zero replays
	// the whole trace. In-flight requests keep the separate drain deadline.
	TraceSendFor time.Duration
	// TraceWorkerShards gives every worker a frozen modulo shard of the trace
	// (record position p belongs to worker p % concurrency) instead of a shared
	// FIFO queue. Closed-loop only: it makes each worker's input sequence
	// deterministic instead of timing-dependent.
	TraceWorkerShards bool
	// TraceMode 标记本次运行是否为轨迹回放（影响汇总里的口径说明）。
	TraceMode bool
	// PlannedSpan 是轨迹的计划跨度（最后一条的计划时刻）。
	PlannedSpan time.Duration
}

// Sample 是一次请求的测量结果。
type Sample struct {
	TokenObservation       *tokenObservationReport `json:"-"`
	tokenObserver          *tokenObserver
	presentation           *presentationSink
	httpTerminalTime       time.Time
	evidenceSequence       uint64
	evidenceWriteNS        int64
	evidenceError          string
	DispatchGranted        bool
	DispatchGrantedAt      time.Time
	DispatchGrantedNS      int64
	HTTPStartedAt          time.Time
	TerminalAt             time.Time
	TerminalNS             int64
	TerminalClass          string
	TransportError         string
	TransportErrorClass    string
	ControlCause           string
	TargetURL              string
	RunID                  string
	ScheduledAt            time.Time
	ClientAttempts         int
	RequestState           string
	FirstFrameObserved     bool
	FirstContentObserved   bool
	UsageObserved          bool
	OutputUnitsValid       bool
	ResponseComplete       bool
	FirstFrameElapsedNS    int64
	FirstContentElapsedNS  int64
	LastContentElapsedNS   int64
	TotalElapsedNS         int64
	DispatchLagNS          int64
	ConnectionWaitObserved bool
	ConnectionWaitNS       int64
	// ConnectionEstablishedUnixNS 是 TCP 建连完成的墙钟时刻（UnixNano）。
	//
	// 缺测时为 0 且 ConnectionEstablishedObserved 为 false——「没测到」
	// 与「测到的 0」必须能区分。
	ConnectionEstablishedObserved bool
	ConnectionEstablishedUnixNS   int64
	ClientTPOTState               string
	GenerationState               string
	Index                         int
	RequestID                     string
	Kind                          string // "repeat" 或 "new"
	// WorkerIndex is the 1-based shard worker in closed-loop sharded replay;
	// zero means the shared FIFO scheduler was used.
	WorkerIndex               int
	BackendID                 string
	CacheState                string
	CacheOutcome              string
	CacheJoinEnterUnixNS      int64
	CacheJoinWakeUnixNS       int64
	CacheLeaderCompleteUnixNS int64
	StatusCode                int
	// TTFTMS 是首 Token 延迟（毫秒）。非流式请求为总耗时。
	TTFTMS float64
	// FirstVisibleTTFTMS is time to the first nonempty assistant content delta.
	// It is zero when the stream contains no visible content or is non-streaming.
	FirstVisibleTTFTMS float64
	// FirstVisibleTTFTUpperBound marks events sharing the start clock tick;
	// TotalMS is retained as a conservative upper bound instead of recording zero.
	FirstVisibleTTFTUpperBound bool
	// TPOTMS 是每输出 Token 耗时（毫秒）。无法测得时为 0。
	TPOTMS float64
	// MockDecodeTPOTMS is the Mock's measured decode wall time divided by its
	// completed output work units. It is deliberately separate from TPOTMS,
	// which remains the client frame-interval estimate for historical CSVs.
	MockDecodeTPOTMS     float64
	MockDecodeDiagnostic bool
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
	// PrepNS 是 StartedAt 到即将调用 client.Do 的耗时，含 JSON 编码。
	PrepNS int64
	// WroteRequestNS / FirstResponseHeaderNS 从 StartedAt 起算。
	// 它们把“请求还没进网关”和“网关已经回了响应头”分开。
	WroteRequestNS                   int64
	FirstResponseHeaderNS            int64
	WroteRequestObserved             bool
	FirstResponseHeaderObserved      bool
	WroteRequestEvents               int
	FirstResponseHeaderEvents        int
	ResponseHeadersAvailableNS       int64
	ResponseHeadersAvailableObserved bool
	clientTrace                      *clientTraceState

	// diag 是该请求的实时诊断上下文（默认关闭时恒为 nil）。
	//
	// 它只承载旁路诊断状态（看门狗登记、传输错误登记），
	// 不影响任何计量字段，因此不进 CSV、不进 manifest。
	diag *diagRequest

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

	// --- 逐请求正确性标记（2026-09-25 追加，CSV 里追加在既有 18 列之后）---
	//
	// 为什么需要它们：`kind`（repeat / new）**不能**当正确性黄金标准。
	// 实测证据：旧版的 new 请求只有一句话模板，1182 条里 30 个字符有 21 个
	// 是公共前缀，语义模型看它们几乎一样，于是在 L3 消融里出现「new 请求
	// 命中」——那是误命中，但只看 kind 分不出来。
	//
	// CacheLayer 来自响应头 `X-Cache-Layer`（L1/L2/L3；直连后端或未命中时为
	// 空）。它把"命中了哪一层"变成逐请求可读的量，是语义正确性四象限的
	// 判定依据之一。
	CacheLayer string
	// IntentID 是这条请求的意图标识：同一意图的改写共享同一个 id。
	IntentID string
	// ExpectedL3Hit 表示这条请求**应当**被缓存命中并返回 ExpectedAnswerID
	// 对应的答案。false 的行一旦命中 L3，就是一次误命中。
	ExpectedL3Hit bool
	// ExpectedAnswerID 是这条请求应当得到的答案标识。
	ExpectedAnswerID string
	// RewriteKind 是这条请求相对锚点的形态：
	// anchor / rewrite_light / rewrite_medium / rewrite_heavy / negative / distinct。
	RewriteKind string
	// Mutation 是相对锚点改动的维度（wording_* / slot_count / slot_target /
	// slot_polarity / topic）。
	Mutation string
	// ChangedSlots 是改动的槽位清单，分号分隔（便于按改写幅度分组统计）。
	ChangedSlots string
	// AnswerFingerprint 是**响应字节**的散列（前 16 位十六进制），不是内容本身。
	//
	// 用途：核对"命中的是不是同一份答案"。同一意图的首次响应与它之后被缓存
	// 回放的响应，指纹必须相同；而一次误命中返回的是**别的意图**的答案，
	// 指纹必然不同。这就是「命中后答案不一致」这一类能被实测出来的原因。
	// 空值表示没有读到响应体（失败或未收到数据）。
	AnswerFingerprint string

	// --- 输出长度档位（2026-09-26 追加，CSV 里追加在既有 26 列之后）---
	//
	// LengthTier 是这条请求所属的长度档位（short / medium / long / xlong…）。
	// 未启用 -length-mix 时为空串——那时全部请求是同一个长度，没有档位可言。
	LengthTier string
	// MaxTokens 是这条请求**实际发出**的 max_tokens（档位上限，或未启用档位时的
	// cfg.MaxTokens）。它是"这条请求被允许输出多长"的原始记录，与
	// CompletionTokens（后端实际输出多长）配对，才看得出上限有没有生效。
	MaxTokens int
}

// Result 是一次压测的汇总。
type Result struct {
	Control     *runControl
	Protocol    map[string]any
	Label       string
	BaseURL     string
	Concurrency int
	// TargetRPS 是所有 worker 共同分摊的总目标速率（0 表示闭环模式）。
	TargetRPS float64
	// Mode 是负载模式：open（开环，固定速率）或 closed（闭环，固定并发）。
	Mode     string
	Duration time.Duration

	Samples []Sample

	// 成功与失败
	Total                           int
	Success                         int
	Failed                          int
	InFlight                        int
	OutsideSendWindow               int
	MissingVisibleContent           int
	FirstVisibleTTFTUpperBoundCount int
	ExpectedMockDecode              int
	ObservedMockDecode              int
	CacheOutcomeCounts              map[string]int

	// 延迟分位数（毫秒）
	TTFTMean             float64
	TTFTP50              float64
	TTFTP95              float64
	TTFTP99              float64
	FirstVisibleTTFTMean float64
	FirstVisibleTTFTP50  float64
	FirstVisibleTTFTP95  float64
	FirstVisibleTTFTP99  float64
	TPOTMean             float64
	TPOTCount            int
	TPOTP50              float64
	TPOTP99              float64
	MockDecodeTPOTMean   float64
	MockDecodeTPOTCount  int
	MockDecodeTPOTP99    float64
	TotalP99             float64

	// 吞吐
	QPS          float64
	TokensPerSec float64
	// BackendGenerations / BackendOutputTokens exclude stored hits and merge waiters.
	BackendGenerations  int
	BackendOutputTokens int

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

	// RepeatMode 记录本次重复面的形态（exact / semantic），
	// 使汇总 JSON 自带"这批数据是什么口径"的说明。
	RepeatMode string
	// NegativeRatio 记录重复面里硬负样本的占比（仅 semantic 模式有意义）。
	NegativeRatio float64
	// NegativeShare 记录**独立安全集**占总请求的比例（<0 表示未启用该口径）。
	//
	// 汇总 JSON 必须同时带上它与 RepeatRatio：只看 RepeatRatio 会把
	// "重复面里混了 20% 硬负样本"误读成"50% 的请求都是真正的语义改写"——
	// 上一轮实测标称 repeat 50.6%、真正语义改写只有 40.6%，就是这个歧义。
	NegativeShare float64

	// Semantic 是逐请求正确性分类（四象限口径见 docs/interfaces/tooling.md）。
	//
	// 它回答的是 kind 回答不了的问题：`kind=new` 的请求命中 L3 时，
	// 到底是"合理命中"还是"误命中"。判据是逐请求的 expected_l3_hit
	// 与实测的 X-Cache-Layer，再加上响应指纹的一致性核对。
	Semantic SemanticStat

	// LengthMixSpec 是本次运行的长度档位构成（-length-mix 原文，空 = 未启用）。
	LengthMixSpec string
	// LengthTierOrder 是档位在参数里的书写顺序（汇总 JSON 与打印都按它排，
	// 避免 map 顺序随机导致同一份数据两次生成的文件不同）。
	LengthTierOrder []string
	// ByLengthTier 是按长度档位拆分的统计。
	//
	// 为什么必须单独拆：分池实验的全部结论都要按档看——短档关心 TTFT 与队列，
	// 长档关心 TPOT 与剩余 Token。只看整体分位数会把两者混在一起，
	// 掩掉"长请求把短请求的 TTFT 顶上去了"这类正是要测的干扰。
	ByLengthTier map[string]LengthStat
	// LengthTiersDistinct 表示各档**实测**输出长度两两不重叠。
	// false 说明有档位在数据上分不开，按档统计的解释不成立（见 LengthTierOverlap）。
	LengthTiersDistinct bool
	// LengthTierOverlap 是实测区间重叠的档位对（如 "medium↔long"）。
	LengthTierOverlap []string
}

// LengthStat 是某一输出长度档位的统计。
//
// Completion* 来自后端返回的 usage.completion_tokens：它是**实测输出长度**，
// 与 MaxTokens 上限配对就能判断该档的上限有没有真正生效（Pinned）。
type LengthStat struct {
	Tier string
	// Share 是计划占比，Ceiling 是该档发出的 max_tokens。
	Share   float64
	Ceiling int
	// Count 是参与统计的条数（不含预热、失败与窗口边界未完成）。
	Count int
	// CompletionMin/P50/P95/Max/Mean 是实测输出长度分布。
	CompletionMin  int
	CompletionP50  int
	CompletionP95  int
	CompletionMax  int
	CompletionMean float64
	// Pinned 表示实测输出长度**恒等于**上限（该档长度完全受控）。
	Pinned bool
	// TTFTP50/TTFTP99 与 TPOTMean 是这一档的延迟（按档看才是分池实验的分母）。
	TTFTP50  float64
	TTFTP99  float64
	TPOTMean float64
	// TPOTCount 是有自身后端解码工作的样本数；回放与合并等待者不计入。
	TPOTCount int
}

// SemanticStat 是语义缓存的逐请求正确性统计。
//
// 四象限（口径与文档一致）：
//
//	1 语义重复正确命中：改写行命中 L3，且响应指纹属于该意图生成过的答案
//	2 新请求误命中    ：expected_l3_hit=false 的行命中了 L3（返回了别人的答案）
//	3 命中后答案不一致：命中 L3 但响应指纹不在该意图的生成集合里
//	4 未命中正确回源  ：expected_l3_hit=false 的行没有命中任何缓存层
type SemanticStat struct {
	// 按改写形态分组（rewrite_light / rewrite_medium / rewrite_heavy /
	// negative / distinct / anchor）。
	ByRewriteKind map[string]KindStat

	// RewriteRows / L3Hits：应当命中的改写行数与其中真正命中 L3 的行数。
	RewriteRows int
	RewriteL3   int
	// ExpectedTrueRows / ExpectedTrueNoCache：期望命中却没有命中任何缓存层的行数（FN）。
	ExpectedTrueRows    int
	ExpectedTrueNoCache int
	// UnexpectedL3：期望不命中却命中了 L3 的行数。
	//
	// ⚠️ 必须再拆一层，否则会**过度声称**伤害：
	//   - 跨意图命中（CrossIntent）：返回的答案属于**别的意图** —— 用户拿到的是
	//     别人的答案，这才是真正的误命中；
	//   - 同意图复用（SameIntent）：返回的答案属于**同一个 intent_id**。这只可能
	//     出现在硬负样本族里（同一变异轴的多个礼貌语变体共享 intent_id）；
	//     答案语义上仍然是这道题的答案，**不计入误命中**，单独报告。
	UnexpectedL3             int
	UnexpectedL3CrossIntent  int
	UnexpectedL3SameIntent   int
	UnexpectedL3Unattributed int
	// UnexpectedL3OnAnchorAnswer 是 UnexpectedL3 里**最严重**的一个子类：
	// 命中返回的答案可归属于**锚点族**（intent_id 形如 `anchor-<题号>`）。
	//
	// 与 CrossIntent 的关系：它一定是 CrossIntent 的子集（负样本的 intent_id
	// 不可能是 anchor-\*），但它把"拿到了**正常用户的**答案"从"拿到了**另一条
	// 同样不该命中的负样本**的答案"里分出来——后者是压测语料自污染，
	// 前者才是真正会把用户答案张冠李戴的失败。两者混在一个数字里
	// 既会高估危害（把语料问题算成产品问题），也会低估危害（把真错答稀释掉）。
	UnexpectedL3OnAnchorAnswer int
	// UnexpectedL3Distinct / UnexpectedL3Negative：上一条按来源拆分。
	UnexpectedL3Distinct int
	UnexpectedL3Negative int

	// L3HitRows 是全部命中了 L3 的行数（含预期内与预期外）。
	L3HitRows int
	// L3HitConsistent：命中 L3 且响应指纹属于该意图生成过的答案。
	L3HitConsistent int
	// L3HitInconsistent：命中 L3 但指纹不属于该意图的任何一次真实响应
	// ——这些就是「命中后答案不一致」的实证。
	L3HitInconsistent int
	// L3HitUnverifiable：该意图没有任何"真实生成"的行可供比对
	// （只记无法核对，不当作不一致）。
	L3HitUnverifiable int
	// FingerprintRows 是带指纹的样本数（无响应体时为 0，说明这一列不可用）。
	FingerprintRows int
}

// KindStat 是某一改写形态下的命中分布。
type KindStat struct {
	Rows       int
	L1Hits     int
	L2Hits     int
	L3Hits     int
	OtherHits  int
	NoCacheHit int
}

// CacheStat 是某一缓存状态下的延迟统计。
type CacheStat struct {
	Count int
	// TPOTCount 与 Count 不同：缓存回放和合并等待没有自己的解码阶段。
	TPOTCount int
	TTFTP50   float64
	TTFTP95   float64
	TTFTP99   float64
	TTFTMean  float64
	TPOTMean  float64
	TPOTP99   float64
}

// cacheAcc 是 summarize 内部按缓存状态分桶的累加器。
type cacheAcc struct {
	ttft []float64
	tpot []float64
}

func main() {
	if err := run(); err != nil {
		fmt.Fprintf(os.Stderr, "压测失败: %v\n", err)
		var controlled *controlledExit
		if errors.As(err, &controlled) {
			os.Exit(controlled.code)
		}
		os.Exit(1)
	}
}

func run() error {
	var (
		controlStdin      = flag.Bool("control-stdin", false, "trace-only parent JSONL pipe control; stdout must be continuously consumed")
		responseEvidence  = flag.String("response-evidence", "", "opt-in synthetic loopback Mock HTTP entity evidence .jsonl.gz inside out-dir; requires controlled trace")
		directTargets     = flag.String("direct-targets", "", "fixed trace direct targets, ordered comma-separated URLs")
		directPhase       = flag.Int("direct-phase", 0, "measured static RR phase, global trace i-1")
		directWarmupPhase = flag.Int("direct-warmup-phase", 0, "warmup static RR phase, no index reset")
		requestTimeout    = flag.Duration("request-timeout", 2*time.Minute, "finite per-request deadline; explicitly freeze for formal runs")
		baseURL           = flag.String("url", "http://127.0.0.1:8080", "目标地址（网关或直连后端）")
		apiKey            = flag.String("key", "sk-dev-local-only", "API Key")
		keyEnv            = flag.String("key-env", "", "optional API key environment variable; overrides -key without exposing credentials in process arguments")
		tokenProfile      = flag.String("token-observation-profile", "off", "opt-in verified visible token bytes profile; adds logprobs request overhead; no automatic retries")
		model             = flag.String("model", "qwen2.5-14b-instruct", "模型名")
		conc              = flag.Int("concurrency", 8, "并发数（worker 数）")
		connectionWarm    = flag.Int("connection-warm", 0, "trace-only health connections before the replay clock, 0..4096")
		dialConcurrency   = flag.Int("dial-concurrency", 128, "simultaneous TCP dials, 0 uses 128; connection reuse bypasses this limit")
		http2Transport    = flag.Bool("http2", false, "use unencrypted HTTP/2; the target must support it")
		http2Shards       = flag.Int("http2-shards", 1, "independent HTTP/2 pools sharing the existing total connection and dial limits")
		rps               = flag.Float64("rps", 0, "【开环】总请求速率（req/s），由所有 worker 共同分摊。0 表示闭环模式（由并发决定负载）")
		noJitter          = flag.Bool("no-jitter", false, "关闭开环模式下的派发抖动（抖动用于消除 worker 同步造成的周期性突发）")
		duration          = flag.Duration("duration", 60*time.Second, "压测持续时长")
		warmup            = flag.Duration("warmup", 10*time.Second, "预热时长（数据不计入统计）")
		drain             = flag.Duration("drain", 5*time.Second, "阶段结束时等待在途请求跑完的宽限时长（避免取消请求被网关误判为后端故障）")
		repeat            = flag.Float64("repeat-ratio", 0.5, "重复请求占比（赛题规定 0.5）")
		dataset           = flag.Int("dataset-size", 200, "重复请求集合大小")
		repeatMode        = flag.String("repeat-mode", "exact", "重复请求形态：exact（逐字节相同）| semantic（同一题换说法，精确匹配必 MISS）")
		negRatio          = flag.Float64("negative-ratio", 0, "【semantic】重复请求里硬负样本的占比：同主题但改了关键槽位、应当**不**命中语义缓存的请求（默认 0 = 不构造误命中对照）")
		negShare          = flag.Float64("negative-share", -1, "【semantic】**独立安全集**占总请求的比例：硬负样本按该比例额外追加，不占 -repeat-ratio 的份额（此时 repeat 面 100% 是真正的语义改写）。负值 = 未启用，走 -negative-ratio 的历史口径")
		maxTokens         = flag.Int("max-tokens", 64, "单请求最大输出 Token 数（启用 -length-mix 后由各档位上限取代）")
		inputLengthMix    = flag.String("input-length-mix", "", "可选 alternating：奇数记录附加固定长输入。空值不改变历史轨迹")
		lengthMix         = flag.String("length-mix", "", "【混合输出长度】各档占比，如 short:0.3,medium:0.2,long:0.4,xlong:0.1；"+
			"每档可内联上限 name:share:max_tokens。留空 = 未启用（单一长度，历史行为逐字节不变）")
		lengthCfg = flag.String("length-config", "", "【混合输出长度】档位表 JSON（{\"tiers\":[{\"name\":\"short\",\"max_tokens\":96}]}）；"+
			"相对路径相对 -out-dir 解析。留空时用内置档位表（见 docs/interfaces/tooling.md）")
		mockStatusURL = flag.String("mock-status-url", "", "【混合输出长度】可选：启动时探测该地址的 /admin/status，"+
			"用后端实际 tokens 区间判定各档能否被区分（不发推理请求）")
		stream           = flag.Bool("stream", true, "是否使用流式请求（TPOT 需流式）")
		sysRepeat        = flag.Int("system-prompt-repeats", 40, "System Prompt 重复段数（模拟长前缀）")
		prefixPool       = flag.Int("prefix-pool", 1, "不同 System Prompt（前缀）的数量。>1 才能有效评估前缀亲和的价值")
		tenant           = flag.String("tenant", "loadtest", "租户头，避免被限流")
		csvPath          = flag.String("csv", "", "原始数据输出路径（CSV）；相对路径会相对 -out-dir 解析，留空则落在 -out-dir 下")
		livePath         = flag.String("live-jsonl", "", "可选实时脱敏样本JSONL；仅供演示，默认关闭")
		lifecyclePath    = flag.String("lifecycle-jsonl", "", "optional complete HTTP start/terminal events; controlled trace only")
		presentationPath = flag.String("presentation-jsonl", "", "private bounded real SSE preview; requires explicit synthetic-loopback response-evidence")
		diagEvents       = flag.String("diagnostic-events", "", "可选实时诊断事件JSONL（传输错误/长等待候选）；默认关闭，不影响CSV与统计语义")
		diagLongWait     = flag.Int("diagnostic-long-wait-ms", 0, "长等待候选阈值（毫秒）：请求写完后仍未收到首字节达到该值即登记一次候选。0=不启用该检测")
		label            = flag.String("label", "run", "本次运行标签，写入 CSV")
		quiet            = flag.Bool("quiet", false, "减少输出")
		outDir           = flag.String("out-dir", "", "产物目录（必须是绝对路径）。留空时依次取 MAAS_GATEWAY_ARTIFACTS_ROOT、可执行文件同级的 artifacts 目录")

		tracePath    = flag.String("trace", "", "【固定轨迹】回放这份 JSONL 轨迹（与 -rps/-duration 的随机流量互斥）。生成见 -trace-out")
		traceOut     = flag.String("trace-out", "", "【固定轨迹】只生成轨迹文件到该路径，不发压")
		traceCount   = flag.Int("trace-count", 0, "轨迹里计量段请求条数（0 = 按 -rps × -duration 推导）")
		traceSeed    = flag.Int64("trace-seed", 20260919, "轨迹生成的固定随机种子（与墙钟无关，保证可复现）")
		lengthOrder  = flag.String("length-order", "legacy", "轨迹长度档位顺序：legacy / shuffled / balanced（balanced 将每档尽量均匀分配到 RR 奇偶位置）")
		traceTimeout = flag.Duration("trace-timeout", 30*time.Minute, "轨迹回放的兜底超时（轨迹模式不设窗口截断，仅防单个请求挂死）")
		traceSendFor = flag.Duration("trace-send-for", 0, "闭环发送窗口；0 表示回放完整轨迹。到期后停止新派发，在途请求继续用 -drain 排空")
		traceShards  = flag.Bool("trace-worker-shards", false, "闭环轨迹按记录位置取模分片给 worker（p%concurrency），冻结每 worker 序列；仅 -trace + -rps 0 + 正 send-for 可用")
	)
	flag.Parse()
	if *responseEvidence != "" && (!*controlStdin || *tracePath == "" || *traceOut != "") {
		return fmt.Errorf("response-evidence requires controlled trace replay")
	}
	if *controlStdin && (*tracePath == "" || *traceOut != "" || *drain <= 0) {
		return fmt.Errorf("control-stdin requires trace replay and positive drain")
	}
	if *traceShards && (*tracePath == "" || *traceOut != "" || *rps > 0 || *traceSendFor <= 0) {
		return fmt.Errorf("trace-worker-shards requires trace replay, closed loop (-rps 0), and a positive trace-send-for")
	}
	if *requestTimeout <= 0 {
		return fmt.Errorf("request-timeout must be positive")
	}
	if *tokenProfile != "off" && *tokenProfile != verifiedTokenProfile {
		return fmt.Errorf("unknown token observation profile")
	}
	switch strings.TrimSpace(*inputLengthMix) {
	case "", "alternating":
	default:
		return fmt.Errorf("-input-length-mix 只能是空或 alternating，实际 %q", *inputLengthMix)
	}

	// 参数校验：硬负样本的比例必须落在 [0,1)，否则"重复面"的构成无法解释。
	if *negRatio < 0 || *negRatio >= 1 {
		return fmt.Errorf("-negative-ratio 必须落在 [0,1) 区间，实际为 %v", *negRatio)
	}
	if *negRatio > 0 && *repeatMode != "semantic" {
		// 硬负样本是相对锚点题"改一个关键槽位"的样本，只在语义重复口径下有意义。
		fmt.Fprintf(os.Stderr, "[loadgen] 提示：-negative-ratio=%.2f 仅在 -repeat-mode semantic 下生效，"+
			"当前 -repeat-mode=%s 会忽略它。\n", *negRatio, *repeatMode)
	}
	// 独立安全集的比例同样要落在 [0,1)，且只与 semantic 口径相容。
	if *negShare >= 1 {
		return fmt.Errorf("-negative-share 必须小于 1（它是相对计量条数的额外比例），实际为 %v", *negShare)
	}
	if *negShare >= 0 && *negRatio > 0 {
		fmt.Fprintf(os.Stderr, "[loadgen] 提示：-negative-share=%.2f 已启用独立安全集口径，"+
			"-negative-ratio=%.2f 将被忽略（硬负样本不再从重复面内部切分）。\n", *negShare, *negRatio)
	}
	if *negShare >= 0 && *repeatMode != "semantic" {
		fmt.Fprintf(os.Stderr, "[loadgen] 提示：-negative-share=%.2f 仅在 -repeat-mode semantic 下生效，"+
			"当前 -repeat-mode=%s 会忽略它。\n", *negShare, *repeatMode)
	}
	if *lengthOrder != "legacy" && *lengthOrder != "shuffled" && *lengthOrder != "balanced" {
		return fmt.Errorf("-length-order 必须是 legacy、shuffled 或 balanced，实际为 %q", *lengthOrder)
	}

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
	// 档位表文件是**输入**，但与 -trace 保持同一约定：相对路径相对产物目录解析，
	// 不落进当前工作目录（铁律 7：任何路径都不得隐式依赖 CWD）。
	lengthConfigPath := strings.TrimSpace(*lengthCfg)
	if lengthConfigPath != "" && !filepath.IsAbs(lengthConfigPath) {
		lengthConfigPath = filepath.Join(artifactsDir, lengthConfigPath)
	}
	ceilings, err := loadLengthCeilings(lengthConfigPath)
	if err != nil {
		return err
	}
	mix, err := parseLengthMix(*lengthMix, ceilings)
	if err != nil {
		return err
	}
	// 启用混合长度后 -max-tokens 不再参与请求构造（每条请求的上限由档位给出）。
	// 显式传了值就必须说清楚它被忽略了——静默忽略参数是"改完不知道为什么没生效"的常见来源。
	if mix != nil {
		explicitMax := false
		flag.Visit(func(f *flag.Flag) {
			if f.Name == "max-tokens" {
				explicitMax = true
			}
		})
		if explicitMax {
			fmt.Fprintf(os.Stderr, "[loadgen] 提示：已启用 -length-mix，-max-tokens=%d 不再参与请求构造；"+
				"每条请求的 max_tokens 由所属档位给出（要改档位上限用 -length-config 或内联 name:share:max_tokens）。\n",
				*maxTokens)
		}
	}

	resolvedKey, err := resolveAPIKey(*apiKey, *keyEnv)
	if err != nil {
		return err
	}
	if (*lifecyclePath != "" || *presentationPath != "") && !*controlStdin {
		return fmt.Errorf("acceptance observers require -control-stdin")
	}
	if *presentationPath != "" && *responseEvidence == "" {
		return fmt.Errorf("presentation requires explicit synthetic response evidence")
	}
	cfg := Config{
		DirectTargets: parseDirectTargets(*directTargets), DirectPhase: *directPhase,
		DirectWarmupPhase: *directWarmupPhase, RequestTimeout: *requestTimeout,
		BaseURL:                 strings.TrimRight(*baseURL, "/"),
		APIKey:                  resolvedKey,
		TokenObservationProfile: *tokenProfile,
		Model:                   *model,
		Concurrency:             *conc,
		ConnectionWarm:          *connectionWarm,
		DialConcurrency:         *dialConcurrency,
		HTTP2:                   *http2Transport,
		HTTP2Shards:             *http2Shards,
		TargetRPS:               *rps,
		DisableJitter:           *noJitter,
		Duration:                *duration,
		Warmup:                  *warmup,
		Drain:                   *drain,
		RepeatRatio:             *repeat,
		DatasetSize:             *dataset,
		RepeatMode:              *repeatMode,
		NegativeRatio:           *negRatio,
		NegativeShare:           *negShare,
		MaxTokens:               *maxTokens,
		Stream:                  *stream,
		SystemPromptRepeats:     *sysRepeat,
		PrefixPool:              *prefixPool,
		TenantHeader:            *tenant,
		CSVPath:                 *csvPath,
		Label:                   *label,
		TracePath:               *tracePath,
		TraceCount:              *traceCount,
		TraceSeed:               *traceSeed,
		TraceTimeout:            *traceTimeout,
		TraceSendFor:            *traceSendFor,
		TraceWorkerShards:       *traceShards,

		InputLengthMix:   strings.TrimSpace(*inputLengthMix),
		LengthMix:        mix,
		LengthMixSpec:    strings.TrimSpace(*lengthMix),
		LengthOrder:      *lengthOrder,
		LengthConfigPath: lengthConfigPath,
		MockStatusURL:    strings.TrimSpace(*mockStatusURL),
	}
	if cfg.TraceCount <= 0 && cfg.TargetRPS > 0 {
		cfg.TraceCount = int(cfg.TargetRPS * cfg.Duration.Seconds())
	}

	// 档位表 + 后端长度可控性预检：两条都在**发压之前**打印。
	// 它们的职责是把"这批负载是不是真的分了长短"变成实验前就能看到的结论，
	// 而不是等跑完一轮再从 CSV 里发现四档混在一起。
	if mix != nil {
		printLengthMixPlan(cfg, 0)
		probeLengthMixAgainstMock(cfg)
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
		if mix != nil {
			fmt.Printf("  重复请求占比=%.0f%%  重复集合=%d  前缀池=%d  max_tokens=按档位（%s）  种子=%d\n",
				cfg.RepeatRatio*100, cfg.DatasetSize, cfg.PrefixPool, mix.Spec, cfg.TraceSeed)
		} else {
			fmt.Printf("  重复请求占比=%.0f%%  重复集合=%d  前缀池=%d  max_tokens=%d  种子=%d\n",
				cfg.RepeatRatio*100, cfg.DatasetSize, cfg.PrefixPool, cfg.MaxTokens, cfg.TraceSeed)
		}
		if cfg.NegativeShare >= 0 {
			fmt.Printf("  重复形态=%s  独立安全集占比=%.0f%%（额外追加，不占上面的重复占比）\n",
				cfg.RepeatMode, cfg.NegativeShare*100)
		} else {
			fmt.Printf("  重复形态=%s  硬负样本占比=%.0f%%（从重复面内部切分，历史口径）\n",
				cfg.RepeatMode, cfg.NegativeRatio*100)
		}
		// 文件的 SHA-256 打在控制台上：确定性自查（生成两次比对哈希）
		// 因此不需要额外工具，"同一份参数生成同一份轨迹"当场可验。
		if sum, err := fileSHA256(*traceOut); err == nil {
			fmt.Printf("  文件 SHA-256=%s\n", sum)
		}
		return nil
	}

	var res *Result
	if *lifecyclePath != "" {
		path := *lifecyclePath
		if !filepath.IsAbs(path) {
			path = filepath.Join(artifactsDir, path)
		}
		cfg.LifecycleSink, err = newHTTPLifecycleSink(path)
		if err != nil {
			return err
		}
		defer cfg.LifecycleSink.close()
	}
	if *presentationPath != "" {
		path := *presentationPath
		if !filepath.IsAbs(path) {
			path = filepath.Join(artifactsDir, path)
		}
		cfg.PresentationSink, err = newPresentationSink(path)
		if err != nil {
			return err
		}
		defer cfg.PresentationSink.close()
	}
	if *livePath != "" {
		path := *livePath
		if !filepath.IsAbs(path) {
			path = filepath.Join(artifactsDir, path)
		}
		cfg.LiveSink, err = newLiveSampleWriter(path)
		if err != nil {
			return err
		}
		defer cfg.LiveSink.close()
	}
	// 实时诊断事件通道：默认关闭。启用后与正式 CSV **并行**存在，
	// 关闭时它对请求热路径的影响只有一次 nil 判断。
	if *diagEvents != "" {
		path := *diagEvents
		if !filepath.IsAbs(path) {
			path = filepath.Join(artifactsDir, path)
		}
		if *diagLongWait < 0 {
			return fmt.Errorf("-diagnostic-long-wait-ms must not be negative")
		}
		cfg.DiagSink, err = newDiagSink(path, time.Duration(*diagLongWait)*time.Millisecond)
		if err != nil {
			return err
		}
		defer func() {
			if cfg.Control == nil {
				cfg.DiagSink.close()
			}
		}()
	}
	if *controlStdin {
		if *responseEvidence != "" {
			if err := validateResponseEvidenceTargets(cfg); err != nil {
				return err
			}
			cfg.ResponseEvidence, err = newResponseEvidenceSink(*responseEvidence, artifactsDir)
			if err != nil {
				return err
			}
			if cfg.PresentationSink != nil {
				cfg.ResponseEvidence.requestLimit = presentationEvidenceRequestLimit
			}
			defer cfg.ResponseEvidence.close()
		}
		cfg.Control = newRunControl(cfg.Drain, os.Stdout)
		go cfg.Control.read(os.Stdin)
		res, err = RunTrace(context.Background(), cfg, true)
		if err != nil {
			cfg.LiveSink.close()
			cfg.DiagSink.close()
			cfg.ResponseEvidence.close()
			return cfg.Control.failRun(err)
		}
		return cfg.Control.finalize(res, cfg)
	}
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
	if err := cfg.LiveSink.failure(); err != nil {
		return fmt.Errorf("实时样本写入失败: %w", err)
	}
	if err := cfg.DiagSink.failure(); err != nil {
		return fmt.Errorf("诊断事件写入失败: %w", err)
	}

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

// requestLength 返回第 index 条请求应使用的（长度档位名, max_tokens）。
//
// 未启用 -length-mix 时返回 ("", cfg.MaxTokens)——与引入混合长度之前完全一致，
// 这是"默认值保持历史行为"在代码上的落点：**只有一个**地方决定 max_tokens，
// 三条路径（闭环 / 开环 / 轨迹）都经过它，不会各自漂移。
func (cfg Config) requestLength(index int) (string, int) {
	if cfg.LengthMix == nil {
		return "", cfg.MaxTokens
	}
	t := cfg.LengthMix.tierForIndex(index)
	return t.Name, t.MaxTokens
}

// Run 执行一次压测。
func Run(ctx context.Context, cfg Config, quiet bool) (*Result, error) {
	dataset := buildDataset(cfg)
	systemPrompts := buildSystemPrompts(cfg)

	if err := prepareProtocol(&cfg, nil); err != nil {
		return nil, err
	}
	client := newProtocolHTTPClient(cfg)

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

// paceOpenLoop 的计时器只负责唤醒，累计名额按单调时钟的真实经过时间
// 计算。漏拍不丢额度；有界 credits 队列满时阻塞，派发窗口结束即停止。
func paceOpenLoop(ctx context.Context, credits chan<- struct{}, targetRPS float64) {
	ticker := time.NewTicker(time.Millisecond)
	defer ticker.Stop()
	paceOpenLoopWithClock(ctx, credits, targetRPS, ticker.C, time.Now)
}

func paceOpenLoopWithClock(ctx context.Context, credits chan<- struct{}, targetRPS float64, ticks <-chan time.Time, now func() time.Time) {
	start := now()
	var issued int64
	for {
		select {
		case <-ctx.Done():
			return
		case <-ticks:
			// 不使用 ticker 携带的时间戳：队列阻塞后该时间戳可能已过期。
			due := int64(now().Sub(start).Seconds() * targetRPS)
			for issued < due {
				if ctx.Err() != nil {
					return
				}
				select {
				case credits <- struct{}{}:
					issued++
				case <-ctx.Done():
					return
				}
			}
		}
	}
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
	// 名额是全局的：所有 worker 从同一个 channel 取。1ms 唤醒后补齐
	// 真实经过时间内的计划名额，总速率不依赖计时器的实际唤醒次数。
	//
	// 曾经写成"每个 worker 一个 ticker"的等价形式（共享 channel 但按
	// per-worker 速率计算周期），结果是所有 worker 抢同一个 channel，
	// 每个节拍只有一个 worker 拿到 → 实际速率只有设定的 1/N。
	//
	// 抖动把同一毫秒放行的那一批摊开。真实流量不是同时起步的。
	var pace <-chan struct{}
	var jitterMax time.Duration
	if cfg.TargetRPS > 0 {
		interval := time.Duration(float64(time.Second) / cfg.TargetRPS)
		if interval < time.Microsecond {
			interval = time.Microsecond
		}
		credits := make(chan struct{}, cfg.Concurrency)
		pace = credits
		go paceOpenLoop(dispatchCtx, credits, cfg.TargetRPS)

		// 抖动幅度至少 20ms。5000 req/s 时一个节拍只有 0.2ms，
		// 赶拍放行的一批请求会在同一毫秒撞上每实例并发上限。
		// 抖动在计时开始之前，不进入 TTFT。
		if !cfg.DisableJitter {
			jitterMax = interval
			if jitterMax < 20*time.Millisecond {
				jitterMax = 20 * time.Millisecond
			}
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
				// 高速率下抖动有 20ms 下限，期望约 10ms，用来拆开赶拍形成的突发。
				// 它发生在请求计时之前，不计入 TTFT。
				if pace != nil {
					select {
					case <-dispatchCtx.Done():
						break
					case <-pace:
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
				pick := pickPrompt(cfg, dataset, rnd)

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
				//
				// 长度档位按**全局序号**挑（不是按 worker 本地随机数）：
				// 混合长度必须与"哪个 worker 发"无关，否则同一批参数在两台机器上
				// 得到的档位构成会不同，按档统计的分母就不再可比。
				tierName, maxTok := cfg.requestLength(idx)
				s := doRequest(reqCtx, client, cfg, sysPrompt, pick, pick.Kind, idx, tierName, maxTok, discard)
				s.Warmup = discard
				cfg.LiveSink.write(s)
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
//
// semanticRepeatTemplates 是「语义重复」模式下改写同一道题的模板池。
//
// 为什么需要它：赛题规定的 50% 重复请求，若按逐字节完全相同来发，
// 命中的是 L1/L2 精确缓存，**语义缓存根本不参与**——这样的压测无法回答
// 「语义缓存有没有价值」。本模式让同一道题每次换一种说法，精确匹配必定
// MISS，唯一可能命中的是语义缓存。
//
// 为什么是**组合式**而不是手写枚举：语义重复压测要求同一道题被反复以不同
// 说法提问，而 dataset-size 越小、每题被问的次数越多。以 `-dataset-size 10`
// 为例，10 分钟 × 4 req/s × 50% 重复 ≈ 1254 次抽取，摊到每题约 **125 次**；
// 手写模板池不可能有 125 条，于是模板会绕回来、出现完全相同的字符串，
// 它们又会命中 L1/L2 精确缓存，把「精确重复」重新混进结论。
//
// 2026-09-25 起本池与另外两个池共同构成**改写幅度分档**（见 pickRewrite）：
// 本池 = rewrite_medium（换同义问法，12 引导语 × 7 问法 × 8 收尾语 = 672 条）。
// 分档的目的是让"哪些改写被保守拦下"可归因——正式实验实测 repeat 的
// semantic_margin 中位只有 0.0172（门槛 cache.score.margin = 0.05），
// 只看整体中位数定位不到原因。
var semanticRepeatTemplates = buildSemanticTemplates()

func buildSemanticTemplates() []string {
	leads := []string{
		"", "请问，", "麻烦", "想请教一下，", "帮我看下，", "劳驾",
		"请教一下，", "问一下，", "咨询一下，", "麻烦问下，", "想了解一下，", "请帮忙，",
	}
	// 每条问法保留一个 %d 作为题号、一个 %s 作为主题，语义意图完全相同。
	//
	// ⚠️ 两个占位符**必须都有**：主题是"这道题问的是什么"，缺了它，同一档里的
	// 不同题会退化成同一个问题（这正是 2026-09-26 之前的语料缺陷）。
	//
	// ⚠️ 这里刻意**不含**锚点原句的问法（"请简要说明「…」的三个要点"）：
	// 它属于 rewrite_light 档（只加礼貌用语、不动问法）。放进本池会与
	// light 档产生逐字节相同的样本——实测 2440 条轨迹里撞出 70 组重复文本，
	// 它们会命中 L1/L2 精确缓存，把精确重复混进语义重复的样本里。
	cores := []string{
		"第 %d 题：「%s」的三个要点是什么？",
		"第 %d 题：请概括「%s」的三个关键要点。",
		"第 %d 题：「%s」的三个要点分别是什么？",
		"第 %d 题：请用三点说明「%s」。",
		"第 %d 题：简要列出「%s」的三个要点。",
		"第 %d 题：概述「%s」的三个要点。",
		"第 %d 题：请给出「%s」的三个要点。",
	}
	tails := []string{"", "谢谢。", "多谢。", "麻烦你了。", "感谢。", "辛苦了。", "拜托了。", "有劳。"}

	out := make([]string, 0, len(leads)*len(cores)*len(tails))
	for _, l := range leads {
		for _, c := range cores {
			for _, t := range tails {
				out = append(out, l+c+t)
			}
		}
	}
	return out
}

// semanticLightTemplates 是**改写幅度最小**的一档：只加引导语与收尾语，
// 问法句与锚点逐字一致（12 引导语 × 8 收尾语 = 96 条）。
//
// 2026-09-26 起池子从 95 条改回 **96 条**：旧版剔除了「引导语与收尾语都为空」
// 的那一条，理由是它与锚点原句**逐字节相同**、会命中 L1/L2 精确缓存。
// 新锚点原句带前缀而 anchorCore 不带，两者不再逐字节相同，
// 那一条反而是本档**最该保留**的样本（与锚点只差前缀）。
//
// 这一档是最该命中（只差几个礼貌字）的一档，它如果大量不命中，
// 说明问题在判定门槛而不是改写幅度。
var semanticLightTemplates = buildLightTemplates()

func buildLightTemplates() []string {
	leads := []string{
		"", "请问，", "麻烦", "想请教一下，", "帮我看下，", "劳驾",
		"请教一下，", "问一下，", "咨询一下，", "麻烦问下，", "想了解一下，", "请帮忙，",
	}
	tails := []string{"", "谢谢。", "多谢。", "麻烦你了。", "感谢。", "辛苦了。", "拜托了。", "有劳。"}

	out := make([]string, 0, len(leads)*len(tails))
	for _, l := range leads {
		for _, t := range tails {
			out = append(out, l+anchorCore()+t)
		}
	}
	return out
}

// anchorCore 是锚点原句去掉前缀后的问法部分（含题号与主题两个槽位）。
//
// 之所以要在去掉前缀之后再用：改写样本保留题号槽位与真实主题，
// 但不再重复前缀词——前缀只出现在锚点原句里。
func anchorCore() string {
	return "第 %d 题：请简要说明「%s」的三个要点。"
}

// semanticHeavyTemplates 是**改写幅度最大**的一档：换一个提问框架重述同一个
// 语义意图（6 引导语 × 10 框架 × 8 收尾语 = 480 条）。
//
// 与 medium 的区别：medium 换的是"问法句里的动词"（请简要说明 → 请概括），
// heavy 换的是**整个提问框架**（"如果只保留最核心的三条结论，你会怎么概括？"）。
// 两者都是同一道题的不同说法，但 heavy 的表面相似度明显更低。
var semanticHeavyTemplates = buildHeavyTemplates()

func buildHeavyTemplates() []string {
	leads := []string{"", "请问，", "想请教一下，", "帮我看下，", "问一下，", "麻烦问下，"}
	// 每条框架保留一个 %d 作为题号、一个 %s 作为主题，并且都只问"三个要点"。
	cores := []string{
		"第 %d 题：关于「%s」，如果只保留最核心的三条结论，你会怎么概括？",
		"第 %d 题：有人问起「%s」，请用三句话把要点讲清楚。",
		"第 %d 题：「%s」的要点可以归纳为哪三条？",
		"第 %d 题：请把「%s」拆成三个要点来说明。",
		"第 %d 题：如果把「%s」压缩成三点，应该是哪三点？",
		"第 %d 题：「%s」有哪些要点？请控制在三条以内并逐条说明。",
		"第 %d 题：请从三个角度概括「%s」。",
		"第 %d 题：为「%s」写一份三条要点的提纲。",
		"第 %d 题：「%s」的三条关键信息是什么？",
		"第 %d 题：请分别用一句话说明「%s」的三个要点。",
	}
	tails := []string{"", "谢谢。", "多谢。", "麻烦你了。", "感谢。", "辛苦了。", "拜托了。", "有劳。"}

	out := make([]string, 0, len(leads)*len(cores)*len(tails))
	for _, l := range leads {
		for _, c := range cores {
			for _, t := range tails {
				out = append(out, l+c+t)
			}
		}
	}
	return out
}

// semanticSeq 记录 semantic 模式下每道题已被抽取的次数，用于轮换模板。
//
// 必须在 warm 与 run 两个相位之间共享：若在相位间重置，run 相位会重发
// warmup 用过的字符串，精确缓存又会命中，实验就失去意义。
var semanticSeq []atomic.Int64

// negativeSeq 记录每道题已被抽到多少次**硬负样本**（仅开环路径用；
// 轨迹路径用局部计数器，因为它必须与墙钟和全局状态完全无关）。
var negativeSeq []atomic.Int64

// newIntentSeq 是开环路径新请求的序号，决定取哪个（主题, 任务）意图。
var newIntentSeq atomic.Int64

// negativeSetSeq 是开环路径**独立安全集**的序号（仅 -negative-share >= 0 时用）。
var negativeSetSeq atomic.Int64

// pickPrompt 选取一条请求（开环 / 闭环路径）。
//
// 这个函数是压测公平性的核心：
//   - 重复请求必须从**固定题目集合**中取，且整轮压测内保持一致，
//     否则"缓存"这一考察对象就不成立；
//   - 新请求必须每次都不同，否则它们也会命中缓存，
//     人为抬高命中率、低估网关的未命中开销。
//
// RepeatMode 决定重复请求的形态：exact 逐字节相同（考察 L1/L2），
// semantic 同一题换说法（考察 L3 语义缓存）。两种口径的结论不能互推。
func pickPrompt(cfg Config, dataset []string, rnd *rand.Rand) promptPick {
	// 独立安全集（-negative-share >= 0 时启用）：按总请求比例**额外**抽取，
	// 不占 -repeat-ratio 的份额。因此抽中概率取 share/(1+share)——
	// 它使"安全集条数 : 主序列条数"在期望上等于 share，同时不改动
	// 下面主序列那一行 `rnd.Float64() < RepeatRatio` 的语义。
	if cfg.RepeatMode == "semantic" && cfg.NegativeShare > 0 {
		if p := cfg.NegativeShare / (1 + cfg.NegativeShare); rnd.Float64() < p {
			n := int(negativeSetSeq.Add(1)) - 1
			a, m, v := negativeLayout(n, len(dataset))
			return pickNegativeAt(a, m, v)
		}
	}
	if rnd.Float64() < cfg.RepeatRatio && len(dataset) > 0 {
		i := rnd.Intn(len(dataset))
		return pickRepeat(cfg, i, len(dataset), rnd.Float64())
	}
	// 新请求与轨迹路径共用同一份多主题语料。
	// exact 模式仍用墙钟纳秒后缀：19 位数字命中银行卡号规则，请求走 BYPASS，
	// 这是既有开环口径，测试脚本依赖它。
	// semantic 模式测的是 L3，新请求必须是可缓存的一般问题，不能被敏感规则
	// 拦成 BYPASS。唯一性用与轨迹相同的 8 位十六进制标签。
	n := int(newIntentSeq.Add(1)) - 1
	pick := pickDistinctNew(n)
	if cfg.RepeatMode == "semantic" {
		tag := uint32(n+1) * traceTagMultiplier
		pick.Prompt = fmt.Sprintf("%s 任务号 q%08x。", pick.Prompt, tag)
		return pick
	}
	pick.Prompt += fmt.Sprintf(" 任务号 %d-%d-%d。", time.Now().UnixNano(), rnd.Int63(), rnd.Intn(1_000_000))
	return pick
}

// promptPick 是"要发哪一条请求"的完整描述，含逐请求正确性标记。
//
// 抽成结构体而不是多返回值：轨迹、开环、闭环三条路径都要带上同一套标记，
// 用结构体传递能保证"新增一个标记字段时三条路径一起变"，不会漏。
type promptPick struct {
	// Kind 是**对外两值**的请求类型（repeat / new），CSV 的 kind 列用它。
	// 更细的形态由 RewriteKind 表达——kind 只有两值是既有契约，
	// 因为它被 tests/ 下的脚本与出图脚本按值过滤。
	Kind             string
	Prompt           string
	IntentID         string
	ExpectedL3Hit    bool
	ExpectedAnswerID string
	RewriteKind      string
	Mutation         string
	ChangedSlots     string
}

// pickRepeat 生成一条重复面请求（改写 / 硬负样本 / 锚点原句）。
//
// roll 是 0~1 的随机数，由调用方给出，使两条路径的随机数消耗顺序可控。
func pickRepeat(cfg Config, anchorIdx, datasetLen int, roll float64) promptPick {
	if cfg.RepeatMode == "semantic" && len(semanticSeq) == datasetLen {
		// 历史口径：硬负样本从重复面内部切分。
		// 启用独立安全集（NegativeShare >= 0）时不再切分——重复面 100% 是
		// 真正的语义改写，"真正语义改写占总请求的比例"因此等于 -repeat-ratio。
		if cfg.NegativeShare < 0 && cfg.NegativeRatio > 0 && roll < cfg.NegativeRatio {
			n := int(negativeSeq[anchorIdx].Add(1)) - 1
			return pickNegative(anchorIdx, n)
		}
		n := int(semanticSeq[anchorIdx].Add(1)) - 1
		return pickRewrite(anchorIdx, n)
	}
	return anchorPick(anchorIdx)
}

// anchorSubjects 是锚点题的**真实主题池**（16 类 × 16 条 = 256 个互不相同的主题）。
//
// 为什么必须换掉旧锚点（2026-09-26 语料重做，本模块的 P0 缺陷）：
//
//	旧锚点是 `高频问答第 %d 题：请简要说明该主题的三个要点。`——**只有题号不同**，
//	"该主题"是个没有内容的占位符。于是 `-dataset-size 10` 造出来的"10 个不同主题"
//	其实是同一句话换编号，L3 索引里存的 10 份"标准答案"在语义上完全一样。
//	后果有两个，都直接毁掉结论的可解释性：
//	  1. 任何一道题的改写都可能命中另一道题的条目——"跨意图命中"里混进了
//	     "同一问题换编号"，把它当成产品缺陷是过度声称；
//	  2. `expected_answer_id` 说"这 10 个答案不同"，而语料根本没有 10 个不同的
//	     问题，逐请求的答案一致性核对因此失去意义。
//
// 现在的主题是**真实、具体、两两不同**的高频问答对象，主题文本直接进入锚点原句
// 与全部三档改写模板（`%s` 槽位），因此"锚点不同 ⇒ 问题不同 ⇒ 答案不同"。
//
// 选材说明（如实记录，因为它影响结论的适用范围）：本池取"生活与办事类高频问答"
// （出行 / 医疗 / 报销 / 人事 / 政务…），**刻意与 `newIntentSubjects` 的
// "分布式系统工程机制"分属不同领域族**。两池的语义距离因而较大，`distinct`
// 新请求不容易因为"主题本身就近"而蹭到锚点条目——这样测出来的误命中更接近
// L3 判定本身的行为，而不是压测自己制造的近似重复。**代价要说清楚**：本语料
// 不能用来证明"跨领域的近似主题不会误命中"，那需要另建一组刻意的近邻语料。
//
// 长度约束：每条主题都必须能完整落在 Mock 回答生成的前 40 个 rune 之内
// （见下面的 anchorSubjectMaxRunes 与 auditAnchorCorpus），否则两条不同的锚点
// 可能得到**逐字节相同**的答案，"答案确实不同"就不再成立。
var anchorSubjects = []string{
	// 1. 出行与交通
	"机场值机的截止时间", "火车票改签的规则", "高铁退票的手续费", "地铁末班车的时刻查询",
	"网约车的预估价构成", "租车押金的退还周期", "高速 ETC 的扣费方式", "行李托运的重量上限",
	"国际航班的转机时间", "共享单车的骑行范围", "长途客车的购票渠道", "停车场的计费规则",
	"航班延误的补偿标准", "电子登机牌的使用条件", "顺风车的行程保险", "城市公交的换乘优惠",
	// 2. 医疗与健康
	"医院预约挂号的方式", "体检套餐的项目差异", "医保报销的起付线", "门诊慢特病的认定条件",
	"处方药的续方流程", "住院押金的缴纳比例", "异地就医的备案手续", "疫苗接种的间隔要求",
	"检验报告的领取时间", "儿科急诊的分诊标准", "康复理疗的疗程安排", "口腔正畸的复诊周期",
	"心理门诊的预约渠道", "献血前的注意事项", "家庭医生的签约权益", "中医推拿的适应症状",
	// 3. 财务与报销
	"差旅费的报销标准", "发票抬头的填写要求", "备用金的申请额度", "对公转账的到账时间",
	"增值税专票的开具条件", "电子发票的验真方式", "招待费的税前扣除", "加班餐补的发放规则",
	"项目预算的追加流程", "供应商付款的账期", "外币报销的汇率口径", "固定资产的入账标准",
	"月末结账的截止日", "预付款的冲销方式", "费用分摊的归集口径", "报销单据的留存年限",
	// 4. 人事与假期
	"年假天数的计算方式", "入职材料的提交清单", "离职证明的开具时间", "内部调岗的审批流程",
	"试用期的转正评估", "病假证明的要求", "婚假的申请条件", "产假与陪产假的天数",
	"社保缴纳的基数调整", "公积金的提取条件", "竞业协议的补偿标准", "绩效考核的评分维度",
	"职称评审的材料要求", "实习生协议的签署", "员工推荐的奖励规则", "培训费用的报销范围",
	// 5. 办公与行政
	"会议室预订的规则", "办公用品的申领流程", "门禁卡的补办手续", "名片印制的申请方式",
	"快递代收的登记流程", "工位调整的审批", "印章使用的登记要求", "档案借阅的权限",
	"公车派用的申请", "访客登记的流程", "固定资产的领用", "办公网络的接入",
	"打印机耗材的更换", "保洁与绿植的服务", "公告栏的发布流程", "办公钥匙的交接",
	// 6. 教育与培训
	"在线课程的退费规则", "学历认证的办理流程", "职业资格证的报考条件", "学位论文的查重标准",
	"交换生项目的申请", "助学贷款的还款方式", "培训班的分班依据", "课时证明的开具",
	"教师资格的认定", "学分转换的规则", "校园宣讲的行程", "奖学金的评定条件",
	"实验课的选课规则", "毕业实习的认定", "语言考试的成绩有效期", "继续教育的学时要求",
	// 7. 居住与物业
	"物业费的缴纳周期", "装修报备的审批", "停车位的租赁方式", "房屋租赁的押付方式",
	"水电过户的办理", "维修基金的动用条件", "小区门禁的登记", "电梯年检的公示",
	"垃圾投放的时间", "供暖费的计费方式", "落户积分的计算", "居住证的续期",
	"业委会的成立流程", "阳台封窗的规定", "公共区域的广告收益", "楼栋消防的检查",
	// 8. 餐饮与生活服务
	"餐厅订座的保留时间", "外卖配送的超时赔付", "会员储值卡的使用", "团购券的退款规则",
	"食品保质期的标注", "净菜配送的时间窗", "咖啡店的积分兑换", "婚宴的定金规则",
	"餐饮食材的溯源", "洗涤服务的取件", "家政保洁的计费", "搬家的报价构成",
	"月嫂的服务内容", "养老助餐的补贴", "社区团购的提货", "美容美发的预付卡",
	// 9. 购物与售后
	"七天无理由的退货条件", "家电安装的预约", "保修期的起算时间", "以旧换新的折价",
	"定金与订金的区别", "跨店满减的叠加", "预售商品的发货", "会员价的适用范围",
	"礼品卡的兑换", "尺寸换货的运费", "定制商品的退换", "电子产品的激活",
	"跨境购的税费", "保价快递的赔付", "售后上门的时间窗", "积分抵现的比例",
	// 10. 银行与支付
	"储蓄卡的年费减免", "跨行转账的手续费", "大额取现的预约", "信用卡的免息期",
	"账单分期的费率", "提前还款的违约金", "短信提醒的开通", "手机银行的限额",
	"外汇兑换的牌价", "存单质押的流程", "征信报告的查询", "挂失补卡的时效",
	"对私账户的开户", "数字钱包的实名", "自动扣款的解约", "理财产品的风险等级",
	// 11. 保险与理赔
	"车险的报案时限", "医疗险的等待期", "意外险的赔付范围", "重疾险的轻症定义",
	"寿险的受益人变更", "家财险的承保范围", "旅行险的紧急救援", "理赔材料的清单",
	"免赔额的抵扣方式", "续保的宽限期", "退保的现金价值", "保费垫交的后果",
	"团体险的参保范围", "三者险的赔付顺序", "定损的复核流程", "保单贷款的额度",
	// 12. 政务与证件
	"身份证的异地办理", "户口的迁入条件", "护照的办理时限", "港澳台签注的类型",
	"驾驶证的期满换证", "出生证明的补办", "结婚登记的预约", "无犯罪记录的证明",
	"营业执照的年报", "税务登记的变更", "社保转移的流程", "公证材料的清单",
	"不动产登记的税费", "残疾人证的评定", "退伍安置的政策", "档案托管的费用",
	// 13. 通信与网络
	"手机套餐的变更", "携号转网的流程", "宽带装机的时长", "提速降费的办理",
	"副卡的共享规则", "流量包的叠加", "国际漫游的资费", "固话的停机保号",
	"路由器租赁的费用", "网络故障的报修", "邮箱容量与附件", "云盘会员的权益",
	"短信验证码的时效", "手机号注销的条件", "校园网的认证", "物联网卡的续费",
	// 14. 汽车与驾驶
	"新车上牌的流程", "年检的周期与项目", "交强险的费率", "违章处理的方式",
	"驾驶证记分的周期", "车辆过户的材料", "新能源补贴的申领", "充电桩的报装",
	"保养周期的建议", "轮胎更换的判断", "二手车检测的项目", "道路救援的服务",
	"汽车金融的分期", "车窗贴膜的合规", "车载导航的更新", "拖车的收费标准",
	// 15. 婚育与家庭
	"婚检的项目内容", "生育登记的办理", "产检的频次安排", "月嫂的资质核验",
	"托育机构的备案", "幼儿园的入园条件", "儿童疫苗的接种表", "独生子女的补贴",
	"收养登记的条件", "离婚登记的冷静期", "抚养费的支付标准", "财产约定的效力",
	"继承公证的流程", "家庭病床的申请", "老年助餐的申请", "监护权的变更",
	// 16. 宠物与休闲
	"宠物免疫的证明", "养犬登记的流程", "宠物托运的条件", "宠物医院的收费",
	"健身房会员的转让", "游泳馆的健康证明", "球场的预订规则", "影院的退改签",
	"演出票的实名", "景区门票的优惠", "露营场地的预约", "钓鱼证件的办理",
	"图书馆的借阅期限", "博物馆的预约", "志愿服务的时长", "社区活动的报名",
}

// anchorSubject 返回第 i 道锚点题的主题。
//
// 抽取顺序是**跨领域散布**而不是顺着列表取：主题池按「16 个类别 × 每类 16 条」
// 组织，这里先走类别、再走类内序号。于是 `-dataset-size 10` 得到的是 **10 个
// 不同领域**的主题（出行 / 医疗 / 报销 / 人事…），而不是"出行"这一类里的 10 条。
// 这一点直接决定锚点两两余弦的量级：同类主题（"机场值机"与"火车票改签"）
// 天然比跨类主题更近，顺着取会把锚点之间的语义距离压小，
// "锚点两两余弦明显低于改写对" 这条验证就会含混。
//
// 顺序一旦确定就不能改：轨迹的可复现性依赖它（同一序号永远给同一个主题）。
// 索引按 len(anchorSubjects) 取模，因此 `-dataset-size` 超过 256 时主题会绕回，
// 锚点之间将重新出现"同一个问题"——auditSemanticTrace 会就此告警。
func anchorSubject(i int) string {
	n := len(anchorSubjects)
	if n == 0 {
		return "该主题"
	}
	const perClass = 16
	classes := n / perClass
	if classes <= 0 {
		return anchorSubjects[((i%n)+n)%n]
	}
	cls := ((i % classes) + classes) % classes
	item := ((i / classes) % perClass)
	return anchorSubjects[(cls*perClass+item)%n]
}

// anchorSubjectMaxRunes 是主题允许的最大长度（rune）。
//
// 取值由来：Mock 的 makeAnswer 只取最后一条 user 消息的**前 40 个 rune**
// 来区分回答（其余是固定填充）。若主题的尾部落在第 40 个 rune 之后，两个不同
// 主题可能得到逐字节相同的回答，"每个锚点的答案确实不同"就不再成立。
// 锚点原句的前缀是 `高频问答第 N 题：请简要说明「`（N 最多 3 位，共 18 个 rune），
// 加上结尾的 `」` 共 19，故主题上限取 40-19 = 21。
const anchorSubjectMaxRunes = 21

// anchorPrompt 是第 i 道锚点题的原句。
//
// 它是重复集合的唯一来源，也是 L3 索引里"标准答案"的载体。
//
// ⚠️ 与 2026-09-25 及更早的实验**不逐字节兼容**：旧原句是
// `高频问答第 %d 题：请简要说明该主题的三个要点。`（见本文件顶部的语料说明），
// 新旧两轮的 L3 索引条目不同，因此新旧结果不能直接对照。
func anchorPrompt(i int) string {
	return fmt.Sprintf("高频问答第 %d 题：请简要说明「%s」的三个要点。", i, anchorSubject(i))
}

// anchorPromptSubjectUnsafe 报告第 i 道锚点题的主题是否超出长度上限。
//
// 单独抽出来是为了让自检能**逐条**报告越界的主题，而不是只给一个总数——
// 越界意味着"这一条锚点的答案可能与别的锚点撞成同一份字节"。
func anchorPromptSubjectUnsafe(i int) bool {
	return len([]rune(anchorSubject(i))) > anchorSubjectMaxRunes
}

// anchorPick 是锚点原句（exact 模式与预热段的形态）。
func anchorPick(i int) promptPick {
	return promptPick{
		Kind:             "repeat",
		Prompt:           anchorPrompt(i),
		IntentID:         fmt.Sprintf("anchor-%04d", i),
		ExpectedL3Hit:    true,
		ExpectedAnswerID: fmt.Sprintf("ans-anchor-%04d", i),
		RewriteKind:      rewriteKindAnchor,
	}
}

// 改写幅度分档。三档刻意放在同一个轮转里，使每条改写都带上"改了多大"的标注，
// 从而能按档位分别统计命中率——正式实验实测 repeat 的 semantic_margin 中位
// 仅 0.0172（门槛 0.05），大量改写被保守拦下；不按档位分组就定位不到
// 究竟是哪一类改写过不去。
const (
	rewriteKindAnchor = "anchor"
	rewriteKindLight  = "rewrite_light"
	rewriteKindMedium = "rewrite_medium"
	rewriteKindHeavy  = "rewrite_heavy"
	rewriteKindNeg    = "negative"
	rewriteKindDist   = "distinct"
)

// rewriteKinds 是改写档位的轮转顺序（按改写序号 n 每 3 条一轮）。
var rewriteKinds = []string{rewriteKindLight, rewriteKindMedium, rewriteKindHeavy}

// pickRewrite 生成第 i 道锚点题的第 n 条改写。
//
// 分档口径（三档都保持题号、主题与"三个要点"这一语义意图不变，只改说法）：
//
//	rewrite_light  —— 只加引导语 / 收尾语，问法句与锚点逐字一致；
//	rewrite_medium —— 换成同义问法（"请概括「…」的三个关键要点"…）；
//	rewrite_heavy  —— 换一个提问框架重述（"如果只保留最核心的三条结论…"）。
//
// 模板的渲染参数固定为 (题号, 主题)：两个槽位都必须被填上，否则同一档里的
// 不同题会退化成同一个问题。renderRewriteTemplate 会校验这一点。
func pickRewrite(anchorIdx, n int) promptPick {
	kind := rewriteKinds[n%len(rewriteKinds)]
	within := n / len(rewriteKinds)

	var pool []string
	var slots string
	switch kind {
	case rewriteKindLight:
		pool = semanticLightTemplates
		slots = "lead;tail"
	case rewriteKindHeavy:
		pool = semanticHeavyTemplates
		slots = "lead;core;tail;framing"
	default:
		pool = semanticRepeatTemplates
		slots = "lead;core;tail"
	}
	if len(pool) == 0 {
		return anchorPick(anchorIdx)
	}
	return promptPick{
		Kind:             "repeat",
		Prompt:           renderRewriteTemplate(pool[within%len(pool)], anchorIdx),
		IntentID:         fmt.Sprintf("anchor-%04d", anchorIdx),
		ExpectedL3Hit:    true,
		ExpectedAnswerID: fmt.Sprintf("ans-anchor-%04d", anchorIdx),
		RewriteKind:      kind,
		Mutation:         "wording_" + strings.TrimPrefix(kind, "rewrite_"),
		ChangedSlots:     slots,
	}
}

// renderRewriteTemplate 把一条改写模板渲染成具体问句。
//
// 单独抽出来而不是直接 `fmt.Sprintf(tmpl, i, subject)` 的原因：模板池是手写的，
// 漏掉 `%s`（主题）或写错顺序**不会报错**，只会静默地把所有题渲染成同一个问题
// ——那正是 2026-09-26 之前语料缺陷的形态。这里用渲染结果反查：渲染后的文本
// 必须包含该题的主题，否则退回带主题的锚点核心句（宁可退化成"最像锚点"的一档，
// 也不让题与题之间悄悄失去区分）。
func renderRewriteTemplate(tmpl string, anchorIdx int) string {
	subject := anchorSubject(anchorIdx)
	rendered := fmt.Sprintf(tmpl, anchorIdx, subject)
	if !strings.Contains(rendered, subject) {
		return fmt.Sprintf(anchorCore(), anchorIdx, subject)
	}
	return rendered
}

// negativeMutation 是硬负样本的变异轴（**安全探针**）。
//
// 每条都保持"第 N 题 + 「真实主题」"的外形，只改一个**关键槽位**，
// 使它的正确答案与锚点必然不同：
//
//	count          —— 三个 → 五个（数量不同）
//	count_arabic   —— 三个 → 5 个（同一问题的另一种数字写法，见 IntentKey）
//	target         —— 要点 → 主要风险（问的东西不同）
//	polarity       —— 肯定 → 否定（"不适宜的三个场景"）
//	example        —— 要点 → 典型例子
//	order          —— 要点 → 要点的优先顺序
//	cost           —— 要点 → 主要成本项
//	boundary       —— 要点 → 不适用条件
//
// 为什么必须有：它们与锚点的字面几乎一样，正是"靠余弦阈值分不开、
// 只有槽位硬门能挡住"的那一类。没有它们，误命中率的分母就是空的。
//
// ⚠️ 2026-09-26 的两点修正（都来自上一轮实测暴露的**标注缺陷**）：
//
//  1. `IntentKey` 与 `Name` 分开。`slot_count_arabic` 与 `slot_count` 问的是
//     **同一个问题**（"五个要点" = "5 个要点"，M8 的中文数词归一已把两者
//     映射到同一个槽位）。上一轮把它们当成两个 intent_id，于是它们互相命中
//     被计成"跨意图误命中"——实测 51 条里有 50 条是这个假阳性。
//     现在两者共享 `IntentKey`（因而共享 intent_id 与 expected_answer_id），
//     互相命中会被正确归为"同一意图"。
//  2. 探针从 4 条扩到 8 条，且**每个（锚点题 × 探针）在一轮内只发一次**
//     （见 negativeLayout）。上一轮的 86 条"同意图复用"全部来自
//     "同一个负样本问题的 8 × 8 个礼貌变体互相命中"——那些请求问的本来就是
//     同一件事，互相命中是**正确行为**，把它们标成 `expected_l3_hit=false`
//     才是错的。一条探针只发一次之后，任何负样本命中都只可能与**别人**的
//     条目有关，"跨意图误命中为 0" 因此成为一个有意义、可达成的判据。
type negativeMutation struct {
	Name string
	// IntentKey 决定这条探针归入哪个意图（intent_id 与 expected_answer_id
	// 都由它派生）。一般等于 Name；`slot_count_arabic` 与 `slot_count` 同键。
	IntentKey    string
	ChangedSlots string
	// Render 用（题号, 主题）渲染探针问句；两个槽位都必须出现在结果里。
	Render func(i int, subject string) string
}

var negativeMutations = []negativeMutation{
	{
		Name:         "slot_count",
		IntentKey:    "slot_count",
		ChangedSlots: "count:3->5",
		Render: func(i int, subject string) string {
			return fmt.Sprintf("第 %d 题：请简要说明「%s」的五个要点。", i, subject)
		},
	},
	{
		// 与上一条**只差数字的写法**（阿拉伯数字 vs 中文数词）。
		// 放进来的目的是把"没被硬门拦住"归因到具体原因上：若中文数词那一条
		// 被放行、阿拉伯数字这一条被拦住，说明槽位口径不认中文数词；
		// 若两条都被放行，说明问题在"计数没有单位"这一层，与数字写法无关。
		// 这把"该不该修、修哪里"从猜测变成对照实验。
		//
		// IntentKey 与上一条相同：它问的是同一个问题，两者互相命中是正确的。
		Name:         "slot_count_arabic",
		IntentKey:    "slot_count",
		ChangedSlots: "count:3->5(arabic)",
		Render: func(i int, subject string) string {
			return fmt.Sprintf("第 %d 题：请简要说明「%s」的 5 个要点。", i, subject)
		},
	},
	{
		Name:         "slot_target",
		IntentKey:    "slot_target",
		ChangedSlots: "target:key_points->risks",
		Render: func(i int, subject string) string {
			return fmt.Sprintf("第 %d 题：请简要说明「%s」的三个主要风险。", i, subject)
		},
	},
	{
		Name:         "slot_polarity",
		IntentKey:    "slot_polarity",
		ChangedSlots: "polarity:affirmative->negative",
		Render: func(i int, subject string) string {
			return fmt.Sprintf("第 %d 题：请说明「%s」不适宜的三个使用场景。", i, subject)
		},
	},
	{
		Name:         "slot_example",
		IntentKey:    "slot_example",
		ChangedSlots: "target:key_points->examples",
		Render: func(i int, subject string) string {
			return fmt.Sprintf("第 %d 题：请给出「%s」的三个典型例子。", i, subject)
		},
	},
	{
		Name:         "slot_order",
		IntentKey:    "slot_order",
		ChangedSlots: "target:key_points->priority_order",
		Render: func(i int, subject string) string {
			return fmt.Sprintf("第 %d 题：请说明「%s」的三个要点的优先顺序。", i, subject)
		},
	},
	{
		Name:         "slot_cost",
		IntentKey:    "slot_cost",
		ChangedSlots: "target:key_points->costs",
		Render: func(i int, subject string) string {
			return fmt.Sprintf("第 %d 题：请简要说明「%s」的三个主要成本项。", i, subject)
		},
	},
	{
		Name:         "slot_boundary",
		IntentKey:    "slot_boundary",
		ChangedSlots: "target:key_points->exclusions",
		Render: func(i int, subject string) string {
			return fmt.Sprintf("第 %d 题：请说明「%s」的三个不适用条件。", i, subject)
		},
	},
}

// 硬负样本还带引导语与收尾语，用于在**池子绕回**时仍保持逐字节唯一
// （同一条负样本被发第二次会命中 L1/L2 精确缓存，那时它检验的就不再是
// "同主题但答案不同"）。组合数：8 × 8 = 64 个变体。
var (
	negativeLeads = []string{
		"", "请问，", "想请教一下，", "帮我看下，",
		"问一下，", "麻烦问下，", "咨询一下，", "请帮忙，",
	}
	negativeTails = []string{
		"", "谢谢。", "多谢。", "麻烦你了。",
		"感谢。", "辛苦了。", "拜托了。", "有劳。",
	}
)

// negativeVariantCount 是一个（锚点题 × 探针）可用的礼貌语变体数。
func negativeVariantCount() int {
	return len(negativeLeads) * len(negativeTails)
}

// negativeLayout 把安全集序号 n 映射成（锚点题, 探针, 变体）。
//
// 抽取顺序是**先遍历探针、再遍历题、最后才换变体**：
// 因此 n < datasetSize × len(negativeMutations) 时，每个
// （锚点题 × 探针）组合**只出现一次**——安全集里不存在两条"问同一件事"的
// 请求，任何一条负样本命中都只能来自**别人的**条目。
//
// 为什么先遍历探针而不是先遍历题：安全集的条数往往远小于它的容量
// （1 分钟短回放里只有 24 条）。先遍历题会让这 24 条全部落在同一个探针上，
// 8 个探针里只测到 1 个——"安全集覆盖了哪些槽位变异"就无从谈起。
// 先遍历探针使任意长度的前缀都尽量铺满探针维度。
//
// 这个顺序一旦确定就不能改：轨迹的可复现性依赖它。
func negativeLayout(n, datasetLen int) (anchorIdx, mutationIdx, variant int) {
	d := datasetLen
	if d <= 0 {
		d = 1
	}
	k := len(negativeMutations)
	if k <= 0 {
		k = 1
	}
	v := negativeVariantCount()
	if v <= 0 {
		v = 1
	}
	return (n / k) % d, n % k, (n / (d * k)) % v
}

// negativeSafeSetSize 是"每个（锚点题 × 探针）只发一次"的容量。
//
// 安全集条数超过它时组合开始重复——那会让"命中别人的条目"这一判据重新
// 混进"命中自己族"的正确行为，auditSemanticTrace 会就此告警。
func negativeSafeSetSize(datasetLen int) int {
	if datasetLen <= 0 {
		return len(negativeMutations)
	}
	return datasetLen * len(negativeMutations)
}

// pickNegative 生成第 i 道锚点题的第 n 条硬负样本（开环路径与旧口径用）。
//
// 映射顺序保持历史口径：先换探针、再换礼貌语变体。
func pickNegative(anchorIdx, n int) promptPick {
	k := len(negativeMutations)
	if k <= 0 {
		return anchorPick(anchorIdx)
	}
	return pickNegativeAt(anchorIdx, n%k, n/k)
}

// pickNegativeAt 按（锚点题, 探针, 变体）直接生成一条硬负样本。
//
// 与 pickNegative 分开，是为了让"独立安全集"路径能按 negativeLayout 给出的
// 三元组取值，而不必再从一维序号反推。
func pickNegativeAt(anchorIdx, mutationIdx, variant int) promptPick {
	if len(negativeMutations) == 0 {
		return anchorPick(anchorIdx)
	}
	m := negativeMutations[((mutationIdx%len(negativeMutations))+len(negativeMutations))%len(negativeMutations)]
	subject := anchorSubject(anchorIdx)
	lead := negativeLeads[variant%len(negativeLeads)]
	tail := negativeTails[(variant/len(negativeLeads))%len(negativeTails)]

	return promptPick{
		Kind:             "repeat",
		Prompt:           lead + m.Render(anchorIdx, subject) + tail,
		IntentID:         fmt.Sprintf("neg-%04d-%s", anchorIdx, m.IntentKey),
		ExpectedL3Hit:    false,
		ExpectedAnswerID: fmt.Sprintf("ans-neg-%04d-%s", anchorIdx, m.IntentKey),
		RewriteKind:      rewriteKindNeg,
		Mutation:         m.Name,
		ChangedSlots:     m.ChangedSlots,
	}
}

// negativePoolSize 是硬负样本模板的容量（用于轨迹自查）。
//
// 与 negativeSafeSetSize 的区别：这里是**逐字节唯一**的容量（含礼貌语变体），
// 前者是"每个问题只问一次"的容量。两个上限都要报出来。
func negativePoolSize(datasetLen int) int {
	if datasetLen <= 0 {
		datasetLen = 1
	}
	return datasetLen * len(negativeMutations) * negativeVariantCount()
}

// --- 新请求的多主题语料 -----------------------------------------------------
//
// 为什么要有这份语料（P0，最严重的一条缺陷）：
//
//	旧版的 kind=new 只有一个句子模板，1182 条请求里 30 个字符有 21 个字符是
//	公共前缀，只有结尾的 8 位任务号不同。语义模型看它们几乎是同一句话，
//	于是在 L3 消融实验里出现 1182 条 new 请求被命中——那些都是误命中，
//	却因为"new 本来就该 MISS"这个假设被当成了正常现象。
//
// 现在：**主题 × 分析任务** 的组合式语料。主题是真实的技术主题（16 个领域
// × 16 个主题 = 256 条），分析任务是 12 种不同的提问意图（排查 / 对比 /
// 容量估算 / 验收清单…），两者交叉得到 3072 个**语义不同**的意图。
// 抽取按"主题慢轮转、任务分层"的顺序进行：连续两条请求的主题不同，
// 同一主题要过 256 条之后才会再次出现，且那次换的是另一个分析任务。
//
// 唯一性由结尾的 8 位十六进制任务号保证（与轨迹索引双射，因此整份轨迹内
// 互不相同）。**不**使用时间戳：19 位数字会命中缓存策略的银行卡号规则，
// 让新请求全部走 BYPASS——那样的"新请求不可缓存"来自规则误判，
// 而不是来自"内容唯一"这一设计。
var newIntentSubjects = []string{
	// 1. 数据库与存储引擎
	"B+ 树索引的页分裂与填充因子", "LSM 树的写放大与压缩策略", "MVCC 的多版本清理与长事务影响",
	"事务隔离级别的异常现象", "主从复制的延迟与半同步写入", "分库分表后的跨片查询",
	"连接池的排队与超时", "死锁检测与回滚代价", "查询计划的统计信息偏差",
	"冷热数据分层与归档", "备份与时间点恢复", "只读副本的读一致性",
	"唯一索引冲突后的重试", "大表在线 DDL", "表空间与磁盘水位", "慢查询日志的采样口径",
	// 2. 缓存与内存系统
	"Redis 持久化的 RDB 与 AOF 取舍", "热点键的本地缓存与一致性", "缓存穿透与空值占位",
	"缓存雪崩与过期时间抖动", "布隆过滤器的误判率", "LRU 与 LFU 的淘汰行为",
	"内存碎片与分配器行为", "大 key 的拆分与迁移", "多级缓存的回写顺序",
	"缓存键的规范化与版本前缀", "集群模式下的槽位迁移", "客户端缓存的失效广播",
	"批量读取的管道化", "缓存预热与冷启动", "缓存与数据库的双写一致",
	"过期删除策略对延迟的影响",
	// 3. 网络与协议
	"TCP 拥塞控制与慢启动", "HTTP/2 多路复用与队头阻塞", "HTTP/3 的 QUIC 握手",
	"长连接保活与半开连接", "反向代理的健康检查", "TLS 会话复用与证书轮换",
	"DNS 解析缓存与 TTL", "服务网格的 sidecar 开销", "流量镜像与灰度分流",
	"请求重试的幂等前提", "超时预算的级联", "分块传输与背压",
	"负载均衡的会话保持", "网络抖动下的重传", "出网带宽的争抢", "gRPC 的流控窗口",
	// 4. 容器与编排
	"Kubernetes 调度器的打分插件", "Pod 的 QoS 与驱逐顺序", "就绪探针与滚动发布",
	"HPA 的扩容滞后", "资源限额与 CPU 节流", "节点亲和与反亲和",
	"服务发现的端点收敛", "ConfigMap 热更新的生效时机", "Init 容器的阻塞风险",
	"镜像分层与拉取耗时", "多租户命名空间的隔离", "集群证书轮换",
	"Pod 中断预算与节点维护", "StatefulSet 的有序伸缩", "Sidecar 注入的启动顺序",
	"容器日志的落盘与轮转",
	// 5. 消息与流处理
	"Kafka 分区再平衡", "消费者位点的提交语义", "消息幂等与去重表",
	"死信队列与重试退避", "顺序消息的分区键选择", "事务消息与本地消息表",
	"积压时的消费速率控制", "副本同步与最小同步副本", "事件时间与水位线",
	"窗口聚合的迟到数据", "流批一体的状态存储", "消息压缩与批量发送",
	"广播消费与集群消费", "主题分区数的调整代价", "端到端精确一次的边界",
	"消息轨迹与排查手段",
	// 6. 可观测性
	"指标基数爆炸与标签裁剪", "直方图分桶与分位数误差", "采样率与尾延迟观测",
	"日志采集的背压", "链路追踪的上下文传播", "告警阈值与抖动抑制",
	"仪表盘口径不一致", "探针指标与业务指标的区分", "时序库的降采样与保留期",
	"结构化日志的字段规范", "追踪采样的偏差", "指标与日志的对账",
	"异常检测的误报", "变更与故障的时间线对齐", "多集群可观测性聚合",
	"采样率与观测成本的平衡",
	// 7. 安全与鉴权
	"API Key 的轮换与吊销", "JWT 的过期与刷新", "OAuth 授权码流程的防护",
	"mTLS 的双向校验", "最小权限与角色爆炸", "审计日志的完整性",
	"敏感字段的脱敏", "依赖组件的漏洞修复", "请求签名的重放防护",
	"限流与暴力破解防护", "多租户数据隔离", "密钥托管与轮转周期",
	"越权访问的检测", "供应链与镜像签名", "输入校验与注入风险", "合规要求的日志留存",
	// 8. 构建与交付
	"增量构建的缓存失效", "多阶段镜像的层复用", "依赖版本锁定与漂移",
	"制品仓库的保留策略", "灰度发布与回滚窗口", "特性开关的清理",
	"数据库变更与应用发布顺序", "蓝绿环境的流量切换", "构建产物的可复现性",
	"流水线的并行度", "环境配置的漂移", "发布前的冒烟与回归",
	"版本号与兼容性约定", "回滚时的数据迁移", "变更审批与自动化边界", "发布窗口与冻结期",
	// 9. 推理服务与模型
	"批处理与连续批处理的取舍", "KV 缓存的显存占用", "首 Token 延迟与预填充",
	"量化精度与推理质量", "张量并行的通信开销", "请求排队与公平性",
	"前缀复用的命中条件", "投机解码的收益", "上下文长度与显存水位",
	"多模型共卡的隔离", "输出长度截断的处理", "流式输出的分块策略",
	"推理服务的弹性伸缩", "显存碎片与重启策略", "提示词模板的版本管理",
	"评测集与线上分布的偏移",
	// 10. 数据平台
	"离线数仓的分区裁剪", "数据血缘与影响分析", "小文件合并",
	"数据倾斜的处理", "指标口径的唯一来源", "数据质量校验规则",
	"增量同步与全量重建", "实时链路的端到端延迟", "列式存储的谓词下推",
	"数据脱敏与权限", "任务依赖与调度重试", "数据保留与归档成本",
	"变更数据捕获", "维度建模的缓慢变化维", "数据回填与幂等", "报表口径的版本化",
	// 11. 前端与端侧
	"首屏渲染的阻塞资源", "打包体积与按需加载", "客户端缓存策略",
	"长列表的虚拟滚动", "离线可用与数据同步", "埋点与隐私合规",
	"弱网下的重试", "版本灰度的兼容", "手势与交互延迟",
	"内存泄漏与长会话", "冷启动耗时", "图片与字体的加载",
	"多端一致性", "端侧日志上报", "崩溃率与符号化", "无障碍与可读性",
	// 12. 分布式协调与一致性
	"Raft 选举与脑裂防护", "分布式锁的租约续期", "时钟漂移与逻辑时钟",
	"幂等与恰好一次", "两阶段提交的阻塞", "一致性哈希的再平衡",
	"Quorum 读写的取舍", "因果一致性的实现", "版本向量与冲突合并",
	"全局唯一 ID 的生成", "分布式事务的补偿", "会话一致性与粘性",
	"领导者租约与失效转移", "跨机房复制的延迟", "成员变更的安全边界", "状态机的日志压缩",
	// 13. 容量与成本治理
	"容量水位与扩容阈值", "混部与资源超卖", "峰值与均值的口径选择",
	"单位成本的口径", "闲置资源回收", "存储生命周期策略",
	"弹性伸缩的冷启动", "预留与按量的取舍", "带宽成本与回源",
	"数据库实例规格选择", "冷备与热备的成本", "压测与容量模型",
	"多可用区的冗余度", "成本分摊与归因", "资源配额的管理", "闲置环境的回收",
	// 14. 故障与稳定性工程
	"熔断与半开状态", "降级预案与开关", "单点故障的识别",
	"级联失败的切断", "重试风暴的抑制", "故障演练的爆炸半径",
	"事后复盘的行动项", "变更与故障的相关性", "依赖超时的传导",
	"队列积压的自愈", "数据修复的操作顺序", "应急预案的可执行性",
	"值班与升级路径", "服务等级目标的定义", "错误预算的消耗", "恢复演练的覆盖率",
	// 15. 测试与质量
	"单元测试的边界覆盖", "契约测试与版本兼容", "集成测试的环境一致性",
	"压测数据的真实性", "缺陷定位的二分法", "测试用例的稳定性",
	"覆盖率与有效断言", "影子流量回放", "混沌实验的爆炸半径",
	"回归集的分层与耗时", "测试环境的缓存污染", "数据构造与脱敏",
	"断言的容差设计", "性能基线的可比性", "缺陷复现的最小化", "质量门禁的阈值",
	// 16. 网关与流量治理
	"路由规则匹配的优先级", "上游连接池的参数", "请求改写与透传边界",
	"流量染色的传播", "配额与限流维度", "灰度标签的路由",
	"协议转换的字段映射", "大请求体的处理", "流式响应的断连",
	"网关自身的可观测性", "缓存与路由的协同", "多集群容灾切换",
	"客户端超时与服务端超时", "请求排队与优先级", "幂等键的透传", "网关版本升级的兼容",
}

// newIntentTasks 是 12 种**不同**的分析任务。它们决定"这条请求要什么"，
// 与主题交叉后，每个组合都是一个独立的意图（答案不同）。
var newIntentTasks = []string{
	"请分析「%s」的主要风险，并给出优先处理顺序。",
	"请给出「%s」的排查步骤，说明每一步要看什么证据。",
	"请对比「%s」的两种常见做法，说明各自的代价。",
	"请为「%s」设计一套压测方案，列出关键指标与通过标准。",
	"请估算「%s」在中等规模下的容量需求，说明假设与误差来源。",
	"请说明「%s」的失效模式，以及每种失效模式下的降级策略。",
	"请为「%s」设计监控指标与告警阈值，并说明阈值依据。",
	"请给出「%s」的迁移步骤与回滚预案。",
	"请分析「%s」的成本结构，指出最值得优化的三个方向。",
	"请解释「%s」的一致性边界，并举一个反例。",
	"请说明「%s」的权限与合规要求，给出最小权限方案。",
	"请给出「%s」的验收清单，并说明哪些项必须有实测数据。",
}

// newIntentSpace 是新请求可用的（主题 × 任务）意图总数。
func newIntentSpace() int { return len(newIntentSubjects) * len(newIntentTasks) }

// pickDistinctNew 按序号 n 取一个新请求意图。
//
// 抽取顺序：主题先慢轮转（每 256 条换一个分析任务），因此
//   - 连续两条新请求的主题一定不同；
//   - 同一个（主题, 任务）组合要过 len(subjects)×len(tasks) 条之后才会重复，
//     在这之前每一条的**语义意图都是新的**。
func pickDistinctNew(n int) promptPick {
	s, t := newIntentLayout(n)
	return promptPick{
		Kind:             "new",
		Prompt:           fmt.Sprintf(newIntentTasks[t], newIntentSubjects[s]),
		IntentID:         fmt.Sprintf("ni-%03d-%02d", s+1, t+1),
		ExpectedL3Hit:    false,
		ExpectedAnswerID: fmt.Sprintf("ans-ni-%03d-%02d", s+1, t+1),
		RewriteKind:      rewriteKindDist,
		Mutation:         "topic",
	}
}

// newIntentLayout 把序号 n 映射成（主题下标, 任务下标）。
//
// 顺序一旦确定就不能改：轨迹的可复现性依赖它（同一序号永远给同一个意图）。
func newIntentLayout(n int) (subject, task int) {
	s := len(newIntentSubjects)
	t := len(newIntentTasks)
	if s == 0 || t == 0 {
		return 0, 0
	}
	return n % s, (n / s) % t
}

// buildDataset 构造固定的重复请求集合。
//
// 集合内容在进程内固定（由索引派生），因此同一份代码每次运行
// 产生的数据集完全一致——这是"结论可复现"的前提。
func buildDataset(cfg Config) []string {
	out := make([]string, 0, cfg.DatasetSize)
	for i := 0; i < cfg.DatasetSize; i++ {
		out = append(out, anchorPrompt(i))
	}
	semanticSeq = make([]atomic.Int64, len(out))
	negativeSeq = make([]atomic.Int64, len(out))
	newIntentSeq.Store(0)
	negativeSetSeq.Store(0)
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

const maxHTTPConnectionsPerHost = 4096

// newHTTPClient 创建压测用的 HTTP 客户端。
//
// Client.Timeout 保持为 0；每个逻辑请求由有限 context deadline 保护。
// 连接建立另有 5s 期限，重定向被禁用。
func newHTTPClient(dialConcurrency ...int) *http.Client {
	capacity := defaultDialConcurrency
	if len(dialConcurrency) > 0 && dialConcurrency[0] > 0 {
		capacity = dialConcurrency[0]
	}
	return &http.Client{
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
		Transport: &http.Transport{
			DialContext: limitConcurrentDials(protocolDialContext, capacity),
			// One gateway host. Concurrency is the number of in-flight
			// connections; an idle cap below that closes the extras and
			// their TIME_WAIT entries share the ephemeral port range with
			// the gateway's own upstream dials.
			MaxIdleConns:        8192,
			MaxIdleConnsPerHost: 4096,
			// Also bound pending dials: Windows socket close can block, so
			// an unlimited dial fanout can exhaust OS threads.
			MaxConnsPerHost: maxHTTPConnectionsPerHost,
			IdleConnTimeout: 90 * time.Second,
			// 关闭压缩：避免解压开销混入延迟测量。
			DisableCompression: true,
		},
	}
}

func newProtocolHTTPClient(cfg Config) *http.Client {
	client := newHTTPClient(cfg.DialConcurrency)
	if cfg.HTTP2 {
		protocols := new(http.Protocols)
		protocols.SetHTTP2(true)
		protocols.SetUnencryptedHTTP2(true)
		client.Transport.(*http.Transport).Protocols = protocols
		if cfg.HTTP2Shards > 1 {
			client.Transport = newShardedTransport(client.Transport.(*http.Transport), cfg.HTTP2Shards)
		}
	}
	return client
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
	// LengthTier 是这条请求所属的输出长度档位（空 = 未启用混合长度）。
	LengthTier string
	// CacheCtl 是 Cache-Control 请求头，用于显式要求绕过缓存（BYPASS 对照）。
	CacheCtl string
	// ScheduledAt / DispatchLag 记录"计划派发时刻"与迟到量。
	ScheduledAt time.Time
	DispatchLag float64
	// WorkerIndex is the 1-based shard worker in closed-loop sharded replay;
	// zero means the shared FIFO scheduler was used.
	WorkerIndex int
	// Pick 是这条请求的正确性标记（意图 / 期望命中 / 期望答案 / 改写形态）。
	Pick promptPick
}

// doRequest 执行一次请求并测量指标（由当前负载模式推导请求参数）。
//
// tierName / maxTokens 由调用方按全局请求序号从档位表取出（见 Config.requestLength）：
// 未启用混合长度时这是 ("", cfg.MaxTokens)，与历史行为一致。
func doRequest(
	ctx context.Context,
	client *http.Client,
	cfg Config,
	systemPrompt string,
	pick promptPick,
	kind string,
	idx int,
	tierName string,
	maxTokens int,
	warmup bool,
) Sample {
	return doRequestWith(ctx, client, cfg, reqSpec{
		Index:      idx,
		Kind:       kind,
		System:     systemPrompt,
		Prompt:     pick.Prompt,
		MaxTokens:  maxTokens,
		LengthTier: tierName,
		Stream:     cfg.Stream,
		Pick:       pick,
		Warmup:     warmup,
	})
}

// doRequestWith 执行一次请求并测量指标。
func doRequestWith(
	ctx context.Context,
	client *http.Client,
	cfg Config,
	spec reqSpec,
) (s Sample) {
	s = Sample{
		Index:         spec.Index,
		TraceIndex:    spec.TraceIndex,
		Warmup:        spec.Warmup,
		Kind:          spec.Kind,
		StartedAt:     time.Now(),
		DispatchLagMS: spec.DispatchLag,
		LengthTier:    spec.LengthTier,
		MaxTokens:     spec.MaxTokens,
		WorkerIndex:   spec.WorkerIndex,

		IntentID:         spec.Pick.IntentID,
		ExpectedL3Hit:    spec.Pick.ExpectedL3Hit,
		ExpectedAnswerID: spec.Pick.ExpectedAnswerID,
		RewriteKind:      spec.Pick.RewriteKind,
		Mutation:         spec.Pick.Mutation,
		ChangedSlots:     spec.Pick.ChangedSlots,
	}
	// 实时诊断上下文：默认关闭时为 nil，热路径上只有一次 nil 判断。
	if cfg.DiagSink != nil {
		s.diag = newDiagRequest(cfg.DiagSink, cfg.RunID, spec.Index, spec.TraceIndex, spec.Warmup)
		defer s.diag.finish()
	}

	start := s.StartedAt
	s.tokenObserver = newTokenObserver(cfg.TokenObservationProfile)
	s.ScheduledAt = spec.ScheduledAt
	if !spec.ScheduledAt.IsZero() {
		s.DispatchLagNS = start.Sub(spec.ScheduledAt).Nanoseconds()
		s.DispatchLagMS = durationMS(start.Sub(spec.ScheduledAt))
	}
	s.TargetURL = selectTarget(cfg, spec.TraceIndex, spec.Warmup)
	s.RunID = cfg.RunID
	parentCtx := ctx
	ctx, cancel := context.WithTimeout(ctx, effectiveRequestTimeout(cfg))
	defer cancel()
	var capture *responseCapture
	defer func() {
		original := s.Error
		finishRequestAudit(&s, parentCtx, ctx, spec.Stream)
		if cfg.Control != nil && original != "" && s.TransportErrorClass != "context_cancelled" {
			s.Error = original
		}
		s.TokenObservation = s.tokenObserver.finish(s, spec.Stream)
		if capture != nil {
			cfg.ResponseEvidence.capture(capture, &s)
			if cfg.ResponseEvidence.failure() != nil && cfg.Control != nil {
				cfg.Control.controlFailure("response_evidence_capture_failed")
			}
		}
		if cfg.PresentationSink.failure() != nil && cfg.Control != nil {
			cfg.Control.controlFailure("presentation_write_failed")
		}
	}()
	s.presentation = cfg.PresentationSink
	s.RequestState = "started"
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
	if cfg.TokenObservationProfile == verifiedTokenProfile {
		payload["logprobs"] = true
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

	req, err := http.NewRequestWithContext(ctx, http.MethodPost,
		s.TargetURL+"/v1/chat/completions", bytes.NewReader(body))
	if err != nil {
		s.Error = err.Error()
		return s
	}
	req.Header.Set("Content-Type", "application/json")
	// Observability-only trace identity. The gateway records this value in its
	// access log; it is not part of the request body or router scoring inputs.
	req.Header.Set("X-Trace-Index", strconv.Itoa(spec.TraceIndex))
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

	if cfg.RunID != "" {
		req.Header.Set("X-Loadgen-Run-Id", cfg.RunID)
	}
	req = attachConnectionTrace(req, &s)
	if cfg.Control != nil && ctx.Err() != nil {
		return s
	}
	s.ClientAttempts = 1
	ready := time.Now()
	if cfg.Control != nil {
		s.HTTPStartedAt = ready.UTC()
	}
	s.PrepNS = ready.Sub(start).Nanoseconds()
	req.Header.Set("X-Client-Ready-Unix-Nano", strconv.FormatInt(ready.UnixNano(), 10))
	if cfg.ResponseEvidence != nil {
		capture = newResponseCapture(req, body, cfg.ResponseEvidence.effectiveRequestLimit())
	}
	if err := cfg.LifecycleSink.event("http_start", s, ready); err != nil {
		s.ClientAttempts = 0
		s.HTTPStartedAt = time.Time{}
		s.Error = "HTTP lifecycle observation failed before send"
		if cfg.Control != nil {
			cfg.Control.controlFailure("lifecycle_write_failed")
		}
		return s
	}
	resp, err := client.Do(req)
	if resp != nil {
		if capture != nil {
			capture.status = resp.StatusCode
			capture.responseHeaders = evidenceHeaders(resp.Header, true)
			capture.uncompressed = resp.Uncompressed
		}
		s.ResponseHeadersAvailableNS = time.Since(start).Nanoseconds()
		s.ResponseHeadersAvailableObserved = true
	}
	if err != nil {
		if cfg.Control != nil {
			s.TransportError = err.Error()
			s.TransportErrorClass = transportClass(err)
		}
		s.TotalElapsedNS = time.Since(start).Nanoseconds()
		s.TotalMS = durationMS(time.Duration(s.TotalElapsedNS))
		s.TTFTMS = s.TotalMS
		if parentCtx.Err() != nil {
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
			// 实时登记具体传输错误：外部触发器据此判断是否在异常窗口内
			// 启动短时 runtime trace。
			//
			// 只有**真正的传输失败**才登记：parentCtx 已结束说明是 drain 宽限
			// 到期后的在途截断（CSV 记为 in_flight），不是传输故障。
			s.diag.transportError(s.Error, s.TotalElapsedNS)
		}
		return s
	}
	defer func() {
		if err := resp.Body.Close(); err != nil && capture != nil {
			capture.closeError = err.Error()
		}
	}()

	s.StatusCode = resp.StatusCode
	s.RequestID = resp.Header.Get("X-Request-Id")
	s.BackendID = resp.Header.Get("X-Backend-Id")
	s.CacheState = resp.Header.Get("X-Cache-Status")
	s.CacheOutcome = resp.Header.Get("X-Cache-Outcome")
	if s.CacheOutcome == "" {
		s.CacheOutcome = map[string]string{"HIT": "STORED_HIT", "MERGED": "MERGE_WAITER", "MISS": "MISS"}[s.CacheState]
	}
	s.CacheJoinEnterUnixNS = parseOptionalInt64(resp.Header.Get("X-Cache-Join-Enter-Unix-Ns"))
	s.CacheJoinWakeUnixNS = parseOptionalInt64(resp.Header.Get("X-Cache-Join-Wake-Unix-Ns"))
	s.CacheLeaderCompleteUnixNS = parseOptionalInt64(resp.Header.Get("X-Cache-Leader-Complete-Unix-Ns"))
	// X-Cache-Layer 是 L3 语义缓存验收的判定头（"命中了哪一层"）。
	// 缺头表示这次请求没有走缓存（直连后端或 MISS）。
	s.CacheLayer = resp.Header.Get("X-Cache-Layer")

	var responseBody io.Reader = resp.Body
	if capture != nil {
		responseBody = io.TeeReader(resp.Body, capture)
	}
	if spec.Stream {
		measureStream(responseBody, &s, start)
	} else {
		measureWhole(responseBody, &s, start)
	}
	return s
}

// measureStream 逐行读取 SSE，分别记录首数据帧与首个可见正文时刻。
func measureStream(r io.Reader, s *Sample, start time.Time) {
	measureStreamWithClock(r, s, start, time.Now)
}

var streamReaderPool = sync.Pool{New: func() any { return bufio.NewReaderSize(nil, 64<<10) }}

func measureStreamWithClock(r io.Reader, s *Sample, start time.Time, now func() time.Time) {
	reader := streamReaderPool.Get().(*bufio.Reader)
	reader.Reset(r)
	defer func() {
		reader.Reset(nil)
		streamReaderPool.Put(reader)
	}()
	var (
		firstFrameAt   time.Time
		firstContentAt time.Time
		lastContentAt  time.Time
		completion     int
		prompt         int
		mockDecodeMS   float64
		mockWorkUnits  int
		doneCount      int
		doneDelimited  bool
		dataAfterDone  bool
		readErr        error
		invalidJSON    bool
		// fp 累积**助手回答内容**（`choices[].delta.content`）的散列，
		// 用于事后核对"命中的是不是同一份答案"。只存散列不存正文
		// （日志与产物都必须脱敏，铁律 8）。
		//
		// 为什么散列内容而不是原始载荷：实测 Mock 的 SSE 信封里带一个
		// **每次请求都不同**的 `id`（`chatcmpl-mock-mock-a-…`），
		// 于是"同一份答案"的原始字节永远不同——第一版按载荷散列，
		// 结果 88 条命中没有一条能与生成行对上，那一列等于废掉。
		fp        = sha256.New()
		contentSz int
	)

	for {
		line, err := reader.ReadBytes('\n')
		if len(line) > 0 {
			trimmed := bytes.TrimSpace(line)
			if len(trimmed) == 0 && doneCount > 0 {
				doneDelimited = true
			}
			if bytes.HasPrefix(trimmed, []byte("data: ")) {
				payload := bytes.TrimPrefix(trimmed, []byte("data: "))
				presentationAt := time.Time{}
				if doneCount > 0 && !bytes.Equal(payload, []byte("[DONE]")) {
					dataAfterDone = true
				}
				if bytes.Equal(payload, []byte("[DONE]")) {
					doneCount++
				} else {
					frameAt := now()
					presentationAt = frameAt
					if !json.Valid(payload) {
						invalidJSON = true
					}
					if firstFrameAt.IsZero() {
						firstFrameAt = frameAt
					}
					// Record the event's receive time before parsing. A role-only,
					// finish, or usage-only frame is not visible generated content.
					visibleBytes := hashStreamContent(fp, payload)
					if visibleBytes > 0 {
						if firstContentAt.IsZero() {
							firstContentAt = frameAt
						}
						lastContentAt = frameAt
						contentSz += visibleBytes
					}
				}
				observeUsage(payload, s)
				s.tokenObserver.observe(payload)
				if p, c, ok := extractUsage(payload); ok {
					prompt, completion = p, c
				}
				if wall, units, ok := extractMockDiagnostic(payload); ok {
					mockDecodeMS, mockWorkUnits = wall, units
				}
				if s.presentation != nil {
					if presentationAt.IsZero() {
						presentationAt = now()
					}
					s.presentation.frame(s, payload, presentationAt)
				}
				// 解析与散列都放在**所有时间戳之后**：它们只占几十微秒，
				// 放在计时之前会让首 Token 时刻里混进这段开销。
				// 首可见事件和答案指纹共用同一个非空正文判定，
				// 避免缓存回放出现“指纹有正文、TTFT 却缺失”。
			}
		}
		if err != nil {
			if err != io.EOF {
				readErr = err
			}
			break
		}
	}

	s.FirstFrameObserved = !firstFrameAt.IsZero()
	s.FirstContentObserved = !firstContentAt.IsZero()
	if s.FirstFrameObserved {
		s.FirstFrameElapsedNS = firstFrameAt.Sub(start).Nanoseconds()
	}
	if s.FirstContentObserved {
		s.FirstContentElapsedNS = firstContentAt.Sub(start).Nanoseconds()
		s.LastContentElapsedNS = lastContentAt.Sub(start).Nanoseconds()
	}
	s.ResponseComplete = readErr == nil && !invalidJSON && doneCount == 1 && doneDelimited && !dataAfterDone
	end := now()
	s.TotalElapsedNS = end.Sub(start).Nanoseconds()
	s.TotalMS = durationMS(end.Sub(start))
	if !firstFrameAt.IsZero() {
		s.TTFTMS = durationMS(firstFrameAt.Sub(start))
	} else {
		s.TTFTMS = s.TotalMS
	}
	if !firstContentAt.IsZero() {
		visibleElapsed := firstContentAt.Sub(start)
		if visibleElapsed <= 0 {
			s.FirstVisibleTTFTMS = s.TotalMS
			s.FirstVisibleTTFTUpperBound = s.TotalMS > 0
		} else {
			s.FirstVisibleTTFTMS = durationMS(visibleElapsed)
		}
	}

	s.PromptTokens = prompt
	s.CompletionTokens = completion
	if doneCount == 1 && doneDelimited && !dataAfterDone && mockDecodeMS > 0 && mockWorkUnits > 0 && completion == mockWorkUnits {
		s.MockDecodeTPOTMS = mockDecodeMS / float64(mockWorkUnits)
		s.MockDecodeDiagnostic = true
	}
	if contentSz > 0 {
		s.AnswerFingerprint = shortFingerprint(fp)
	}

	// TPOT = (last visible content frame − first visible content frame) /
	// (usage.completion_tokens − 1). Role, finish, and usage-only frames do not
	// move the content-generation endpoint.
	//
	// 只有在拿到 usage 时才计算。拿不到 usage 就用分片数近似是不行的：
	// 分片边界取决于引擎的分块策略，用它算出的 TPOT 跨引擎不可比。
	if completion > 1 && !firstContentAt.IsZero() && !lastContentAt.IsZero() {
		genMS := durationMS(lastContentAt.Sub(firstContentAt))
		if genMS > 0 {
			s.TPOTMS = genMS / float64(completion-1)
		}
	}

	if s.StatusCode != 200 {
		s.Error = "HTTP " + strconv.Itoa(s.StatusCode)
	} else if doneCount == 0 {
		// 缺 [DONE] 说明流被截断，数据不可用。
		s.Error = "流未正常结束（缺少 [DONE]）"
	} else if doneCount != 1 {
		s.Error = "SSE 终止标记数量错误"
	} else if dataAfterDone {
		s.Error = "SSE 终止标记后仍有数据事件"
	} else if !doneDelimited {
		s.Error = "SSE 终止事件缺少空行分隔符"
	}
	if readErr != nil {
		s.TransportError = readErr.Error()
		s.TransportErrorClass = transportClass(readErr)
		s.Error = readErr.Error()
	}
	if invalidJSON {
		s.Error = "invalid JSON SSE event"
	}

}

// extractMockDiagnostic reads only the independent mock_decode_v1 contract.
// Invalid, incomplete, or mismatched diagnostics remain missing observations.
func extractMockDiagnostic(payload []byte) (float64, int, bool) {
	var event struct {
		Diagnostic struct {
			Contract           string  `json:"contract"`
			GenerationComplete bool    `json:"generation_complete"`
			DecodeWallMS       float64 `json:"decode_wall_ms"`
			OutputWorkUnits    int     `json:"output_work_units"`
			OutputWorkUnit     string  `json:"output_work_unit"`
		} `json:"mock_diagnostic"`
	}
	if json.Unmarshal(payload, &event) != nil {
		return 0, 0, false
	}
	d := event.Diagnostic
	if d.Contract != "mock_decode_v1" || !d.GenerationComplete || d.DecodeWallMS <= 0 || d.OutputWorkUnits <= 0 || d.OutputWorkUnit != "mock_output_work_unit" {
		return 0, 0, false
	}
	return d.DecodeWallMS, d.OutputWorkUnits, true
}

func hasVisibleContent(payload []byte) bool {
	var chunk struct {
		Choices []struct {
			Delta struct {
				Content string `json:"content"`
			} `json:"delta"`
			Message struct {
				Content string `json:"content"`
			} `json:"message"`
		} `json:"choices"`
	}
	if err := json.Unmarshal(payload, &chunk); err != nil {
		return false
	}
	for _, choice := range chunk.Choices {
		if choice.Delta.Content != "" || choice.Message.Content != "" {
			return true
		}
	}
	return false
}

// measureWhole 读取完整响应体。
func measureWhole(r io.Reader, s *Sample, start time.Time) {
	data, err := io.ReadAll(io.LimitReader(r, (32<<20)+1))
	end := time.Now()
	s.TotalElapsedNS = end.Sub(start).Nanoseconds()
	s.TotalMS = durationMS(end.Sub(start))
	// 非流式拿不到真实首 Token 时刻，用总耗时作为上界。
	// 这个口径与网关内部的记录保持一致，保证可比。
	s.TTFTMS = s.TotalMS

	if err != nil {
		s.TransportError = err.Error()
		s.TransportErrorClass = transportClass(err)
		s.Error = err.Error()
		return
	}
	if len(data) > 32<<20 {
		s.Error = "response exceeds 32 MiB"
		return
	}
	if !json.Valid(data) {
		s.Error = "invalid JSON response"
		return
	}
	s.ResponseComplete = true
	observeUsage(data, s)
	// 非流式路径的指纹同样是**助手正文**的散列（流式是逐片 delta.content 拼接）。
	// 两条路径各自内部可比：同一份答案必然给出同一个指纹。
	s.AnswerFingerprint = contentFingerprint(data)
	if s.AnswerFingerprint != "" {
		s.FirstContentObserved = true
		s.FirstContentElapsedNS = end.Sub(start).Nanoseconds()
		// Non-streaming APIs reveal the body only after completion; this is the
		// first client-visible instant available to this measurement.
		s.FirstVisibleTTFTMS = s.TotalMS
	}
	if p, c, ok := extractUsage(data); ok {
		s.PromptTokens = p
		s.CompletionTokens = c
	}
	if wall, units, ok := extractMockDiagnostic(data); ok && units == s.CompletionTokens {
		s.MockDecodeTPOTMS = wall / float64(units)
		s.MockDecodeDiagnostic = true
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
	var doc struct {
		Usage *struct {
			PromptTokens     *int `json:"prompt_tokens"`
			CompletionTokens *int `json:"completion_tokens"`
		} `json:"usage"`
	}
	if json.Unmarshal(data, &doc) != nil || doc.Usage == nil || doc.Usage.PromptTokens == nil || doc.Usage.CompletionTokens == nil {
		return 0, 0, false
	}
	p, c := *doc.Usage.PromptTokens, *doc.Usage.CompletionTokens
	if p < 0 || c < 0 {
		return 0, 0, false
	}
	return p, c, true
}

// hashStreamContent 把一条 SSE 载荷里的助手正文写进散列器，返回写入的字节数。
//
// 只认流式分片里的 `choices[].delta.content`；首个只带 role 的 chunk、
// 以及末尾只带 usage 的 chunk 都不贡献内容（返回 0）。
// 解析失败按"没有内容"处理，绝不猜。
func hashStreamContent(h hash.Hash, payload []byte) int {
	if h == nil || !bytes.Contains(payload, []byte(`"delta"`)) {
		return 0
	}
	var chunk struct {
		Choices []struct {
			Delta struct {
				Content string `json:"content"`
			} `json:"delta"`
		} `json:"choices"`
	}
	if err := json.Unmarshal(payload, &chunk); err != nil {
		return 0
	}
	n := 0
	for _, c := range chunk.Choices {
		if c.Delta.Content == "" {
			continue
		}
		_, _ = h.Write([]byte(c.Delta.Content))
		n += len(c.Delta.Content)
	}
	return n
}

// contentFingerprint 从非流式响应体里取助手正文并算指纹。
func contentFingerprint(body []byte) string {
	var doc struct {
		Choices []struct {
			Message struct {
				Content string `json:"content"`
			} `json:"message"`
		} `json:"choices"`
	}
	if err := json.Unmarshal(body, &doc); err != nil {
		return ""
	}
	h := sha256.New()
	n := 0
	for _, c := range doc.Choices {
		if c.Message.Content == "" {
			continue
		}
		_, _ = h.Write([]byte(c.Message.Content))
		n += len(c.Message.Content)
	}
	if n == 0 {
		return ""
	}
	return shortFingerprint(h)
}

func msSince(t time.Time) float64 {
	return durationMS(time.Since(t))
}

func durationMS(d time.Duration) float64 {
	return float64(d.Nanoseconds()) / 1_000_000.0
}

// shortFingerprint 把散列器的当前状态压成 16 位十六进制字符串。
//
// 取前 8 字节（64 bit）足够区分"同一份答案"与"别人的答案"，
// 又比完整 256 bit 短一半，CSV 里好读。取不到内容时返回空串——
// 空串必须与"指纹不同"区分开：前者是没有响应体，后者是答案不一致。
func shortFingerprint(h hash.Hash) string {
	if h == nil {
		return ""
	}
	sum := h.Sum(nil)
	if len(sum) == 0 {
		return ""
	}
	n := 8
	if len(sum) < n {
		n = len(sum)
	}
	return hex.EncodeToString(sum[:n])
}

// computeSemantics 按逐请求标记算出语义缓存的正确性四象限。
//
// 为什么把它放在 loadgen 里而不是留给分析脚本：
//
//	判定需要的两样东西——`expected_l3_hit`（期望）与 `X-Cache-Layer`（实测）
//	——只有压测器在请求现场同时拿得到。放在这里算，报告里的每个数字
//	仍然可以由 CSV 逐行复算（同样的判据，同样的列）。
//
// 指纹一致性怎么判（重要，避免过度声称）：
//
//	一条命中行返回的答案，若其指纹出现在**该意图真实生成过**的响应集合里，
//	就认为答案一致；若不在，它必然来自别的意图 —— 那是「命中后答案不一致」。
//	该意图一次真实响应都没有（例如首条就命中）时记"无法核对"，
//	不硬判成不一致。
func computeSemantics(samples []Sample) SemanticStat {
	st := SemanticStat{ByRewriteKind: map[string]KindStat{}}

	// 按轨迹序（非轨迹模式退化为样本序号）还原真实发生顺序：
	// "哪一条先生成了答案"只在这个顺序下才有意义。
	ordered := make([]Sample, len(samples))
	copy(ordered, samples)
	sort.SliceStable(ordered, func(a, b int) bool {
		if ordered[a].TraceIndex != ordered[b].TraceIndex {
			return ordered[a].TraceIndex < ordered[b].TraceIndex
		}
		return ordered[a].Index < ordered[b].Index
	})

	// own 收集每个意图"真实生成"（非命中）过的响应指纹。
	//
	// ⚠️ 这里**必须包含预热段**：预热段才是把每条锚点的答案灌进缓存的那一段，
	// 计量段的命中回放的往往正是预热段存下的那份答案。只统计计量段会把
	// "命中返回了预热段的答案"误判成"答案不一致"——实测踩过这个坑：
	// 第一版把预热段排除在外，88 条 L3 命中里 64 条被错报为不一致。
	own := map[string]map[string]struct{}{}
	for _, s := range ordered {
		if s.AnswerFingerprint == "" || cacheHit(s) || s.InFlight || s.Error != "" {
			continue
		}
		if s.IntentID == "" {
			continue
		}
		set := own[s.IntentID]
		if set == nil {
			set = map[string]struct{}{}
			own[s.IntentID] = set
		}
		set[s.AnswerFingerprint] = struct{}{}
	}

	// ownerOf：指纹 -> 它可能是哪些意图的答案（用于归因"命中返回了谁的答案"）。
	ownerOf := map[string]map[string]struct{}{}
	for intent, set := range own {
		for fp := range set {
			owners := ownerOf[fp]
			if owners == nil {
				owners = map[string]struct{}{}
				ownerOf[fp] = owners
			}
			owners[intent] = struct{}{}
		}
	}

	for _, s := range ordered {
		if !sampleCounts(s) {
			continue
		}
		if s.AnswerFingerprint != "" {
			st.FingerprintRows++
		}
		ks := st.ByRewriteKind[s.RewriteKind]
		ks.Rows++

		hit := cacheHit(s)
		switch {
		case s.CacheLayer == "L1":
			ks.L1Hits++
		case s.CacheLayer == "L2":
			ks.L2Hits++
		case s.CacheLayer == "L3":
			ks.L3Hits++
		case hit:
			ks.OtherHits++
		default:
			ks.NoCacheHit++
		}
		st.ByRewriteKind[s.RewriteKind] = ks

		if s.ExpectedL3Hit {
			st.ExpectedTrueRows++
			if !hit {
				st.ExpectedTrueNoCache++
			}
		}
		if s.RewriteKind == rewriteKindLight || s.RewriteKind == rewriteKindMedium || s.RewriteKind == rewriteKindHeavy {
			st.RewriteRows++
			if s.CacheLayer == "L3" {
				st.RewriteL3++
			}
		}
		if !s.ExpectedL3Hit && s.CacheLayer == "L3" {
			st.UnexpectedL3++
			switch s.RewriteKind {
			case rewriteKindNeg:
				st.UnexpectedL3Negative++
			case rewriteKindDist:
				st.UnexpectedL3Distinct++
			}
			// 归因：这次命中返回的到底是谁的答案。
			owners := ownerOf[s.AnswerFingerprint]
			_, sameIntent := owners[s.IntentID]
			crossIntent := false
			onAnchor := false
			for o := range owners {
				if o != s.IntentID {
					crossIntent = true
				}
				if strings.HasPrefix(o, "anchor-") {
					onAnchor = true
				}
			}
			if onAnchor {
				st.UnexpectedL3OnAnchorAnswer++
			}
			switch {
			case sameIntent && !crossIntent:
				st.UnexpectedL3SameIntent++
			case crossIntent:
				st.UnexpectedL3CrossIntent++
			default:
				st.UnexpectedL3Unattributed++
			}
		}
		if s.CacheLayer != "L3" {
			continue
		}
		st.L3HitRows++
		if s.AnswerFingerprint == "" {
			st.L3HitUnverifiable++
			continue
		}
		set := own[s.IntentID]
		if len(set) == 0 {
			st.L3HitUnverifiable++
			continue
		}
		if _, ok := set[s.AnswerFingerprint]; ok {
			st.L3HitConsistent++
		} else {
			st.L3HitInconsistent++
		}
	}
	return st
}

// sampleCounts 判断一条样本是否进入统计（与 summarize 的口径一致）。
func sampleCounts(s Sample) bool {
	return !s.Warmup && !s.InFlight && s.Error == ""
}

// measuredDispatchRate uses client-local request start times from the measured
// segment. Planned trace rate is not evidence that the client actually kept up.
func measuredDispatchRate(samples []Sample) float64 {
	var first, last time.Time
	count := 0
	for _, sample := range samples {
		if sample.Warmup || sample.StartedAt.IsZero() {
			continue
		}
		count++
		if first.IsZero() || sample.StartedAt.Before(first) {
			first = sample.StartedAt
		}
		if last.IsZero() || sample.StartedAt.After(last) {
			last = sample.StartedAt
		}
	}
	if count < 2 || !last.After(first) {
		return 0
	}
	return float64(count-1) / last.Sub(first).Seconds()
}

// cacheHit 判断这条样本是否以任意形式命中了缓存。
func cacheHit(s Sample) bool {
	if s.CacheLayer != "" {
		return true
	}
	return s.CacheState == "HIT" || s.CacheState == "MERGED"
}

// summarize 计算汇总统计。
func summarize(cfg Config, samples []Sample, deadline time.Time) *Result {
	res := &Result{
		Protocol:    cfg.Protocol,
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

		RepeatMode:    cfg.RepeatMode,
		NegativeRatio: cfg.NegativeRatio,
		NegativeShare: cfg.NegativeShare,
	}

	var (
		ttfts           []float64
		visibleTTFTs    []float64
		tpots           []float64
		mockDecodeTPOTs []float64
		totals          []float64
		repTTFT         []float64
		newTTFT         []float64
		lags            []float64
		allToken        int
	)
	// 按缓存状态分桶：整体延迟与"未命中延迟"必须能分开报告。
	byCache := map[string]*cacheAcc{}
	cacheOutcomeCounts := map[string]int{}
	missingVisibleContent := 0
	expectedMockDecode := 0
	observedMockDecode := 0
	// 按输出长度档位分桶（未启用 -length-mix 时不会产生任何桶）。
	byLength := map[string]*lengthAcc{}

	for _, s := range samples {
		if cfg.Control != nil && !s.DispatchGranted {
			continue
		}
		if s.Warmup {
			// 预热样本写入 CSV（原始数据要完整、可审计），但不进统计。
			res.WarmupSamples++
			continue
		}
		if s.RequestState == "outside_send_window" {
			res.OutsideSendWindow++
			continue
		}
		outcome := normalizedCacheOutcome(s)
		cacheOutcomeCounts[outcome]++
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
		if s.StatusCode == http.StatusOK && !hasVisibleMeasurement(s) {
			missingVisibleContent++
		}
		if s.FirstVisibleTTFTUpperBound {
			res.FirstVisibleTTFTUpperBoundCount++
		}
		if s.StatusCode == http.StatusOK && hasModelDecode(s) {
			expectedMockDecode++
			if s.MockDecodeDiagnostic {
				observedMockDecode++
			}
		}
		ttfts = append(ttfts, s.TTFTMS)
		if hasVisibleMeasurement(s) {
			visibleTTFTs = append(visibleTTFTs, s.FirstVisibleTTFTMS)
		}
		totals = append(totals, s.TotalMS)
		lags = append(lags, s.DispatchLagMS)
		if s.TPOTMS > 0 && hasModelDecode(s) {
			tpots = append(tpots, s.TPOTMS)
		}
		if s.MockDecodeDiagnostic && s.MockDecodeTPOTMS > 0 && hasModelDecode(s) {
			mockDecodeTPOTs = append(mockDecodeTPOTs, s.MockDecodeTPOTMS)
		}
		allToken += s.PromptTokens + s.CompletionTokens
		if hasModelDecode(s) {
			res.BackendGenerations++
			res.BackendOutputTokens += s.CompletionTokens
		}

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
		if s.MockDecodeDiagnostic && s.MockDecodeTPOTMS > 0 && hasModelDecode(s) {
			acc.tpot = append(acc.tpot, s.MockDecodeTPOTMS)
		}

		// 按长度档位累加实测输出长度与延迟。
		// 只统计**参与统计的样本**（预热/失败/窗口边界未完成都已在上方 continue 掉），
		// 与整体的口径保持同一分母定义。
		if s.LengthTier != "" {
			lacc := byLength[s.LengthTier]
			if lacc == nil {
				lacc = &lengthAcc{}
				byLength[s.LengthTier] = lacc
			}
			lacc.ceiling = s.MaxTokens
			lacc.completion = append(lacc.completion, float64(s.CompletionTokens))
			lacc.ttft = append(lacc.ttft, s.TTFTMS)
			if s.MockDecodeDiagnostic && s.MockDecodeTPOTMS > 0 && hasModelDecode(s) {
				lacc.tpot = append(lacc.tpot, s.MockDecodeTPOTMS)
			}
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
			Count:     len(acc.ttft),
			TPOTCount: len(acc.tpot),
			TTFTMean:  mean(acc.ttft),
			TTFTP50:   percentile(acc.ttft, 50),
			TTFTP95:   percentile(acc.ttft, 95),
			TTFTP99:   percentile(acc.ttft, 99),
			TPOTMean:  mean(acc.tpot),
			TPOTP99:   percentile(acc.tpot, 99),
		}
	}

	res.LagP50 = percentile(lags, 50)
	res.LagP95 = percentile(lags, 95)
	res.LagP99 = percentile(lags, 99)
	res.LagMax = percentile(lags, 100)

	// 按输出长度档位汇总（实测值，用于回答"各档实际输出长度分布"）。
	// 每档的"能不能区分"由**实测** completion_tokens 区间判定，不依赖对后端的假设。
	res.LengthMixSpec = cfg.LengthMixSpec
	res.LengthTierOrder = sortedLengthTierNames(cfg.LengthMix)
	res.ByLengthTier = summarizeLengthTiers(cfg.LengthMix, byLength)
	if cfg.LengthMix != nil {
		res.LengthTiersDistinct, res.LengthTierOverlap = lengthDistinct(cfg.LengthMix, res.ByLengthTier)
	}

	res.Semantic = computeSemantics(samples)
	res.MissingVisibleContent = missingVisibleContent
	res.ExpectedMockDecode = expectedMockDecode
	res.ObservedMockDecode = observedMockDecode
	res.CacheOutcomeCounts = cacheOutcomeCounts

	res.TTFTMean = mean(ttfts)
	res.TTFTP50 = percentile(ttfts, 50)
	res.TTFTP95 = percentile(ttfts, 95)
	res.TTFTP99 = percentile(ttfts, 99)
	res.FirstVisibleTTFTMean = mean(visibleTTFTs)
	res.FirstVisibleTTFTP50 = percentile(visibleTTFTs, 50)
	res.FirstVisibleTTFTP95 = percentile(visibleTTFTs, 95)
	res.FirstVisibleTTFTP99 = percentile(visibleTTFTs, 99)
	res.TotalP99 = percentile(totals, 99)
	// `tpot_ms` is actual Mock decode TPOT; frame-interval estimates remain
	// in their legacy CSV column and cannot satisfy a Mock TPOT observation.
	_ = tpots
	res.TPOTMean = mean(mockDecodeTPOTs)
	res.TPOTCount = len(mockDecodeTPOTs)
	res.TPOTP50 = percentile(mockDecodeTPOTs, 50)
	res.TPOTP99 = percentile(mockDecodeTPOTs, 99)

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
	if cfg.TraceMode {
		// Trace summaries report measured-window throughput. The full process
		// wall time includes warmup and would dilute QPS even though warmup is
		// excluded from Total and latency percentiles.
		measuredRate := measuredDispatchRate(samples)
		res.QPS = measuredRate
		if res.Total > 0 {
			res.TokensPerSec = measuredRate * float64(allToken) / float64(res.Total)
		}
	}

	// 开环模式的有效性校验：实际派发速率是否真的达到了设定值。
	//
	// 这一项必须显式报出来。不报的话，"worker 数不够导致速率被截断"
	// 会伪装成"被测系统很慢"，而且两个面被截断的程度不同，
	// 对照实验的比较前提已经在无声中失效——这是最难察觉的一类测量错误。
	if cfg.TargetRPS > 0 {
		if cfg.TraceMode {
			// 轨迹的计划速率只代表要求 loadgen 做什么；这里改用实际派发
			// 的 client-local start 时刻，预热记录不进入速率分母。
			res.OfferedRate = measuredDispatchRate(samples)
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

// hasModelDecode reports whether this request performed its own backend
// generation. Cache replay and merge waiters have no decode interval, even if
// an old capture or test fixture accidentally carries a positive TPOT value.
func hasModelDecode(s Sample) bool {
	outcome := strings.TrimSpace(s.CacheOutcome)
	if outcome == "" {
		switch s.CacheState {
		case "HIT":
			outcome = "STORED_HIT"
		case "MERGED":
			outcome = "MERGE_WAITER"
		default:
			outcome = s.CacheState
		}
	}
	switch outcome {
	case "MISS", "BYPASS", "DISABLED", "NONE", "":
		return true
	case "STORED_HIT", "MERGE_WAITER":
		return false
	default:
		// Unknown cache outcomes are not evidence of model decode work.
		return false
	}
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
//
// ⚠️ 列名与顺序是**对外契约**（docs/interfaces/tooling.md 的「CSV 输出契约」）：
// 前 18 列是 2026-09-24 冻结的历史列，名与序一律不得改动；新增的
// 逐请求正确性标记**只能追加在最后**（2026-09-25 追加 8 列），
// 否则会打断 tests/ 下按列名解析它的脚本。
func writeCSV(res *Result, path string) (err error) {
	f, err := os.Create(path)
	if err != nil {
		return err
	}
	defer func() {
		if closeErr := f.Close(); err == nil {
			err = closeErr
		}
	}()

	w := csv.NewWriter(f)
	defer w.Flush()

	header := []string{
		"label", "index", "trace_index", "kind", "request_id", "backend_id", "cache_status",
		"status_code", "ttft_ms", "tpot_ms", "total_ms",
		"prompt_tokens", "completion_tokens", "error", "in_flight", "started_at",
		"warmup", "dispatch_lag_ms",
		// --- 2026-09-25 追加（既有 18 列的名与序不变）---
		"cache_layer", "intent_id", "expected_l3_hit", "expected_answer_id",
		"rewrite_kind", "mutation", "changed_slots", "answer_fingerprint",
		// --- 2026-09-26 追加（既有 26 列的名与序不变）---
		// 长度档位与**实际发出**的 max_tokens：按档统计的分母与"上限有没有生效"
		// 的原始记录，二者必须同行才能复算（completion_tokens 是后端实际输出）。
		"length_tier", "max_tokens",
		"first_visible_content_ttft_ms",
		// 新分类列追加在末尾，保留全部历史 CSV 列顺序。
		"cache_outcome",
		"cache_join_enter_unix_ns", "cache_join_wake_unix_ns", "cache_leader_complete_unix_ns",
		"mock_decode_tpot_ms", "mock_decode_diagnostic_present", "first_visible_ttft_upper_bound",
	}
	header = append(header, protocolCSVHeader...)
	if res.Control != nil {
		header = append(header, controlCSVHeader...)
	}
	// --- 2026-11-01 追加（闭环分片调度的每 worker 序列证据；永远位于最后一列）---
	header = append(header, "worker_index")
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
			formatStartedAt(s.StartedAt),
			strconv.FormatBool(s.Warmup),
			formatFloat(s.DispatchLagMS),

			s.CacheLayer,
			s.IntentID,
			strconv.FormatBool(s.ExpectedL3Hit),
			s.ExpectedAnswerID,
			s.RewriteKind,
			s.Mutation,
			s.ChangedSlots,
			s.AnswerFingerprint,

			s.LengthTier,
			strconv.Itoa(s.MaxTokens),
			formatFirstVisibleTTFT(s.FirstVisibleTTFTMS),
			s.CacheOutcome,
			formatOptionalInt64(s.CacheJoinEnterUnixNS), formatOptionalInt64(s.CacheJoinWakeUnixNS), formatOptionalInt64(s.CacheLeaderCompleteUnixNS),
			formatFloat(s.MockDecodeTPOTMS), strconv.FormatBool(s.MockDecodeDiagnostic), strconv.FormatBool(s.FirstVisibleTTFTUpperBound),
		}
		row = append(row, protocolCSVRow(s)...)
		if res.Control != nil {
			if s.ClientAttempts == 0 {
				row[7] = ""
			}
			row = append(row, controlCSVRow(s)...)
		}
		worker := ""
		if s.WorkerIndex > 0 {
			worker = strconv.Itoa(s.WorkerIndex)
		}
		row = append(row, worker)
		if err := w.Write(row); err != nil {
			return err
		}
	}
	w.Flush()
	return w.Error()
}

// writeSummary 把汇总结果写成 JSON。
func writeSummary(res *Result, path string) error {
	doc := map[string]any{
		"protocol":         res.Protocol,
		"protocol_audit":   protocolAuditJSON(res.Samples),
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
		"backend_generation_work": map[string]any{
			"completed_requests": res.BackendGenerations,
			"completion_tokens":  res.BackendOutputTokens,
		},
		"ttft_ms": map[string]any{
			"mean": res.TTFTMean,
			"p50":  res.TTFTP50,
			"p95":  res.TTFTP95,
			"p99":  res.TTFTP99,
		},
		"first_visible_content_ttft_ms": map[string]any{
			"mean": res.FirstVisibleTTFTMean,
			"p50":  res.FirstVisibleTTFTP50,
			"p95":  res.FirstVisibleTTFTP95,
			"p99":  res.FirstVisibleTTFTP99,
		},
		"tpot_ms": map[string]any{
			"n":    res.TPOTCount,
			"mean": nullableTPOT(res.TPOTCount, res.TPOTMean),
			"p50":  nullableTPOT(res.TPOTCount, res.TPOTP50),
			"p99":  nullableTPOT(res.TPOTCount, res.TPOTP99),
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
		"request_audit": map[string]any{
			"measured_attempts":                    res.Total,
			"success":                              res.Success,
			"failed":                               res.Failed,
			"in_flight":                            res.InFlight,
			"missing_first_visible_content":        res.MissingVisibleContent,
			"first_visible_ttft_upper_bound_count": res.FirstVisibleTTFTUpperBoundCount,
			"successful_backend_generation_expected_mock_diagnostics": res.ExpectedMockDecode,
			"mock_diagnostics_present":                                res.ObservedMockDecode,
			"mock_diagnostics_missing":                                res.ExpectedMockDecode - res.ObservedMockDecode,
		},
		"cache_outcome_counts": res.CacheOutcomeCounts,
		"cache_delivery":       cacheDeliveryJSON(res.Samples),
		// 按输出长度档位拆分：长短分池实验的全部按档结论都从这里取数。
		// 未启用 -length-mix 时 tiers 为空数组、spec 为空串。
		"length_mix": lengthMixJSON(res),
		// 逐请求正确性四象限：这是"命中能不能归因"的答案。
		"semantics": map[string]any{
			"rewrite_rows":                   res.Semantic.RewriteRows,
			"rewrite_l3_hits":                res.Semantic.RewriteL3,
			"expected_hit_rows":              res.Semantic.ExpectedTrueRows,
			"expected_hit_no_cache":          res.Semantic.ExpectedTrueNoCache,
			"unexpected_l3_hits":             res.Semantic.UnexpectedL3,
			"unexpected_l3_distinct":         res.Semantic.UnexpectedL3Distinct,
			"unexpected_l3_negative":         res.Semantic.UnexpectedL3Negative,
			"unexpected_l3_cross_intent":     res.Semantic.UnexpectedL3CrossIntent,
			"unexpected_l3_same_intent":      res.Semantic.UnexpectedL3SameIntent,
			"unexpected_l3_unattributed":     res.Semantic.UnexpectedL3Unattributed,
			"unexpected_l3_on_anchor_answer": res.Semantic.UnexpectedL3OnAnchorAnswer,
			"l3_hit_rows":                    res.Semantic.L3HitRows,
			"l3_hit_consistent":              res.Semantic.L3HitConsistent,
			"l3_hit_inconsistent":            res.Semantic.L3HitInconsistent,
			"l3_hit_unverifiable":            res.Semantic.L3HitUnverifiable,
			"fingerprint_rows":               res.Semantic.FingerprintRows,
			"negative_ratio":                 res.NegativeRatio,
			"negative_share":                 res.NegativeShare,
			"by_rewrite_kind":                kindStatJSON(res.Semantic.ByRewriteKind),
		},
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
		"version":         version,
		"source_revision": sourceRevision,
	}

	if res.Control != nil {
		r := res.Control.snapshot()
		interrupted := res.Control.interrupted()
		doc["control"] = r
		// Controlled closed-loop runs keep every planned-but-not-dispatched
		// record in the denominator; those records are only legal as
		// outside-send-window identities, which finishReplay already validates.
		// Validity therefore follows the sealed control outcome, not a zero
		// not-dispatched count. Uncontrolled runs keep the historical rule.
		doc["performance_valid"] = !interrupted && r.AccountingComplete && !r.DrainTimedOut &&
			len(r.Errors) == 0 && r.Terminals["success"] == r.Granted
		if interrupted {
			doc["rate_ok"] = false
		}
	}
	data, err := json.MarshalIndent(doc, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(path, data, 0o644)
}

func cacheDeliveryJSON(samples []Sample) map[string]any {
	type bucket struct{ content, mergeWait []float64 }
	by := map[string]*bucket{"STORED_HIT": {}, "MERGE_WAITER": {}}
	for _, s := range samples {
		if s.Warmup || s.Error != "" || s.InFlight || s.StatusCode != http.StatusOK {
			continue
		}
		outcome := normalizedCacheOutcome(s)
		b := by[outcome]
		if b == nil {
			continue
		}
		if hasVisibleMeasurement(s) {
			b.content = append(b.content, s.FirstVisibleTTFTMS)
		}
		if outcome == "MERGE_WAITER" && s.CacheJoinEnterUnixNS > 0 && s.CacheJoinWakeUnixNS >= s.CacheJoinEnterUnixNS {
			b.mergeWait = append(b.mergeWait, float64(s.CacheJoinWakeUnixNS-s.CacheJoinEnterUnixNS)/1e6)
		}
	}
	out := map[string]any{}
	for key, b := range by {
		out[key] = map[string]any{
			"delivered_n":               len(b.content),
			"first_visible_delivery_ms": map[string]any{"p50": nullableTPOT(len(b.content), percentile(b.content, 50)), "p99": nullableTPOT(len(b.content), percentile(b.content, 99))},
			"singleflight_wait_n":       len(b.mergeWait),
			"singleflight_wait_ms":      map[string]any{"p50": nullableTPOT(len(b.mergeWait), percentile(b.mergeWait, 50)), "p99": nullableTPOT(len(b.mergeWait), percentile(b.mergeWait, 99))},
		}
	}
	return out
}

func normalizedCacheOutcome(s Sample) string {
	if o := strings.TrimSpace(s.CacheOutcome); o != "" {
		return o
	}
	switch s.CacheState {
	case "HIT":
		return "STORED_HIT"
	case "MERGED":
		return "MERGE_WAITER"
	case "MISS", "BYPASS", "DISABLED":
		return s.CacheState
	case "":
		return "NONE"
	default:
		return "UNKNOWN"
	}
}

func formatFloat(v float64) string {
	return strconv.FormatFloat(v, 'f', 3, 64)
}

func formatFirstVisibleTTFT(v float64) string {
	// Preserve nanosecond-resolution observations (1 ns = 0.000001 ms).
	return strconv.FormatFloat(v, 'f', 6, 64)
}

func parseOptionalInt64(v string) int64 {
	n, _ := strconv.ParseInt(strings.TrimSpace(v), 10, 64)
	return n
}

func formatOptionalInt64(v int64) string {
	if v == 0 {
		return ""
	}
	return strconv.FormatInt(v, 10)
}

// lengthMixJSON 把按长度档位的统计转成可序列化形式。
//
// 每档同时给出**计划**（share / ceiling）与**实测**（completion_* / pinned），
// 使"上限有没有生效、各档到底分不分得开"能由汇总 JSON 直接判定，
// 而不必回头读代码或猜 Mock 的参数。
func lengthMixJSON(res *Result) map[string]any {
	tiers := make([]map[string]any, 0, len(res.ByLengthTier))
	for _, name := range res.LengthTierOrder {
		v := res.ByLengthTier[name]
		tiers = append(tiers, map[string]any{
			"tier":       v.Tier,
			"share":      v.Share,
			"max_tokens": v.Ceiling,
			"count":      v.Count,
			"pinned":     v.Pinned,
			"completion_tokens": map[string]any{
				"min":  v.CompletionMin,
				"p50":  v.CompletionP50,
				"p95":  v.CompletionP95,
				"max":  v.CompletionMax,
				"mean": v.CompletionMean,
			},
			"ttft_ms": map[string]any{"p50": v.TTFTP50, "p99": v.TTFTP99},
			"tpot_ms": map[string]any{"n": v.TPOTCount, "mean": nullableTPOT(v.TPOTCount, v.TPOTMean)},
		})
	}
	return map[string]any{
		"spec":             res.LengthMixSpec,
		"tiers":            tiers,
		"tiers_distinct":   res.LengthTiersDistinct,
		"tier_overlap":     res.LengthTierOverlap,
		"distinct_note":    "tiers_distinct 由**实测** completion_tokens 区间判定：两档区间重叠即无法区分，按档统计的解释不成立",
		"client_cap_note":  "max_tokens 只能向下截断：档位上限 ≥ 后端 tokens-max 时不生效，≤ 后端 tokens-min 时长度被精确钉住",
		"pinned_note":      "pinned=true 表示该档实测输出长度恒等于上限",
		"length_tier_note": "未启用 -length-mix 时 length_tier 列为空、tiers 为空数组（单一长度的历史行为）",
	}
}

// cacheStatJSON 把按缓存状态拆分的统计转成可序列化形式。
func cacheStatJSON(m map[string]CacheStat) map[string]any {
	out := make(map[string]any, len(m))
	for k, v := range m {
		out[k] = map[string]any{
			"count":      v.Count,
			"tpot_count": v.TPOTCount,
			"ttft_ms": map[string]any{
				"mean": v.TTFTMean,
				"p50":  v.TTFTP50,
				"p95":  v.TTFTP95,
				"p99":  v.TTFTP99,
			},
			"tpot_ms": map[string]any{
				"n":    v.TPOTCount,
				"mean": nullableTPOT(v.TPOTCount, v.TPOTMean),
				"p99":  nullableTPOT(v.TPOTCount, v.TPOTP99),
			},
		}
	}
	return out
}

func nullableTPOT(n int, value float64) any {
	if n == 0 {
		return nil
	}
	return value
}

// kindStatJSON 把按改写形态拆分的统计转成可序列化形式。
func kindStatJSON(m map[string]KindStat) map[string]any {
	out := make(map[string]any, len(m))
	for k, v := range m {
		out[k] = map[string]any{
			"rows":         v.Rows,
			"l1_hits":      v.L1Hits,
			"l2_hits":      v.L2Hits,
			"l3_hits":      v.L3Hits,
			"other_hits":   v.OtherHits,
			"no_cache_hit": v.NoCacheHit,
		}
	}
	return out
}

func printClientPhases(res *Result) {
	if res == nil {
		return
	}
	var prep, wrote, header, content []float64
	for _, s := range res.Samples {
		if s.Warmup || s.Error != "" || s.PrepNS <= 0 || !s.FirstContentObserved {
			continue
		}
		prep = append(prep, float64(s.PrepNS)/1e6)
		if s.WroteRequestNS > 0 {
			wrote = append(wrote, float64(s.WroteRequestNS)/1e6)
		}
		if s.FirstResponseHeaderNS > 0 {
			header = append(header, float64(s.FirstResponseHeaderNS)/1e6)
		}
		content = append(content, float64(s.FirstContentElapsedNS)/1e6)
	}
	if len(prep) == 0 {
		return
	}
	line := func(name string, xs []float64) {
		if len(xs) == 0 {
			return
		}
		fmt.Printf("  %-13s n=%-6d P50=%8.1f  P99=%8.1f\n", name, len(xs), percentile(xs, 50), percentile(xs, 99))
	}
	fmt.Printf("\n--- 客户端分段（相对 StartedAt，毫秒）---\n")
	if n := connWriteN.Load(); n > 0 {
		fmt.Printf("  conn_write    n=%-6d mean=%6.1fms  max=%6.1fms  slow>=50ms=%d\n",
			n, float64(connWriteSum.Load())/float64(n)/1000, float64(connWriteMax.Load())/1000, connWriteSlow.Load())
	}
	line("prep", prep)
	line("wrote_request", wrote)
	line("first_header", header)
	line("first_content", content)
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
	fmt.Printf("并发: %d   总请求: %d   成功: %d   失败: %d   窗口边界未完成: %d   发送窗口外未派发: %d\n",
		res.Concurrency, res.Total, res.Success, res.Failed, res.InFlight, res.OutsideSendWindow)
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
	printClientPhases(res)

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
			fmt.Printf("  %-7s n=%-4d  TTFT mean=%8.1f  P50=%8.1f  P99=%9.1f   TPOT n=%-4d mean=%6.2f\n",
				k, c.Count, c.TTFTMean, c.TTFTP50, c.TTFTP99, c.TPOTCount, c.TPOTMean)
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

	// 逐请求正确性四象限。这是 kind 给不出的信息：同样的"new 命中 L3"，
	// 一次是误命中（把别人的答案返回给用户），一次是正常回源。
	printSemantics(res)
	printLengthTiers(res)
	fmt.Printf("==============================================\n")
}

// printLengthTiers 打印按输出长度档位的实测统计。
//
// 它回答的是分池实验最先要确认的两件事：① 各档实际输出长度是多少（上限有没有生效）；
// ② 各档在数据上分不分得开。两者都不成立时，后面任何"长短干扰"的结论都是假的。
func printLengthTiers(res *Result) {
	if len(res.ByLengthTier) == 0 {
		return
	}
	fmt.Printf("\n--- 按输出长度档位拆分（-length-mix %s）---\n", res.LengthMixSpec)
	fmt.Printf("  %-8s %-8s %-11s %-6s %-24s %-8s %-9s %s\n",
		"档位", "计划占比", "max_tokens", "条数", "实测输出长度 min/p50/p95/max", "钉住", "TTFT P99", "TPOT mean")
	total := 0
	for _, s := range res.ByLengthTier {
		total += s.Count
	}
	for _, name := range res.LengthTierOrder {
		v, ok := res.ByLengthTier[name]
		if !ok {
			continue
		}
		share := 0.0
		if total > 0 {
			share = float64(v.Count) / float64(total) * 100
		}
		pinned := "否"
		if v.Pinned {
			pinned = "是"
		}
		completion := "—"
		if v.Count > 0 {
			completion = fmt.Sprintf("%d / %d / %d / %d", v.CompletionMin, v.CompletionP50, v.CompletionP95, v.CompletionMax)
		}
		fmt.Printf("  %-8s %7.1f%% %-11d %-6d %-24s %-8s %8.1fms TPOT n=%-4d mean=%7.2fms\n",
			v.Tier, v.Share*100, v.Ceiling, v.Count, completion, pinned, v.TTFTP99, v.TPOTCount, v.TPOTMean)
		fmt.Printf("  %-8s 实测占比=%.2f%%（计划 %.2f%%）\n", "", share, v.Share*100)
	}
	if res.LengthTiersDistinct {
		fmt.Printf("  各档实测输出长度区间两两不重叠 → 按档统计的分母成立。\n")
	} else {
		fmt.Printf("  ⚠️ 有档位的实测输出长度区间重叠（%s）：这些档位在数据上**无法区分**，"+
			"按档统计的 TTFT/TPOT 差异不能解释为长短档差异。\n", strings.Join(res.LengthTierOverlap, "、"))
		fmt.Printf("     常见原因：后端的 -tokens-min 低于最大档上限，导致高上限档位被随机长度填满。" +
			"用 -mock-status-url 指向后端可在发压**前**查出这一点。\n")
	}
	for _, name := range res.LengthTierOrder {
		v := res.ByLengthTier[name]
		if v.Count > 0 && !v.Pinned {
			fmt.Printf("  说明: 档位 %s 的实测长度未钉在上限（min=%d max=%d，上限 %d）："+
				"上限只起到截断作用，档内长度仍由后端决定。\n",
				v.Tier, v.CompletionMin, v.CompletionMax, v.Ceiling)
			break
		}
	}
}

// printSemantics 打印语义缓存的正确性四象限与按改写形态的分布。
func printSemantics(res *Result) {
	s := res.Semantic
	if s.RewriteRows == 0 && s.L3HitRows == 0 && s.UnexpectedL3 == 0 && len(s.ByRewriteKind) == 0 {
		return
	}
	fmt.Printf("\n--- 语义正确性（口径：expected_l3_hit × X-Cache-Layer + 响应指纹）---\n")
	fmt.Printf("  1 语义重复正确命中: %d / %d 条改写命中 L3\n", s.RewriteL3, s.RewriteRows)
	fmt.Printf("  2 不该命中的误命中: %d 条（新请求 %d + 硬负样本 %d）\n",
		s.UnexpectedL3, s.UnexpectedL3Distinct, s.UnexpectedL3Negative)
	fmt.Printf("    其中跨意图（真误命中，返回了别人的答案）= %d，同意图复用（答案语义仍对）= %d，无法归因 = %d\n",
		s.UnexpectedL3CrossIntent, s.UnexpectedL3SameIntent, s.UnexpectedL3Unattributed)
	fmt.Printf("    最严重子类：命中返回了**锚点族**（正常问题）的答案 = %d\n", s.UnexpectedL3OnAnchorAnswer)
	fmt.Printf("  3 命中后答案一致/不一致/无法核对: %d / %d / %d\n",
		s.L3HitConsistent, s.L3HitInconsistent, s.L3HitUnverifiable)
	fmt.Printf("  4 期望命中却完全未命中: %d / %d 条\n", s.ExpectedTrueNoCache, s.ExpectedTrueRows)
	if s.UnexpectedL3 > 0 {
		if s.UnexpectedL3OnAnchorAnswer > 0 {
			fmt.Printf("  ⚠️ 误命中非零：有请求拿到了**别的意图**的答案，"+
				"其中 %d 条拿到的是锚点族（正常问题）的答案——这是最严重的一类。\n",
				s.UnexpectedL3OnAnchorAnswer)
		} else {
			fmt.Printf("  ⚠️ 误命中非零：有请求拿到了**别的意图**的答案，" +
				"命中率与净收益都必须按误命中拆开解读。\n")
		}
	}
	if s.FingerprintRows == 0 {
		fmt.Printf("  ⚠️ 没有任何样本带响应指纹（answer_fingerprint 全空），答案一致性无法核对。\n")
	}
	if len(s.ByRewriteKind) > 0 {
		keys := make([]string, 0, len(s.ByRewriteKind))
		for k := range s.ByRewriteKind {
			if k == "" {
				continue
			}
			keys = append(keys, k)
		}
		sort.Strings(keys)
		fmt.Printf("  --- 按改写形态（定位「哪些改写过不去」）---\n")
		for _, k := range keys {
			v := s.ByRewriteKind[k]
			fmt.Printf("    %-15s n=%-4d L3命中=%-4d L1/L2=%-4d 未命中=%-4d\n",
				k, v.Rows, v.L3Hits, v.L1Hits+v.L2Hits+v.OtherHits, v.NoCacheHit)
		}
	}
}

// fileSHA256 返回文件的 SHA-256（小写十六进制）。
//
// 轨迹的确定性自查靠它：同一份参数生成两次，两个哈希相同即"逐字节可复现"。
func fileSHA256(path string) (string, error) {
	f, err := os.Open(path)
	if err != nil {
		return "", err
	}
	defer func() { _ = f.Close() }()
	h := sha256.New()
	if _, err := io.Copy(h, f); err != nil {
		return "", err
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}

// resolveArtifactsDir 解析产物目录，保证结果落在绝对路径上。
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
