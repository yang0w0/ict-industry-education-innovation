// --- 模块边界声明 ---
// 本文件属 M14「压测与材料工具」的 loadgen（tools/loadgen/）。
// 契约见 docs/interfaces/tooling.md；只读写本模块目录，不 import internal/*。
//
// 混合输出长度档位（length mix）：为「长短请求分池」测试准备一份**同时包含
// 短、中、长、超长输出**的负载。
//
// 为什么需要它（上一轮负载的缺陷）：
//
//	上一轮压测的全部请求都是同一个 max_tokens（256），于是每条请求的输出长度
//	相同。分池调度的核心命题是「长短请求互相干扰」——短请求关心 TTFT 与队列长度、
//	长请求关心 TPOT 与剩余 Token 预算。单一长度的负载里这两类请求根本不存在，
//	任何分池策略与不做分池都测不出差别。
//
// 为什么档位是「占比 + max_tokens 上限」而不是「目标输出长度」：
//
//	客户端能控制的只有 max_tokens，而它**只能向下截断**（见下）。所以档位能表达的
//	是"这条请求最多允许输出多少"，实际输出长度由后端决定。把这一点写进档位表的
//	语义里，比事后解释"为什么标称长档实际输出很短"要诚实得多。
//
// ⚠️ 与 Mock 的交互（2026-09-26 实测，mock-backend 未改动）：
//
//	services/mock-backend/main.go 的生成长度取
//	    completionTokens = randInt(tokensMin, tokensMax)
//	    if max_tokens > 0 && max_tokens < completionTokens { completionTokens = max_tokens }
//	即 **先随机、后截断**：max_tokens ≥ tokensMax 时完全无效；max_tokens ≤ tokensMin
//	时该档长度被**精确钉住**。实测（-tokens-min 20 -tokens-max 80）：
//	    max_tokens=16  → 20/20 次恒为 16（钉住）
//	    max_tokens=32  → 落在 [20,32]
//	    max_tokens=80  → 落在 [20,80]（与不传 max_tokens 同分布）
//	    max_tokens=1536→ 落在 [20,80]（上限完全不生效）
//	因此「各档实际输出长度可区分」有一个**先决条件**：Mock 的 -tokens-min 必须
//	≥ 最大档的上限。这一条由 mockTokensRange + classifyLengthTier 在实验开始前
//	就查出来并明确报出（-mock-status-url 指向 Mock 的 /admin/status 即可），
//	而不是等跑完一轮再从 completion_tokens 里发现各档混在一起。
package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"sort"
	"strconv"
	"strings"
	"time"
)

// lengthTier 是一个输出长度档位。
type lengthTier struct {
	// Name 是档位名（short / medium / long / xlong，或 -length-config 里的自定义名）。
	Name string
	// Share 是该档在负载里的占比（0~1），由 -length-mix 给出。
	Share float64
	// MaxTokens 是该档每条请求发出的 max_tokens 上限。
	//
	// 它**不是**目标输出长度：客户端只能向下截断（见文件头）。解析顺序是
	// 「-length-mix 内联 > -length-config 文件 > DefaultLengthTiers()」，
	// 三处都不写死进请求构造逻辑（铁律 6：默认值由模块自己的 Default*() 给出）。
	MaxTokens int
}

// 内置档位名。与赛题的分档口径对应：短 <128、中 128~255、长 ≥256、超长独立池。
const (
	lengthTierShort  = "short"
	lengthTierMedium = "medium"
	lengthTierLong   = "long"
	lengthTierXLong  = "xlong"
)

// defaultLengthCeilings 是内置档位表的上限。
//
// 为什么取这几个值：它们落在赛题分档区间之内，且**互不相同**——
// 上限相同的两档在数据上不可区分，等于没有分池。
//
//	short  =   96（< 128，短请求：测 TTFT 与队列长度）
//	medium =  192（128~255，平衡 TTFT 与 TPOT）
//	long   =  384（≥ 256，测 TPOT、剩余 Token、decode 容量）
//	xlong  = 1024（超长：独立实例池或严格 Token 配额；2.7× long，decode 开销显著）
//
// 档位的**占比**不在默认值里：占比由 -length-mix 唯一给出，而 -length-mix 的默认值
// 是空串（未启用）。因此默认值下 loadgen 的行为与引入本功能之前**完全一致**。
var defaultLengthCeilings = map[string]int{
	lengthTierShort:  96,
	lengthTierMedium: 192,
	lengthTierLong:   384,
	lengthTierXLong:  1024,
}

