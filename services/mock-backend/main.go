// --- 模块边界声明 ---
// 模块: M13 仿真后端 (services/mock-backend/)
// 职责: 可参数化的 vLLM 风格模拟服务，复现真机四类问题，供压测与容量实验使用。
// 允许修改: 本文件、services/mock-backend/ 下的文件。
// 禁止修改: 容量参数（-queue-threshold / -max-inflight）是三处启动路径共享的契约，
//           改动必须同步 README.md、deploy/start.ps1、deploy/start.sh、docker-compose.yml。
// 接口文档: docs/interfaces/mock-backend.md
// 改接口时必须同步: docs/interfaces/mock-backend.md
// ---

// Command mock-backend 模拟一个 vLLM 风格的后端推理实例。
//
// 赛题初赛评分表明确要求"基于 Mock 服务的仿真测试报告"，因为参赛者拿不到
// 大规模真机。这个 Mock 的作用不是"假装有模型"，而是精确复现真机会出现的
// 四类问题，让网关的调度与保护逻辑可被验证：
//
//  1. 节点快慢不一        -> --base-latency / --tpot 逐节点配置
//  2. 负载升高后排队恶化  -> 内置排队模型，并发超过阈值后延迟上升
//  3. 节点随机报错/过载   -> --error-rate 返回 5xx 或 429
//  4. 节点宕机与恢复      -> --down 开关，或运行时用 --admin-addr 动态切换
//
// 它同时暴露 /health 与 /metrics，指标名与 vLLM 保持一致，因此网关的
// 健康探测、负载采集与熔断逻辑无需为 Mock 写特例代码——换成真 vLLM 时
// 走的是同一条代码路径，这是"仿真报告可迁移到真机"的前提。
package main

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"flag"
	"fmt"
	"log"
	"math/rand"
	"net/http"
	"os"
	"os/signal"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"time"
)

// Engine 是 Mock 推理引擎的状态与配置。
type Engine struct {
	nodeID string
	// modelName is written to the model_name label of vllm:* metrics. It is
	// configurable so Mock uses the same collector path as a real backend.
	modelName string

	// 基础时延配置
	baseLatency time.Duration // 首 Token 之前的固定开销（模拟 prefill + 调度）
	tpot        time.Duration // 每个输出 Token 的耗时
	tokensMin   int
	tokensMax   int

	// 故障注入
	errorRate float64 // 返回 5xx 的概率
	// errorStatus 是故障注入时返回的状态码，默认 500。
	//
	// 为什么要能改：500（请求被处理但出错）与 503（后端此刻不可用）
	// 在网关侧触发的行为完全不同——前者不重试，后者会换节点重试。
	// 只有能分别注入，才能把"重试救回了多少"测出来。
	errorStatus int
	overloadErr float64 // 返回 429 的概率
	down        atomic.Bool

	// 排队模型
	queueThreshold int           // 超过此并发数开始出现排队延迟
	queueSlope     time.Duration // 每超出一个并发所增加的等待时间
	// maxQueueDelay 是排队延迟的上限。
	maxQueueDelay time.Duration
	// maxInflight 是并发硬上限，超过即返回 503。
	maxInflight int

	// prefixCache 模拟 vLLM 的 enable_prefix_caching。
	//
	// 真实引擎把已算过的前缀 KV 留在显存里，同前缀的下一个请求只需
	// prefill 新增部分，首 Token 延迟大幅下降。这是"网关把同前缀请求
	// 送回同一实例"这一优化能产生收益的物理基础。
	//
	// 为什么必须建模：不建模时，实例的 prefill 延迟与"是否见过该前缀"
	// 完全无关，于是**前缀亲和无论做得多好都不可能有任何收益**——
	// 实测表现就是"开启亲和 P99 479ms、关闭亲和 451.7ms，没有差别"。
	// 那不是亲和没用，而是 mock 里根本没有可被复用的 KV。
	prefixMu    sync.Mutex
	prefixLRU   map[string]struct{}
	prefixOrder []string // FIFO 顺序（近似 LRU，足够表达"容量有限会被换出"）
	// prefixCapacity 是单个实例能记住的前缀数量，0 表示关闭该效应。
	prefixCapacity int
	// prefixHitFactor 是命中前缀缓存后 prefill 延迟的保留比例。
	// 0.25 表示只需算新增部分的 KV，prefill 降到四分之一。
	prefixHitFactor float64

	// 批处理对每 Token 耗时的影响（见 tpotForCurrentLoad）。
	//
	// 这三项建模的是"连续批处理下批越大、单 Token 越慢"的物理行为。
	// 缺了它，TPOT 就成了一个无论后端多忙都恒定的常量，
	// 任何调度或缓存优化都不可能改善它——那会让 TPOT 维度的对比失去意义。
	tpotBatchThreshold int     // 在途超过该值后 TPOT 开始变长
	tpotBatchSlope     float64 // 每超出一个在途，TPOT 相对增加的比例
	tpotMaxMultiple    float64 // TPOT 最大放大倍数（上限）

	// 运行状态
	inflight  atomic.Int64 // 当前并发
	completed atomic.Int64 // 累计完成请求数
	failed    atomic.Int64 // 累计失败请求数
	rejected  atomic.Int64 // 累计因过载被拒数
	cacheHits atomic.Int64 // 累计 prefix cache 命中数
	// prefixQueries 是前缀查询总数（每次请求算一次），
	// 与 cacheHits 一起给出前缀缓存命中率。
	prefixQueries atomic.Int64

	started time.Time
	mu      sync.Mutex
	rnd     *rand.Rand
}