// DefaultLengthTiers 返回内置档位表的只读副本（顺序固定，便于对照）。
//
// 单独抽成 Default*() 构造器（而不是散在解析逻辑里）是铁律 6 的要求：
// 默认值只能由模块自己的 Default*() 给出，且必须能被 -length-config 覆盖。
func DefaultLengthTiers() []lengthTier {
	return []lengthTier{
		{Name: lengthTierShort, MaxTokens: defaultLengthCeilings[lengthTierShort]},
		{Name: lengthTierMedium, MaxTokens: defaultLengthCeilings[lengthTierMedium]},
		{Name: lengthTierLong, MaxTokens: defaultLengthCeilings[lengthTierLong]},
		{Name: lengthTierXLong, MaxTokens: defaultLengthCeilings[lengthTierXLong]},
	}
}

// lengthTierBands 是「档位名 → 赛题口径的输出长度区间」，**只用于自查告警**，
// 不参与请求构造。上限落在区间外时打印告警（例如把 short 的上限设成 300，
// 那一档就不再是短请求了），但不报错——档位名与上限的对应关系最终由实验者决定。
var lengthTierBands = map[string][2]int{
	lengthTierShort:  {0, 127},
	lengthTierMedium: {128, 255},
	lengthTierLong:   {256, 1 << 20},
}

// lengthMix 是解析完成的档位表（只读，可被多个 worker 并发使用）。
type lengthMix struct {
	// Spec 是原始参数文本，写进汇总 JSON，使"这批数据是什么负载构成"自解释。
	Spec string
	// Tiers 按 -length-mix 的书写顺序保留。
	Tiers []lengthTier
	// cum 是累积占比（cum[k] = share[0]+…+share[k]），末项恒为 1。
	cum []float64
}

// tierForIndex 返回第 index 条请求应使用的档位。
//
// 为什么按**序号**而非随机数挑档：
//
//  1. 确定性。轨迹生成必须"同参数两次生成逐字节相同"，而随机挑档会消耗
//     随机数序列——一旦消耗顺序变化，后面所有 Prompt 都会跟着变，
//     "混合长度"与"单一长度"两份轨迹就无法逐条对照了。纯函数挑档不碰 rand，
//     于是**打开长度混合只改变 max_tokens 与档位标记，请求内容与顺序逐条不变**
//     （这是可对照的前提）。
//  2. 占比准确。随机挑档在有限条数下会有 ±几个百分点的抖动，且每次生成都不同；
//     低差异序列（van der Corput）的前缀计数与理想值相差 O(log N)，
//     2400 条规模下每档误差 ≤ 2 条。
//  3. 无状态。多 worker 并发调用不需要锁，闭环/开环/轨迹三条路径共用同一个函数。
func (m *lengthMix) tierForIndex(index int) lengthTier {
	if m == nil || len(m.Tiers) == 0 {
		return lengthTier{}
	}
	u := radicalInverse2(index)
	for k := range m.Tiers {
		if u < m.cum[k] {
			return m.Tiers[k]
		}
	}
	return m.Tiers[len(m.Tiers)-1]
}

// plannedCounts 返回前 n 条请求里各档的条数（与实际挑档同一函数，因此是**计划值**
// 而不是估计值）。
func (m *lengthMix) plannedCounts(n int) map[string]int {
	out := map[string]int{}
	if m == nil || n <= 0 {
		return out
	}
	for i := 0; i < n; i++ {
		out[m.tierForIndex(i).Name]++
	}
	return out
}

// maxCeiling 返回所有档位里最大的 max_tokens。
func (m *lengthMix) maxCeiling() int {
	max := 0
	for _, t := range m.Tiers {
		if t.MaxTokens > max {
			max = t.MaxTokens
		}
	}
	return max
}

// radicalInverse2 返回 index 的 van der Corput 低差异序列值（二进制基数，落在 [0,1)）。
//
// 它给出的序列是 0、1/2、1/4、3/4、1/8、5/8…——既不会连续抽中同一档
// （避免人为制造长请求突发），前缀计数又均匀收敛到目标占比。
func radicalInverse2(index int) float64 {
	if index < 0 {
		index = -index
	}
	u, f := 0.0, 0.5
	for n := index; n > 0; n >>= 1 {
		if n&1 == 1 {
			u += f
		}
		f /= 2
	}
	return u
}

// parseLengthMix 解析 -length-mix 与 -length-config，返回档位表。
//
// spec 语法（每条：name:share 或 name:share:max_tokens，逗号分隔）：
//
//	short:0.3,medium:0.2,long:0.4,xlong:0.1
//	short:0.5:64,long:0.5:512
//
// 空 spec 返回 (nil, nil)：未启用混合长度，调用方一律走历史单长度路径。
//
// 上限解析顺序：内联 > fileCeilings（-length-config 读到的）> defaultLengthCeilings。
// 三处都没有该档位名时报错并列出可用档位名，绝不静默取一个值。
func parseLengthMix(spec string, fileCeilings map[string]int) (*lengthMix, error) {
	spec = strings.TrimSpace(spec)
	if spec == "" {
		return nil, nil
	}

	parts := strings.Split(spec, ",")
	if len(parts) > 8 {
		return nil, fmt.Errorf("-length-mix 最多 8 档，实际 %d 档", len(parts))
	}

	mix := &lengthMix{Spec: spec}
	seen := map[string]bool{}
	sum := 0.0
	for _, raw := range parts {
		item := strings.TrimSpace(raw)
		if item == "" {
			return nil, fmt.Errorf("-length-mix 含空档位（原文 %q），正确形态如 short:0.3,long:0.7", spec)
		}
		fields := strings.Split(item, ":")
		if len(fields) != 2 && len(fields) != 3 {
			return nil, fmt.Errorf("-length-mix 档位 %q 形态错误，应为 name:share 或 name:share:max_tokens", item)
		}

		name := strings.TrimSpace(fields[0])
		if name == "" {
			return nil, fmt.Errorf("-length-mix 档位 %q 缺少档位名", item)
		}
		if seen[name] {
			return nil, fmt.Errorf("-length-mix 档位名 %q 重复", name)
		}
		seen[name] = true

		// 严格解析：Sscanf("%g") 会容忍 "0.3abc" 这类尾随垃圾，
		// 而参数解析"看着像能用"比直接报错危险得多（错一位就是另一种负载构成）。
		share, err := strconv.ParseFloat(strings.TrimSpace(fields[1]), 64)
		if err != nil {
			return nil, fmt.Errorf("-length-mix 档位 %q 的占比 %q 不是数字", name, fields[1])
		}
		if share <= 0 || share > 1 {
			return nil, fmt.Errorf("-length-mix 档位 %q 的占比必须落在 (0,1]，实际为 %v", name, share)
		}

		ceiling := 0
		if len(fields) == 3 {
			ceiling, err = strconv.Atoi(strings.TrimSpace(fields[2]))
			if err != nil {
				return nil, fmt.Errorf("-length-mix 档位 %q 的 max_tokens %q 不是整数", name, fields[2])
			}
		} else if v, ok := fileCeilings[name]; ok {
			ceiling = v
		} else if v, ok := defaultLengthCeilings[name]; ok {
			ceiling = v
		} else {
			return nil, fmt.Errorf("-length-mix 档位 %q 没有可用的 max_tokens：内联未给、"+
				"-length-config 未定义、也不在内置档位表（%s）里。"+
				"请写成 %s:占比:max_tokens 或补进 -length-config",
				name, strings.Join(defaultTierNames(), " / "), name)
		}
		if ceiling < 1 {
			return nil, fmt.Errorf("-length-mix 档位 %q 的 max_tokens 必须 ≥ 1，实际为 %d", name, ceiling)
		}

		mix.Tiers = append(mix.Tiers, lengthTier{Name: name, Share: share, MaxTokens: ceiling})
		sum += share
	}

	// 占比之和必须为 1：其余做法（自动归一化 / 剩下的塞给某一档）都会让
	// "标称占比"与"实际占比"变成两个数——历史口径里已经吃过一次这个亏。
	if diff := sum - 1.0; diff > 1e-6 || diff < -1e-6 {
		return nil, fmt.Errorf("-length-mix 各档占比之和必须为 1，实际为 %.6f（原文 %q）", sum, spec)
	}

	// 上限必须两两不同：上限相同的两档在实际数据里不可区分，等于没有分池。
	byCeiling := map[int]string{}
	for _, t := range mix.Tiers {
		if prev, ok := byCeiling[t.MaxTokens]; ok {
			return nil, fmt.Errorf("档位 %q 与 %q 的 max_tokens 相同（%d）：上限相同的两档在实际数据里不可区分，"+
				"无法用于长短分池对照", prev, t.Name, t.MaxTokens)
		}
		byCeiling[t.MaxTokens] = t.Name
	}

	mix.cum = make([]float64, len(mix.Tiers))
	acc := 0.0
	for k, t := range mix.Tiers {
		acc += t.Share
		mix.cum[k] = acc
	}
	mix.cum[len(mix.cum)-1] = 1 // 抹掉浮点尾差，保证末档一定被覆盖
	return mix, nil
}