func newEngine(nodeID string) *Engine {
	return &Engine{
		nodeID:    nodeID,
		started:   time.Now(),
		rnd:       rand.New(rand.NewSource(time.Now().UnixNano())),
		tokensMin: 20,
		tokensMax: 80,
	}
}

// randInt 在 [min,max] 内取随机整数（并发安全）。
func (e *Engine) randInt(min, max int) int {
	if max <= min {
		return min
	}
	e.mu.Lock()
	n := e.rnd.Intn(max-min+1) + min
	e.mu.Unlock()
	return n
}

// randFloat 返回 [0,1) 的随机数（并发安全）。
func (e *Engine) randFloat() float64 {
	e.mu.Lock()
	f := e.rnd.Float64()
	e.mu.Unlock()
	return f
}

// ---- OpenAI 兼容的数据结构 ----

type chatMessage struct {
	Role    string `json:"role"`
	Content any    `json:"content"`
}

type chatRequest struct {
	Model       string        `json:"model"`
	Messages    []chatMessage `json:"messages"`
	Stream      bool          `json:"stream"`
	Temperature *float64      `json:"temperature,omitempty"`
	MaxTokens   *int          `json:"max_tokens,omitempty"`
}

type usage struct {
	PromptTokens     int `json:"prompt_tokens"`
	CompletionTokens int `json:"completion_tokens"`
	TotalTokens      int `json:"total_tokens"`
}

type choice struct {
	Index        int          `json:"index"`
	Message      *chatMessage `json:"message,omitempty"`
	Delta        *chatMessage `json:"delta,omitempty"`
	FinishReason *string      `json:"finish_reason"`
}

type chatResponse struct {
	ID      string   `json:"id"`
	Object  string   `json:"object"`
	Created int64    `json:"created"`
	Model   string   `json:"model"`
	Choices []choice `json:"choices"`
	Usage   *usage   `json:"usage,omitempty"`
}

func (e *Engine) newID() string {
	return "chatcmpl-mock-" + e.nodeID + "-" + strconv.FormatInt(time.Now().UnixNano(), 36)
}

// prefixOf 提取请求的"可复用前缀"，并判断它是否已在本实例的 KV 缓存里。
//
// 返回 (前缀标识, 是否命中)。前缀定义为**除最后一条用户消息之外**的全部内容
// ——与网关侧 prefix.ExtractPrefix 的口径一致。真实引擎复用的正是这段：
// 多轮对话里前面几轮的内容不变，只有最新的提问是新的。
//
// 实现上用 FIFO 近似 LRU：真实引擎的换出策略受显存压力影响，
// 但对"容量有限、会被换出"这一行为而言，FIFO 已经足够表达，
// 而且行为比 LRU 更可预测，便于复现实验。
func (e *Engine) prefixOf(msgs []chatMessage) (string, bool) {
	if e.prefixCapacity <= 0 {
		return "", false
	}

	// 只取最后一条消息之前的内容作为前缀。
	var b strings.Builder
	limit := len(msgs) - 1
	if limit < 0 {
		limit = 0
	}
	for i := 0; i < limit; i++ {
		if s, ok := msgs[i].Content.(string); ok {
			b.WriteString(s)
		}
		b.WriteByte('\n')
	}
	key := b.String()
	if key == "" {
		return "", false
	}
	// 前缀可能很长（实测 system prompt 有 30 段重复），做一次哈希压缩，
	// 避免在 map 里存放大字符串。
	sum := sha256.Sum256([]byte(key))
	h := hex.EncodeToString(sum[:16])

	e.prefixQueries.Add(1)

	e.prefixMu.Lock()
	defer e.prefixMu.Unlock()
	if e.prefixLRU == nil {
		e.prefixLRU = make(map[string]struct{}, e.prefixCapacity)
	}
	if _, ok := e.prefixLRU[h]; ok {
		e.cacheHits.Add(1)
		return h, true
	}
	// 未命中：登记该前缀；容量满时按 FIFO 淘汰最旧的。
	if len(e.prefixOrder) >= e.prefixCapacity {
		old := e.prefixOrder[0]
		e.prefixOrder = e.prefixOrder[1:]
		delete(e.prefixLRU, old)
	}
	e.prefixLRU[h] = struct{}{}
	e.prefixOrder = append(e.prefixOrder, h)
	return h, false
}

// tpotForCurrentLoad 返回当前应使用的每 Token 耗时。
//
// 物理依据：真实推理引擎（vLLM 等）用连续批处理把并发请求合并进同一步，
// 每一步的耗时随批内序列数增长——显存带宽是共享的，批越大，
// 每个 Token 分到的时间片越少。因此**在途请求越多，TPOT 越长**。
//
//	在途 ≤ tpotBatchThreshold      → TPOT = tpot（未饱和，批很小）
//	在途 >  tpotBatchThreshold      → TPOT 按 tpotBatchSlope 线性增长
//	TPOT >  tpot × tpotMaxMultiple  → 封顶（引擎会先拒绝请求，而不是无限变慢）
//
// 为什么必须建这个模型（实测教训）：
//
//	早期版本让 TPOT 恒等于 -tpot-ms，结果是**任何优化都不可能影响 TPOT**：
//	后端排多深的队，TPOT 都稳定在 8ms。实测出来的是
//	"网关 P99 TPOT 8.77ms vs 直连 8.76ms，持平"——
//	但这个持平没有信息量，它测的是一个物理上不可能有差异的指标。
//	而赛题要求 TPOT 降低 20%，因此在补上这个模型之前，
//	该维度的全部数据都是无效的，而不是"待优化"。
//
// 注意：这个模型对两个对照面**对称生效**，不会偏袒任何一方。
// 网关一侧因为缓存卸载了约一半流量，后端在途数更低，因此 TPOT 更低——
// 这是真实的因果链，而不是被 mock 造出来的假象。
func (e *Engine) tpotForCurrentLoad() time.Duration {
	if e.tpot <= 0 {
		return 0
	}
	if e.tpotBatchThreshold <= 0 || e.tpotBatchSlope <= 0 {
		// 未配置批处理效应：退化为恒定 TPOT（与旧版本行为一致）。
		return e.tpot
	}

	inflight := e.inflight.Load()
	if inflight <= int64(e.tpotBatchThreshold) {
		return e.tpot
	}

	extra := float64(inflight - int64(e.tpotBatchThreshold))
	multiple := 1.0 + extra*e.tpotBatchSlope
	if e.tpotMaxMultiple > 0 && multiple > e.tpotMaxMultiple {
		multiple = e.tpotMaxMultiple
	}
	return time.Duration(float64(e.tpot) * multiple)
}

// estimatePromptTokens 用近似方式估算输入 Token 数。
//
// 刻意不做真实分词：Mock 的目的是复现时延与并发行为，不是复现 tokenizer。
// 估算规则为 中文按 1 字 ≈ 1 token、英文按 4 字符 ≈ 1 token，量级足够用于
// 上下文长度分桶与日志。
func estimatePromptTokens(msgs []chatMessage) int {
	total := 0
	for _, m := range msgs {
		s := ""
		switch c := m.Content.(type) {
		case string:
			s = c
		case []any:
			// 多模态内容：只统计文本片段，图片按固定 256 token 计。
			for _, part := range c {
				if pm, ok := part.(map[string]any); ok {
					if t, ok := pm["text"].(string); ok {
						s += t
					}
					if pm["type"] == "image_url" {
						total += 256
					}
				}
			}
		}
		for _, r := range s {
			if r > 0x2E80 { // CJK 及全角区
				total++
			} else {
				total += 1
			}
		}
		total += 4 // 每条消息的固定包装开销
	}
	// 英文按字符数折半近似（真实 tokenizer 约 4 字符/token，此处取保守值）。
	return total/2 + 1
}

// ---- 请求处理 ----