// defaultTierNames 返回内置档位名（错误信息与自查打印用）。
func defaultTierNames() []string {
	out := make([]string, 0, len(defaultLengthCeilings))
	for _, t := range DefaultLengthTiers() {
		out = append(out, t.Name)
	}
	return out
}

// lengthConfigFile 是 -length-config 的文件结构。
//
// 用 JSON 而不是 YAML：本模块不得 import internal/*（禁止事项 1），
// 也刻意不引入 YAML 依赖（禁止事项 6），标准库即可解析。
type lengthConfigFile struct {
	Tiers []struct {
		Name      string `json:"name"`
		MaxTokens int    `json:"max_tokens"`
	} `json:"tiers"`
}

// loadLengthCeilings 读入 -length-config 给出的「档位名 → max_tokens」。
// path 为空时返回 nil（全部走内置档位表）。
func loadLengthCeilings(path string) (map[string]int, error) {
	if strings.TrimSpace(path) == "" {
		return nil, nil
	}
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, fmt.Errorf("读 -length-config 失败: %w", err)
	}
	var doc lengthConfigFile
	if err := json.Unmarshal(data, &doc); err != nil {
		return nil, fmt.Errorf("-length-config %s 解析失败（应为 {\"tiers\":[{\"name\":\"short\",\"max_tokens\":96}]}）: %w", path, err)
	}
	out := map[string]int{}
	for _, t := range doc.Tiers {
		name := strings.TrimSpace(t.Name)
		if name == "" {
			return nil, fmt.Errorf("-length-config %s 里有档位缺 name", path)
		}
		if t.MaxTokens < 1 {
			return nil, fmt.Errorf("-length-config %s 的档位 %q 的 max_tokens 必须 ≥ 1，实际为 %d", path, name, t.MaxTokens)
		}
		out[name] = t.MaxTokens
	}
	if len(out) == 0 {
		return nil, fmt.Errorf("-length-config %s 的 tiers 为空", path)
	}
	return out, nil
}

// --- 与 Mock 的兼容性预检 ---