func (e *Engine) handleChat(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		writeJSONError(w, http.StatusMethodNotAllowed, "仅支持 POST")
		return
	}

	// 宕机模拟：用于验证网关的熔断与摘除逻辑。
	if e.down.Load() {
		e.failed.Add(1)
		writeJSONError(w, http.StatusServiceUnavailable, "mock 节点已下线（故障注入）")
		return
	}

	var req chatRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeJSONError(w, http.StatusBadRequest, "请求体解析失败: "+err.Error())
		return
	}
	if req.Model == "" {
		writeJSONError(w, http.StatusBadRequest, "缺少 model 字段")
		return
	}
	if len(req.Messages) == 0 {
		writeJSONError(w, http.StatusBadRequest, "缺少 messages 字段")
		return
	}

	// 概率性故障注入。
	//
	// 注入的状态码可配（默认 500）。这个区分很重要：
	// 500 表示"请求被处理了但出错了"，而 502/503/504 表示"后端此刻不可用"。
	// 网关的跨节点重试**只对后者生效**（前者重放可能产生副作用），
	// 因此验证重试必须能注入 503，验证熔断/错误率才用 500。
	if e.errorRate > 0 && e.randFloat() < e.errorRate {
		e.failed.Add(1)
		writeJSONError(w, e.errorStatus, "mock 随机故障（error-rate 注入）")
		return
	}
	if e.overloadErr > 0 && e.randFloat() < e.overloadErr {
		e.failed.Add(1)
		writeJSONError(w, http.StatusTooManyRequests, "mock 过载（overload 注入）")
		return
	}

	// 排队模型：并发超过阈值后，每个超出量按 queueSlope 线性增加等待时间。
	// 这是复现"高并发下 TTFT 抖动"的关键——没有它，压测时的延迟曲线是平的，
	// 就无法证明网关的调度和缓存真的起作用。
	//
	// 两个必须有的边界（否则 Mock 会在高并发下产生不现实的行为）：
	//
	//  1. **延迟必须有上限**。纯线性增长意味着并发 100 时延迟会到几秒甚至
	//     几十秒，请求全都堆在队列里。真实推理引擎有连续批处理与调度上限，
	//     不会这样无界恶化。
	//
	//  2. **超过承载能力要明确拒绝（503）**，而不是无限排队。
	//     真实引擎在 KV 缓存耗尽时会拒绝新请求。若 Mock 永远接受，
	//     压测就会看到"延迟无限增长但永不失败"这种现实中不存在的形态，
	//     并让上游的熔断逻辑失去触发条件。
	inflight := e.inflight.Add(1)
	defer e.inflight.Add(-1)

	if e.maxInflight > 0 && inflight > int64(e.maxInflight) {
		e.rejected.Add(1)
		e.failed.Add(1)
		w.Header().Set("Retry-After", "1")
		writeJSONError(w, http.StatusServiceUnavailable,
			fmt.Sprintf("mock 实例过载：并发 %d 超过上限 %d", inflight, e.maxInflight))
		return
	}

	queueDelay := time.Duration(0)
	if e.queueThreshold > 0 && inflight > int64(e.queueThreshold) {
		extra := inflight - int64(e.queueThreshold)
		queueDelay = time.Duration(extra) * e.queueSlope
		// 加一点抖动，避免所有请求的延迟完全同步。
		queueDelay += time.Duration(e.randInt(0, int(e.queueSlope)))
		if queueDelay > e.maxQueueDelay {
			queueDelay = e.maxQueueDelay
		}
	}

	promptTokens := estimatePromptTokens(req.Messages)
	// 输入越长，prefill 越久：按每 100 token 增加一次基础时延的比例估算。
	prefillDelay := e.baseLatency + time.Duration(promptTokens/100)*e.baseLatency/4

	// 前缀缓存（KV 复用）：若本实例已经算过这段前缀，只需 prefill 新增部分。
	//
	// 这是"网关把同前缀请求送回同一实例"能产生收益的物理机制。
	// 补上它之后，前缀亲和的效果才有可观测的载体；不补的话，
	// 亲和做得好与不好在数据上完全一样（实测过：48% 的差异都测不出来）。
	if _, hit := e.prefixOf(req.Messages); hit {
		prefillDelay = time.Duration(float64(prefillDelay) * e.prefixHitFactor)
	}

	completionTokens := e.randInt(e.tokensMin, e.tokensMax)
	if req.MaxTokens != nil && *req.MaxTokens > 0 && *req.MaxTokens < completionTokens {
		completionTokens = *req.MaxTokens
	}

	// 首 Token 之前的等待：prefill + 排队。
	ttft := prefillDelay + queueDelay
	if ttft > 0 {
		time.Sleep(ttft)
	}

	if req.Stream {
		e.streamResponse(w, r, &req, promptTokens, completionTokens)
		return
	}
	e.fullResponse(w, &req, promptTokens, completionTokens)
}

// fullResponse 返回非流式响应。
func (e *Engine) fullResponse(w http.ResponseWriter, req *chatRequest, promptTokens, completionTokens int) {
	// 生成阶段耗时。
	time.Sleep(time.Duration(completionTokens) * e.tpot)

	finish := "stop"
	resp := chatResponse{
		ID:      e.newID(),
		Object:  "chat.completion",
		Created: time.Now().Unix(),
		Model:   req.Model,
		Choices: []choice{{
			Index:        0,
			Message:      &chatMessage{Role: "assistant", Content: e.makeAnswer(req, completionTokens)},
			FinishReason: &finish,
		}},
		Usage: &usage{
			PromptTokens:     promptTokens,
			CompletionTokens: completionTokens,
			TotalTokens:      promptTokens + completionTokens,
		},
	}
	e.completed.Add(1)

	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("X-Mock-Node", e.nodeID)
	_ = json.NewEncoder(w).Encode(resp)
}

// streamResponse 返回 SSE 流式响应。
//
// 关键点：每个 chunk 写完后必须 Flush，否则网关测到的 TTFT 会是整个
// 生成过程的时长，压测数据会完全失真。
func (e *Engine) streamResponse(w http.ResponseWriter, r *http.Request, req *chatRequest, promptTokens, completionTokens int) {
	flusher, ok := w.(http.Flusher)
	if !ok {
		writeJSONError(w, http.StatusInternalServerError, "服务器不支持流式")
		return
	}

	w.Header().Set("Content-Type", "text/event-stream")
	w.Header().Set("Cache-Control", "no-cache")
	w.Header().Set("X-Mock-Node", e.nodeID)
	w.Header().Set("X-Accel-Buffering", "no")
	w.WriteHeader(http.StatusOK)
	flusher.Flush()

	id := e.newID()
	sent := 0
	send := func(c choice) bool {
		payload, _ := json.Marshal(chatResponse{
			ID:      id,
			Object:  "chat.completion.chunk",
			Created: time.Now().Unix(),
			Model:   req.Model,
			Choices: []choice{c},
		})
		if _, err := fmt.Fprintf(w, "data: %s\n\n", payload); err != nil {
			return false
		}
		flusher.Flush()
		sent++
		return true
	}

	// 首个 chunk：只带 role，与 OpenAI 行为一致。
	if !send(choice{Index: 0, Delta: &chatMessage{Role: "assistant"}}) {
		return
	}

	// 逐 token 输出。
	answer := e.makeAnswer(req, completionTokens)
	runes := []rune(answer)
	step := len(runes)/completionTokens + 1
	if step < 1 {
		step = 1
	}
	for i := 0; i < len(runes); i += step {
		end := i + step
		if end > len(runes) {
			end = len(runes)
		}
		select {
		case <-r.Context().Done():
			// 客户端（网关侧）已断开：立即停止生成，不浪费算力。
			// 这正是网关需要向真机传递取消信号的原因。
			return
		default:
		}
		// 每个 Token 的耗时随批大小上升，而不是恒定。
		//
		// 这是真实推理引擎的核心行为：vLLM 用连续批处理提升吞吐，
		// 每一步要处理的序列数越多，单步耗时越长（显存带宽受限），
		// 于是每个 Token 的间隔随在途请求数增加而变长。
		//
		// 为什么必须建模：早期版本让 TPOT 恒等于 -tpot-ms，
		// 结果是**任何优化都不可能影响 TPOT**——后端排多深的队，
		// TPOT 都稳定在 8ms。实测表现为"网关 P99 TPOT 与直连完全持平"，
		// 但这个持平没有信息量：它测的是一个物理上不可能有差异的指标。
		// 缺少这一项会让整个 TPOT 维度的对比失效。
		if d := e.tpotForCurrentLoad(); d > 0 {
			time.Sleep(d)
		}
		if !send(choice{Index: 0, Delta: &chatMessage{Content: string(runes[i:end])}}) {
			return
		}
	}

	finish := "stop"
	_ = send(choice{Index: 0, Delta: &chatMessage{}, FinishReason: &finish})

	// usage 与结束标记。
	final, _ := json.Marshal(chatResponse{
		ID: id, Object: "chat.completion.chunk",
		Created: time.Now().Unix(), Model: req.Model,
		Choices: []choice{},
		Usage: &usage{
			PromptTokens:     promptTokens,
			CompletionTokens: completionTokens,
			TotalTokens:      promptTokens + completionTokens,
		},
	})
	_, _ = fmt.Fprintf(w, "data: %s\n\n", final)
	flusher.Flush()
	_, _ = fmt.Fprint(w, "data: [DONE]\n\n")
	flusher.Flush()

	e.completed.Add(1)
}

// makeAnswer 依据输入内容生成一段确定性的假回答。
// 确定性很重要：同一请求多次调用应返回相同内容，便于验证缓存正确性。
func (e *Engine) makeAnswer(req *chatRequest, completionTokens int) string {
	last := ""
	for i := len(req.Messages) - 1; i >= 0; i-- {
		if s, ok := req.Messages[i].Content.(string); ok {
			last = s
			break
		}
	}
	if len([]rune(last)) > 40 {
		last = string([]rune(last)[:40])
	}
	base := fmt.Sprintf("[mock:%s] 针对「%s」的回答：", e.nodeID, last)
	filler := strings.Repeat("这是用于压测的模拟输出内容。", completionTokens/8+1)
	return base + filler
}

// ---- 健康与指标 ----

func (e *Engine) handleHealth(w http.ResponseWriter, r *http.Request) {
	if e.down.Load() {
		w.WriteHeader(http.StatusServiceUnavailable)
		_, _ = w.Write([]byte("down"))
		return
	}
	w.Header().Set("Content-Type", "application/json")
	_ = json.NewEncoder(w).Encode(map[string]any{
		"status":   "ok",
		"node_id":  e.nodeID,
		"uptime_s": int(time.Since(e.started).Seconds()),
	})
}