// mockTokensRange 从 Mock 的 /admin/status 读出它**实际**的输出长度区间。
//
// 只读一个 GET，不发任何推理请求：这一步是"实验开始前的体检"，
// 不是压测的一部分。取不到时返回错误，由调用方打印"未探测"而不是猜一个值。
func mockTokensRange(baseURL string, timeout time.Duration) (int, int, error) {
	url := strings.TrimRight(strings.TrimSpace(baseURL), "/")
	if url == "" {
		return 0, 0, fmt.Errorf("未提供 -mock-status-url")
	}
	if !strings.HasSuffix(url, "/admin/status") {
		url += "/admin/status"
	}
	client := &http.Client{Timeout: timeout}
	resp, err := client.Get(url)
	if err != nil {
		return 0, 0, err
	}
	defer func() { _ = resp.Body.Close() }()
	if resp.StatusCode != http.StatusOK {
		return 0, 0, fmt.Errorf("%s 返回 HTTP %d", url, resp.StatusCode)
	}
	var doc struct {
		TokensRange []int `json:"tokens_range"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&doc); err != nil {
		return 0, 0, fmt.Errorf("%s 响应解析失败（该地址可能不是 mock-backend）: %w", url, err)
	}
	if len(doc.TokensRange) != 2 {
		return 0, 0, fmt.Errorf("%s 响应里没有 tokens_range（该地址可能不是 mock-backend）", url)
	}
	return doc.TokensRange[0], doc.TokensRange[1], nil
}

// lengthTierVerdict 描述某一档在给定 Mock 参数下的**实际**输出长度行为。
type lengthTierVerdict struct {
	Tier string
	// Ceiling 是该档发出的 max_tokens。
	Ceiling int
	// Kind 取 pinned / capped / inert：
	//   pinned —— 上限 ≤ Mock 的 tokens-min，实际长度恒等于上限（该档完全受控）；
	//   capped —— 上限落在 tokens 区间内部，实际长度 = min(随机长度, 上限)，档内仍随机；
	//   inert  —— 上限 > Mock 的 tokens-max，**上限完全不生效**，只剩随机长度。
	Kind string
	// Lo/Hi 是实际长度的可能区间，Expect 是其期望值（均匀分布下精确计算）。
	Lo, Hi int
	Expect float64
}

// classifyLengthTier 按 Mock 的 (tokensMin, tokensMax) 与档位上限算出实际长度行为。
//
// 推导依据是 mock-backend 的实际实现（本模块只读它、不改它）：
//
//	T = randInt(tokensMin, tokensMax);  actual = min(T, ceiling)
//
// 因此：
//
//	ceiling ≤ tokensMin        → actual 恒为 ceiling（min(T,·) 恒取 ceiling）
//	tokensMin < ceiling ≤ max  → actual = min(T,ceiling)，期望按整数均匀分布求和
//	ceiling > tokensMax        → actual = T，上限无效
func classifyLengthTier(tokensMin, tokensMax, ceiling int) lengthTierVerdict {
	v := lengthTierVerdict{Tier: "", Ceiling: ceiling, Kind: "pinned"}
	if tokensMax < tokensMin {
		tokensMax = tokensMin
	}
	switch {
	case ceiling <= tokensMin:
		v.Kind = "pinned"
		v.Lo, v.Hi = ceiling, ceiling
		v.Expect = float64(ceiling)
	case ceiling > tokensMax:
		v.Kind = "inert"
		v.Lo, v.Hi = tokensMin, tokensMax
		v.Expect = float64(tokensMin+tokensMax) / 2
	default:
		v.Kind = "capped"
		v.Lo, v.Hi = tokensMin, ceiling
		sum := 0
		for t := tokensMin; t <= tokensMax; t++ {
			if t < ceiling {
				sum += t
			} else {
				sum += ceiling
			}
		}
		v.Expect = float64(sum) / float64(tokensMax-tokensMin+1)
	}
	return v
}

// printLengthMixPlan 打印档位表与自查（启用混合长度时必打印，不受 -quiet 影响：
// 这是"这批负载是什么构成"的唯一出处，被静默掉会让报告说不清分母）。
func printLengthMixPlan(cfg Config, planned int) {
	mix := cfg.LengthMix
	if mix == nil {
		return
	}
	fmt.Printf("\n--- 混合输出长度档位（-length-mix %s）---\n", mix.Spec)
	if planned > 0 {
		counts := mix.plannedCounts(planned)
		fmt.Printf("  %-8s %-8s %-10s %-10s %-8s %s\n", "档位", "占比", "max_tokens", "计划条数", "实际占比", "赛题口径")
		for _, t := range mix.Tiers {
			band := "超长（独立池 / 严格 Token 配额）"
			if b, ok := lengthTierBands[t.Name]; ok {
				if b[1] >= 1<<20 {
					band = fmt.Sprintf("≥ %d", b[0])
				} else {
					band = fmt.Sprintf("%d ~ %d", b[0], b[1])
				}
			}
			share := 0.0
			if planned > 0 {
				share = float64(counts[t.Name]) / float64(planned) * 100
			}
			fmt.Printf("  %-8s %7.1f%% %-10d %-10d %7.2f%% %s\n",
				t.Name, t.Share*100, t.MaxTokens, counts[t.Name], share, band)
		}
	} else {
		for _, t := range mix.Tiers {
			fmt.Printf("  %-8s %7.1f%%  max_tokens=%d\n", t.Name, t.Share*100, t.MaxTokens)
		}
	}
	for _, t := range mix.Tiers {
		b, ok := lengthTierBands[t.Name]
		if !ok {
			continue
		}
		if t.MaxTokens < b[0] || t.MaxTokens > b[1] {
			fmt.Printf("  ⚠️ 档位 %s 的 max_tokens=%d 不在赛题口径 %d~%d 内：这一档的名字与实际长度已经对不上，"+
				"按档统计的解释需要相应调整。\n", t.Name, t.MaxTokens, b[0], b[1])
		}
	}
	fmt.Printf("  说明：档位只决定每条请求发出的 max_tokens 上限；客户端**只能向下截断**，" +
		"实际输出长度还取决于后端的 -tokens-min/-tokens-max。\n")
}

// probeLengthMixAgainstMock 探测 Mock 的实际 token 区间，并判定各档能否被区分。
//
// 这一步的价值：把"长短请求分池"实验的前提条件变成**实验前**就能看到的一行结论。
// 若不查，-tokens-min 太低的 Mock 会让四档全部塌缩成同一个分布（实测：
// -tokens-min 20 -tokens-max 80 时 max_tokens=96/192/384/1536 的输出长度完全同分布），
// 而 CSV 里的 length_tier 列仍然写着 four 档——那是最坏的一类假数据：
// 看起来分了池，实际上没有。
func probeLengthMixAgainstMock(cfg Config) {
	mix := cfg.LengthMix
	if mix == nil || strings.TrimSpace(cfg.MockStatusURL) == "" {
		return
	}
	fmt.Printf("\n--- Mock 长度可控性预检（-mock-status-url %s）---\n", cfg.MockStatusURL)
	tokensMin, tokensMax, err := mockTokensRange(cfg.MockStatusURL, 3*time.Second)
	if err != nil {
		fmt.Printf("  ⚠️ 无法探测后端 token 区间：%v\n", err)
		fmt.Printf("     各档实际输出长度是否可区分**未经验证**；请确认 -mock-status-url 指向 mock-backend 的地址。\n")
		return
	}
	fmt.Printf("  后端实际输出长度区间：tokens_min=%d  tokens_max=%d\n", tokensMin, tokensMax)

	verdicts := make([]lengthTierVerdict, 0, len(mix.Tiers))
	allPinned := true
	for _, t := range mix.Tiers {
		v := classifyLengthTier(tokensMin, tokensMax, t.MaxTokens)
		v.Tier = t.Name
		verdicts = append(verdicts, v)
		if v.Kind != "pinned" {
			allPinned = false
		}
	}
	fmt.Printf("  %-8s %-10s %-8s %-14s %-10s %s\n", "档位", "上限", "行为", "实际长度区间", "期望长度", "含义")
	for _, v := range verdicts {
		meaning := map[string]string{
			"pinned": "上限生效，长度被精确钉住",
			"capped": "上限生效但档内仍随机",
			"inert":  "上限**完全不生效**，长度由 Mock 的区间决定",
		}[v.Kind]
		fmt.Printf("  %-8s %-10d %-8s %-14s %-10.1f %s\n",
			v.Tier, v.Ceiling, v.Kind, fmt.Sprintf("[%d,%d]", v.Lo, v.Hi), v.Expect, meaning)
	}

	// 两两区间是否重叠 = 各档在数据上能不能被分开。
	overlap := []string{}
	for i := 0; i < len(verdicts); i++ {
		for j := i + 1; j < len(verdicts); j++ {
			a, b := verdicts[i], verdicts[j]
			if a.Lo <= b.Hi && b.Lo <= a.Hi {
				overlap = append(overlap, fmt.Sprintf("%s↔%s", a.Tier, b.Tier))
			}
		}
	}

	switch {
	case allPinned:
		fmt.Printf("  → 通过：各档实际输出长度恒等于各自上限，四档两两可区分。\n")
	case len(overlap) == 0:
		fmt.Printf("  → 区间不重叠，各档可区分，但档内长度仍随机（指望" +
			"「短档就是 96」的判定不成立）。\n")
	default:
		fmt.Printf("  → ⚠️ 有档位的实际长度区间重叠（%s）：这些档位在数据上**无法区分**，"+
			"按档统计的分母不成立。\n", strings.Join(overlap, "、"))
		maxC := mix.maxCeiling()
		if maxC > tokensMin {
			fmt.Printf("     建议把 Mock 的 tokens-min 提到 ≥ 最大档上限（本表为 %d），例如 "+
				"mock-backend -tokens-min %d -tokens-max %d（与上一轮 min=max=256 同形态）："+
				"上限 ≤ tokens-min 时实际长度恒等于该档上限。\n",
				maxC, maxC, maxC)
		}
	}
}

// lengthMixFromTrace 从轨迹里**还原**档位表。
//
// 为什么回放路径需要它：档位信息随轨迹一起落盘（`length_tier` + 逐条 `max_tokens`），
// 而回放命令通常只写 `-trace <file>`、不再重复 `-length-mix`。若按命令行的
// （空的）档位表汇总，按档统计就会静默变成空表——"跑了混合长度却没有任何按档数据"
// 是比报错更坏的失败形态。因此轨迹本身就是契约：档位从轨迹还原。
//
// 占比取轨迹里**计量段**各档的条数占比（这是这批负载的真实构成）；
// 上限取该档记录里的 `max_tokens`。返回 nil 表示这份轨迹没有档位信息
// （旧轨迹文件或未启用混合长度），此时一切保持原样。
func lengthMixFromTrace(recs []TraceRecord) *lengthMix {
	order := []string{}
	ceilings := map[string]int{}
	counts := map[string]int{}
	total := 0
	// 先按计量段统计；若整份轨迹都是预热，再退回全量统计。
	count := func(warmupOnly bool) {
		for _, r := range recs {
			if r.LengthTier == "" {
				continue
			}
			if warmupOnly && !r.Warmup {
				continue
			}
			if !warmupOnly && r.Warmup {
				continue
			}
			if _, ok := ceilings[r.LengthTier]; !ok {
				order = append(order, r.LengthTier)
			}
			ceilings[r.LengthTier] = r.MaxTokens
			counts[r.LengthTier]++
			total++
		}
	}
	count(false)
	if total == 0 {
		order, ceilings, counts, total = nil, map[string]int{}, map[string]int{}, 0
		count(true)
	}
	if total == 0 || len(order) == 0 {
		return nil
	}

	mix := &lengthMix{Tiers: make([]lengthTier, 0, len(order))}
	for _, name := range order {
		mix.Tiers = append(mix.Tiers, lengthTier{
			Name:      name,
			Share:     float64(counts[name]) / float64(total),
			MaxTokens: ceilings[name],
		})
		// 同一档出现多个上限说明轨迹与档位表不同源，如实报出来而不是取最后一个。
		for _, r := range recs {
			if r.LengthTier == name && r.MaxTokens != ceilings[name] {
				fmt.Printf("[trace] ⚠️ 档位 %s 在轨迹里出现了多个 max_tokens（%d 与 %d）："+
					"按档统计的上限含义不唯一，请检查轨迹生成参数。\n", name, ceilings[name], r.MaxTokens)
				break
			}
		}
	}
	mix.cum = make([]float64, len(mix.Tiers))
	acc := 0.0
	for k, t := range mix.Tiers {
		acc += t.Share
		mix.cum[k] = acc
	}
	mix.cum[len(mix.cum)-1] = 1

	specs := make([]string, 0, len(mix.Tiers))
	for _, t := range mix.Tiers {
		specs = append(specs, fmt.Sprintf("%s:%.4f:%d", t.Name, t.Share, t.MaxTokens))
	}
	mix.Spec = "from-trace(" + strings.Join(specs, ",") + ")"
	return mix
}

// lengthCeilingList 返回各档上限的简明清单（打印用，如 "short=96, medium=192"）。
func lengthCeilingList(mix *lengthMix) string {
	if mix == nil {
		return ""
	}
	parts := make([]string, 0, len(mix.Tiers))
	for _, t := range mix.Tiers {
		parts = append(parts, fmt.Sprintf("%s=%d", t.Name, t.MaxTokens))
	}
	return strings.Join(parts, ", ")
}

// lengthAcc 是 summarize 内部按长度档位分桶的累加器。
type lengthAcc struct {
	completion []float64
	ttft       []float64
	tpot       []float64
	ceiling    int
}

// auditLengthMix 对**已生成**的轨迹做长度档位自查，并打印按档统计的分母。
//
// 三项：① 各档的计划条数与实际占比（占比写错一个数就会让"长请求占 40%"
// 这句话站不住）；② 各档发出的 max_tokens 是否与档位表一致（轨迹是契约，
// 不能出现"表里写 384、轨迹里发 512"）；③ 预热段与计量段各自的档位分布
// （预热段的档位构成若与计量段不同，"两面预热一致"的既有前提仍成立，
// 但按档统计时必须只数计量段）。
func auditLengthMix(cfg Config, recs []TraceRecord) {
	mix := cfg.LengthMix
	if mix == nil || len(recs) == 0 {
		return
	}

	counts := map[string]int{}
	countsMeasured := map[string]int{}
	mismatch := 0
	firstMismatch := ""
	measured := 0
	for _, r := range recs {
		counts[r.LengthTier]++
		if !r.Warmup {
			countsMeasured[r.LengthTier]++
			measured++
		}
		want := 0
		for _, t := range mix.Tiers {
			if t.Name == r.LengthTier {
				want = t.MaxTokens
				break
			}
		}
		if want != r.MaxTokens {
			mismatch++
			if firstMismatch == "" {
				firstMismatch = fmt.Sprintf("i=%d 档位=%q max_tokens=%d（档位表=%d）", r.I, r.LengthTier, r.MaxTokens, want)
			}
		}
	}

	fmt.Printf("[trace] 长度档位自查: 档位表 %s\n", mix.Spec)
	fmt.Printf("[trace]   %-8s %-9s %-11s %-11s %-11s %s\n", "档位", "计划占比", "max_tokens", "全轨迹条数", "计量段条数", "计量段实际占比")
	for _, t := range mix.Tiers {
		share := 0.0
		if measured > 0 {
			share = float64(countsMeasured[t.Name]) / float64(measured) * 100
		}
		fmt.Printf("[trace]   %-8s %7.1f%% %-11d %-11d %-11d %.2f%%\n",
			t.Name, t.Share*100, t.MaxTokens, counts[t.Name], countsMeasured[t.Name], share)
	}
	if mismatch == 0 {
		fmt.Printf("[trace] 档位一致性自查: max_tokens 与档位表逐条一致 → 通过\n")
	} else {
		fmt.Printf("[trace] ⚠️ 有 %d 条记录的 max_tokens 与档位表不一致（首个：%s）——"+
			"轨迹与档位表必须同源，否则按档统计的分母说不清。\n", mismatch, firstMismatch)
	}
	fmt.Printf("[trace]    说明: 档位只决定 max_tokens 上限，客户端**只能向下截断**；" +
		"实际输出长度由后端决定（用 -mock-status-url 可在发压前查出各档能否被区分）。\n")
}

// summarizeLengthTiers 按档汇总实测输出长度与延迟。
//
// 判据说明：`Pinned` 表示该档实测的 completion_tokens **恒等于**发出的 max_tokens，
// 也就是"这一档的长度确实被钉住了"。它由数据本身判定，不依赖任何关于 Mock 的假设。
func summarizeLengthTiers(mix *lengthMix, accs map[string]*lengthAcc) map[string]LengthStat {
	out := map[string]LengthStat{}
	if mix == nil {
		return out
	}
	for _, t := range mix.Tiers {
		acc := accs[t.Name]
		st := LengthStat{Tier: t.Name, Share: t.Share, Ceiling: t.MaxTokens}
		if acc == nil {
			out[t.Name] = st
			continue
		}
		st.Count = len(acc.completion)
		if st.Count > 0 {
			st.CompletionMin = int(percentile(acc.completion, 0))
			st.CompletionP50 = int(percentile(acc.completion, 50))
			st.CompletionP95 = int(percentile(acc.completion, 95))
			st.CompletionMax = int(percentile(acc.completion, 100))
			st.CompletionMean = mean(acc.completion)
			st.Pinned = st.CompletionMin == t.MaxTokens && st.CompletionMax == t.MaxTokens
		}
		st.TTFTP50 = percentile(acc.ttft, 50)
		st.TTFTP99 = percentile(acc.ttft, 99)
		st.TPOTMean = mean(acc.tpot)
		st.TPOTCount = len(acc.tpot)
		out[t.Name] = st
	}
	return out
}

// sortedLengthTierNames 按档位表顺序返回档位名（打印用，避免 map 顺序随机）。
func sortedLengthTierNames(mix *lengthMix) []string {
	if mix == nil {
		return nil
	}
	out := make([]string, 0, len(mix.Tiers))
	for _, t := range mix.Tiers {
		out = append(out, t.Name)
	}
	return out
}

// lengthDistinct 判定"各档实测输出长度是否两两不重叠"。
//
// 重叠意味着两个档位在数据上分不开——那按档统计出来的 TTFT/TPOT 差异
// 就不是"长档 vs 短档"的差异，报告里不能说成分池效果。
func lengthDistinct(mix *lengthMix, stats map[string]LengthStat) (bool, []string) {
	names := sortedLengthTierNames(mix)
	overlap := []string{}
	for i := 0; i < len(names); i++ {
		a, ok := stats[names[i]]
		if !ok || a.Count == 0 {
			continue
		}
		for j := i + 1; j < len(names); j++ {
			b, ok := stats[names[j]]
			if !ok || b.Count == 0 {
				continue
			}
			if a.CompletionMin <= b.CompletionMax && b.CompletionMin <= a.CompletionMax {
				overlap = append(overlap, names[i]+"↔"+names[j])
			}
		}
	}
	sort.Strings(overlap)
	return len(overlap) == 0, overlap
}