// handleMetrics 以 Prometheus 文本格式暴露指标。
//
// 指标名刻意与 vLLM 保持同名（vllm:num_requests_running 等），
// 这样网关的负载采集代码在 Mock 与真机之间不需要任何分支。
func (e *Engine) handleMetrics(w http.ResponseWriter, r *http.Request) {
	inflight := e.inflight.Load()
	down := 0.0
	if e.down.Load() {
		down = 1
	}
	// 用当前并发推导一个假的显存水位：并发越高占用越高，上限 0.95。
	// 真机这里来自 DCGM/exporter，Mock 里用并发线性映射。
	usagePerc := float64(inflight) / 32.0
	if usagePerc > 0.95 {
		usagePerc = 0.95
	}

	w.Header().Set("Content-Type", "text/plain; version=0.0.4")
	fmt.Fprintf(w, "# HELP vllm:num_requests_running Number of requests currently running.\n")
	fmt.Fprintf(w, "# TYPE vllm:num_requests_running gauge\n")
	model := e.metricsModelName()
	fmt.Fprintf(w, "vllm:num_requests_running{model_name=\"%s\",node=\"%s\"} %d\n", model, e.nodeID, inflight)
	fmt.Fprintf(w, "# TYPE vllm:num_requests_waiting gauge\n")
	fmt.Fprintf(w, "vllm:num_requests_waiting{model_name=\"%s\",node=\"%s\"} 0\n", model, e.nodeID)
	fmt.Fprintf(w, "# TYPE vllm:gpu_cache_usage_perc gauge\n")
	fmt.Fprintf(w, "vllm:gpu_cache_usage_perc{model_name=\"%s\",node=\"%s\"} %.4f\n", model, e.nodeID, usagePerc)
	fmt.Fprintf(w, "# TYPE mock:requests_completed_total counter\n")
	fmt.Fprintf(w, "mock:requests_completed_total{node=\"%s\"} %d\n", e.nodeID, e.completed.Load())
	fmt.Fprintf(w, "# TYPE mock:requests_failed_total counter\n")
	fmt.Fprintf(w, "mock:requests_failed_total{node=\"%s\"} %d\n", e.nodeID, e.failed.Load())
	fmt.Fprintf(w, "# TYPE mock:requests_rejected_total counter\n")
	fmt.Fprintf(w, "mock:requests_rejected_total{node=\"%s\"} %d\n", e.nodeID, e.rejected.Load())
	fmt.Fprintf(w, "# TYPE mock:node_down gauge\n")
	fmt.Fprintf(w, "mock:node_down{node=\"%s\"} %.1f\n", e.nodeID, down)

	// 前缀缓存命中情况。指标名沿用 vLLM 的命名，便于与真机对照。
	//
	// 为什么必须暴露命中率而不只是延迟：延迟是"结果"，
	// 命中率是"机制"。做前缀亲和的消融实验时，
	// 如果只看到延迟有差异，无法判断差异是不是真的来自 KV 复用；
	// 有了命中率就能直接指出"亲和把该实例的前缀命中率从 x% 提到 y%"，
	// 这条因果链才是可验证的。
	hits := e.cacheHits.Load()
	queries := e.prefixQueries.Load()
	hitRate := 0.0
	if queries > 0 {
		hitRate = float64(hits) / float64(queries)
	}
	fmt.Fprintf(w, "# TYPE vllm:prefix_cache_hits_total counter\n")
	fmt.Fprintf(w, "vllm:prefix_cache_hits_total{model_name=\"%s\",node=\"%s\"} %d\n", model, e.nodeID, hits)
	fmt.Fprintf(w, "# TYPE vllm:prefix_cache_queries_total counter\n")
	fmt.Fprintf(w, "vllm:prefix_cache_queries_total{model_name=\"%s\",node=\"%s\"} %d\n", model, e.nodeID, queries)
	fmt.Fprintf(w, "# TYPE vllm:gpu_prefix_cache_hit_rate gauge\n")
	fmt.Fprintf(w, "vllm:gpu_prefix_cache_hit_rate{model_name=\"%s\",node=\"%s\"} %.4f\n", model, e.nodeID, hitRate)
}

func (e *Engine) metricsModelName() string {
	if name := strings.TrimSpace(e.modelName); name != "" {
		return name
	}
	return "mock"
}

// handleAdmin 支持运行时切换故障注入状态，供故障演练脚本调用。
//
//	GET  /admin/status          查看当前状态
//	POST /admin/down?node=1     下线
//	POST /admin/up              上线
//	POST /admin/config?errorRate=0.1&baseLatencyMs=50&tpotMs=2
func (e *Engine) handleAdmin(w http.ResponseWriter, r *http.Request) {
	action := strings.TrimPrefix(r.URL.Path, "/admin/")
	q := r.URL.Query()

	switch action {
	case "status":
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"node_id":            e.nodeID,
			"down":               e.down.Load(),
			"inflight":           e.inflight.Load(),
			"completed":          e.completed.Load(),
			"failed":             e.failed.Load(),
			"rejected":           e.rejected.Load(),
			"base_latency_ms":    e.baseLatency.Milliseconds(),
			"tpot_ms":            e.tpot.Milliseconds(),
			"error_rate":         e.errorRate,
			"queue_threshold":    e.queueThreshold,
			"queue_slope_ms":     e.queueSlope.Milliseconds(),
			"max_queue_delay_ms": e.maxQueueDelay.Milliseconds(),
			"max_inflight":       e.maxInflight,
			"tokens_range":       []int{e.tokensMin, e.tokensMax},
			// 批处理效应：把当前生效的 TPOT 也报出来，
			// 便于验证"负载升高 → TPOT 变长"这条因果链确实在工作。
			"tpot_batch_threshold": e.tpotBatchThreshold,
			"tpot_batch_slope":     e.tpotBatchSlope,
			"tpot_max_multiple":    e.tpotMaxMultiple,
			"tpot_effective_ms":    e.tpotForCurrentLoad().Milliseconds(),
		})
	case "down":
		e.down.Store(true)
		_, _ = w.Write([]byte("node " + e.nodeID + " is down\n"))
	case "up":
		e.down.Store(false)
		_, _ = w.Write([]byte("node " + e.nodeID + " is up\n"))
	case "reset":
		// 复位统计与并发计数，让下一轮压测从同一状态开始。
		//
		// 为什么必需：对照实验里 Baseline 先跑会把两个实例压到饱和、
		// 累积大量计数与排队状态；紧接着 Gateway 才开始，
		// 于是两者的初始状态不同，测出的差异里混进了"初始状态差"
		// 而不是网关能力差。实测中这一点足以让结论在下述两者之间翻转：
		//
		//	单独跑 Gateway（后端干净）：P99 724ms（优于 Baseline）
		//	紧跟 Baseline 之后跑：      P99 1270ms（劣于 Baseline）
		//
		// 安全约束：只允许在无在途请求时复位。若有请求正在处理，
		// 强行把 inflight 清零会让 OnRequestEnd 的递减把计数变成负数，
		// 而负数会让排队延迟计算出错（表现为"越忙越快"）。
		if cur := e.inflight.Load(); cur != 0 {
			writeJSONError(w, http.StatusConflict,
				fmt.Sprintf("有 %d 个请求在途，拒绝复位（会破坏并发计数）", cur))
			return
		}
		e.completed.Store(0)
		e.failed.Store(0)
		e.rejected.Store(0)
		e.cacheHits.Store(0)
		e.prefixQueries.Store(0)
		// 同时清空前缀缓存本身，而不只是统计。
		//
		// 为什么必须清：消融实验要在"亲和开 / 亲和关"两个面之间比较命中率。
		// 若不清 KV，第二个面开局就白捡了第一个面预热过的前缀，
		// 命中率虚高，两个面不再是独立样本——正是这类残留状态
		// 在过去几轮里多次伪造出"某个机制有效/无效"的结论。
		e.prefixMu.Lock()
		e.prefixLRU = nil
		e.prefixOrder = nil
		e.prefixMu.Unlock()
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"ok":      true,
			"node_id": e.nodeID,
			"note":    "统计与并发计数已复位",
		})
	case "config":
		if v := q.Get("errorRate"); v != "" {
			if f, err := strconv.ParseFloat(v, 64); err == nil {
				e.errorRate = f
			}
		}
		// 注入的状态码：503 用于验证跨节点重试，500 用于验证熔断与错误率。
		if v := q.Get("errorStatus"); v != "" {
			if n, err := strconv.Atoi(v); err == nil && n >= 400 && n <= 599 {
				e.errorStatus = n
			}
		}
		if v := q.Get("baseLatencyMs"); v != "" {
			if n, err := strconv.Atoi(v); err == nil {
				e.baseLatency = time.Duration(n) * time.Millisecond
			}
		}
		if v := q.Get("tpotMs"); v != "" {
			if n, err := strconv.Atoi(v); err == nil {
				e.tpot = time.Duration(n) * time.Millisecond
			}
		}
		if v := q.Get("queueThreshold"); v != "" {
			if n, err := strconv.Atoi(v); err == nil {
				e.queueThreshold = n
			}
		}
		w.Header().Set("Content-Type", "application/json")
		// 返回**全部与曲线形状相关的参数**，而不只是可在线修改的那几个。
		//
		// 为什么必须全暴露：负载扫描的每一点都必须来自同一套后端参数，
		// 否则"速率—延迟"曲线上的各个点根本不可比。而这些参数里
		// queue_threshold / max_inflight / queue_slope 决定拐点位置，
		// 恰恰是启动参数而不是在线可改项——一旦某个实例是被
		// 「不带参数直接启动」的（用代码默认值），曲线就会静默地
		// 变成两套配置拼接出来的假曲线。
		//
		// 实测就踩了这个坑：默认 max_inflight=24、queue_threshold=4，
		// 而文档里记录的是 200 与 16。于是同一张图上，一部分点来自
		// 「40 req/s 就开始 503」的窄容量实例，另一部分来自宽容量实例，
		// 画出的曲线自相矛盾（30 req/s 有失败、70 req/s 反而没有）。
		_ = json.NewEncoder(w).Encode(map[string]any{
			"ok":                      true,
			"node_id":                 e.nodeID,
			"base_latency_ms":         e.baseLatency.Milliseconds(),
			"tpot_ms":                 e.tpot.Milliseconds(),
			"error_rate":              e.errorRate,
			"error_status":            e.errorStatus,
			"queue_threshold":         e.queueThreshold,
			"queue_slope_ms":          e.queueSlope.Milliseconds(),
			"max_queue_delay_ms":      e.maxQueueDelay.Milliseconds(),
			"max_inflight":            e.maxInflight,
			"tpot_batch_threshold":    e.tpotBatchThreshold,
			"tpot_batch_slope":        e.tpotBatchSlope,
			"prefix_cache_capacity":   e.prefixCapacity,
			"prefix_cache_hit_factor": e.prefixHitFactor,
			"tokens_min":              e.tokensMin,
			"tokens_max":              e.tokensMax,
		})
	default:
		writeJSONError(w, http.StatusNotFound, "未知的 admin 操作: "+action)
	}
}

func writeJSONError(w http.ResponseWriter, status int, msg string) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(map[string]any{
		"error": map[string]any{"message": msg, "type": "mock_error"},
	})
}

func main() {
	var (
		addr            = flag.String("addr", "127.0.0.1:9001", "监听地址")
		nodeID          = flag.String("node-id", "mock-1", "节点标识，会写入日志与指标标签")
		modelName       = flag.String("model-name", "mock", "写入 vllm:* 指标 model_name 标签的模型名")
		baseLatencyMs   = flag.Int("base-latency-ms", 120, "首 Token 前的固定时延（毫秒），模拟 prefill 开销")
		tpotMs          = flag.Int("tpot-ms", 8, "每个输出 Token 的耗时（毫秒）")
		tokensMin       = flag.Int("tokens-min", 20, "每次生成的最小 Token 数")
		tokensMax       = flag.Int("tokens-max", 80, "每次生成的最大 Token 数")
		errorRate       = flag.Float64("error-rate", 0, "返回 500 的概率（0~1）")
		overloadRate    = flag.Float64("overload-rate", 0, "返回 429 的概率（0~1）")
		queueThreshold  = flag.Int("queue-threshold", 16, "并发超过该值后开始出现排队延迟")
		queueSlopeMs    = flag.Int("queue-slope-ms", 40, "每超出一个并发增加的排队延迟（毫秒）")
		maxQueueDelayMs = flag.Int("max-queue-delay-ms", 1500, "排队延迟上限（毫秒）。真实引擎不会无界排队")
		maxInflight     = flag.Int("max-inflight", 200, "并发硬上限，超过返回 503（模拟 KV 缓存耗尽后的拒绝）")
		// 批处理对 TPOT 的影响。默认开启，使 TPOT 能真实反映后端负载：
		// 在途 ≤ 6 时 TPOT 恒为 -tpot-ms；之后每多一个在途增加 8%，
		// 上限 4 倍。这两个数与真实 vLLM 在饱和区的量级同阶，
		// 目的是让"后端排队变深 → 每个 Token 变慢"这条因果链可被观测。
		tpotBatchThreshold = flag.Int("tpot-batch-threshold", 6, "在途超过该值后 TPOT 开始随批大小上升（0 表示关闭该效应）")
		tpotBatchSlope     = flag.Float64("tpot-batch-slope", 0.08, "每超出一个在途，TPOT 相对增加的比例")
		tpotMaxMultiple    = flag.Float64("tpot-max-multiple", 4.0, "TPOT 最大放大倍数（上限）")
		// 前缀缓存（KV 复用）。默认开启：这是真实 vLLM 的既有能力
		// （enable_prefix_caching），也是网关侧"前缀亲和"优化的作用对象。
		prefixCapacity  = flag.Int("prefix-cache-capacity", 64, "单实例可记住的前缀数量（0 关闭前缀缓存，用于消融）")
		prefixHitFactor = flag.Float64("prefix-cache-hit-factor", 0.25, "命中前缀缓存后 prefill 延迟的保留比例")
		errorStatus     = flag.Int("error-status", 500, "error-rate 注入时返回的状态码（503 可验证跨节点重试）")
		down            = flag.Bool("down", false, "启动时即处于下线状态（用于故障演练）")
	)
	flag.Parse()

	e := newEngine(*nodeID)
	e.modelName = *modelName
	e.baseLatency = time.Duration(*baseLatencyMs) * time.Millisecond
	e.tpot = time.Duration(*tpotMs) * time.Millisecond
	e.tokensMin = *tokensMin
	e.tokensMax = *tokensMax
	e.errorRate = *errorRate
	e.errorStatus = *errorStatus
	e.overloadErr = *overloadRate
	e.queueThreshold = *queueThreshold
	e.queueSlope = time.Duration(*queueSlopeMs) * time.Millisecond
	e.maxQueueDelay = time.Duration(*maxQueueDelayMs) * time.Millisecond
	e.maxInflight = *maxInflight
	e.tpotBatchThreshold = *tpotBatchThreshold
	e.tpotBatchSlope = *tpotBatchSlope
	e.tpotMaxMultiple = *tpotMaxMultiple
	e.prefixCapacity = *prefixCapacity
	e.prefixHitFactor = *prefixHitFactor
	e.down.Store(*down)

	mux := http.NewServeMux()
	mux.HandleFunc("/v1/chat/completions", e.handleChat)
	mux.HandleFunc("/health", e.handleHealth)
	mux.HandleFunc("/metrics", e.handleMetrics)
	mux.HandleFunc("/admin/", e.handleAdmin)

	srv := &http.Server{
		Addr:    *addr,
		Handler: mux,
		// 不设 WriteTimeout：流式响应需要长时间保持连接。
		ReadHeaderTimeout: 5 * time.Second,
	}

	log.Printf("mock backend 启动 node=%s addr=%s base_latency=%dms tpot=%dms queue_threshold=%d error_rate=%.2f tpot_batch_threshold=%d slope=%.2f",
		*nodeID, *addr, *baseLatencyMs, *tpotMs, *queueThreshold, *errorRate, *tpotBatchThreshold, *tpotBatchSlope)

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	go func() {
		if err := srv.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			log.Fatalf("mock backend 异常退出: %v", err)
		}
	}()

	<-ctx.Done()
	shutdownCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_ = srv.Shutdown(shutdownCtx)
	log.Printf("mock backend 已停止 node=%s", *nodeID)
}
