// --- 模块边界声明 ---
// 模块: M14 压测与材料工具 (tools/)
// 职责: 对独立 ECHO-32 holdout 数据集执行 HTTP 黑盒验收；不 import internal 包。
// 接口文档: docs/interfaces/tooling.md
// ---
package main

import (
	"bufio"
	"bytes"
	"encoding/csv"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"math"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"time"
)

// sample 是数据集的一行。
//
// 前四个字段是**既有契约**（2026-09-23 冻结），后九个是 2026-09-25 重建数据集时
// 追加的标注字段。追加字段全部可缺省：legacy 数据集（echo32-acceptance-legacy.jsonl）
// 只有前四个字段，仍必须能被本工具正常读取，因此解析时不得把它们当作必填。
type sample struct {
	ID            string           `json:"id"`
	Phase         string           `json:"phase"` // seed or query
	ExpectedL3Hit bool             `json:"expected_l3_hit"`
	Messages      []map[string]any `json:"messages"`

	IntentID         string            `json:"intent_id,omitempty"`
	PairID           string            `json:"pair_id,omitempty"`
	Category         string            `json:"category,omitempty"`
	Split            string            `json:"split,omitempty"`
	Variant          string            `json:"variant,omitempty"`
	SlotKey          string            `json:"slot_key,omitempty"`
	Slots            map[string]string `json:"slots,omitempty"`
	ExpectedAnswerID string            `json:"expected_answer_id,omitempty"`
	ConfusableWith   string            `json:"confusable_with,omitempty"`
	Mutation         string            `json:"mutation,omitempty"`
}

type result struct {
	ID              string `json:"id"`
	Phase           string `json:"phase"`
	ExpectedL3Hit   bool   `json:"expected_l3_hit"`
	Variant         string `json:"variant,omitempty"`
	Category        string `json:"category,omitempty"`
	Split           string `json:"split,omitempty"`
	IntentID        string `json:"intent_id,omitempty"`
	ExpectedAnswer  string `json:"expected_answer_id,omitempty"`
	Status          int    `json:"status"`
	Layer           string `json:"layer"`
	SemanticQueryMS int64  `json:"semantic_query_ms"`
	TotalMS         int64  `json:"total_ms"`
	Error           string `json:"error,omitempty"`
}

// confusion 是一组样本上的混淆矩阵。判定口径：
//
//	命中（got = true）  = 响应头 X-Cache-Layer 为 L3
//	期望命中（want）     = expected_l3_hit
//
// 四象限里 FP 是最严重的一格：它意味着网关把「另一个问题的答案」返回给了用户。
type confusion struct {
	Queries            int     `json:"queries"`
	ExpectedHitQueries int     `json:"expected_hit_queries"`
	SemanticHits       int     `json:"semantic_hits"`
	TruePositive       int     `json:"true_positive"`
	FalsePositive      int     `json:"false_positive"`
	FalseNegative      int     `json:"false_negative"`
	TrueNegative       int     `json:"true_negative"`
	Recall             float64 `json:"recall"`
	FPR                float64 `json:"fpr"`
}

func (c *confusion) finish() {
	if c.ExpectedHitQueries > 0 {
		c.Recall = float64(c.TruePositive) / float64(c.ExpectedHitQueries)
	}
	if negatives := c.FalsePositive + c.TrueNegative; negatives > 0 {
		c.FPR = float64(c.FalsePositive) / float64(negatives)
	}
}

func (c *confusion) observe(expectedHit, gotHit bool) {
	c.Queries++
	if expectedHit {
		c.ExpectedHitQueries++
	}
	if gotHit {
		c.SemanticHits++
	}
	switch {
	case expectedHit && gotHit:
		c.TruePositive++
	case !expectedHit && gotHit:
		c.FalsePositive++
	case expectedHit && !gotHit:
		c.FalseNegative++
	default:
		c.TrueNegative++
	}
}

type report struct {
	GeneratedAt         string  `json:"generated_at"`
	Dataset             string  `json:"dataset"`
	Target              string  `json:"target"`
	Baseline            string  `json:"baseline,omitempty"`
	Split               string  `json:"split"`
	DatasetRows         int     `json:"dataset_rows"`
	Seeds               int     `json:"seeds"`
	Queries             int     `json:"queries"`
	ExpectedHitQueries  int     `json:"expected_hit_queries"`
	SemanticHits        int     `json:"semantic_hits"`
	TruePositiveHits    int     `json:"true_positive_hits"`
	FalsePositiveHits   int     `json:"false_positive_hits"`
	FalseNegativeHits   int     `json:"false_negative_hits"`
	TrueNegativeHits    int     `json:"true_negative_hits"`
	Recall              float64 `json:"recall"`
	Precision           float64 `json:"precision"`
	FalseHitRate        float64 `json:"false_hit_rate"`
	FPR                 float64 `json:"fpr"`
	QueryP95MS          int64   `json:"query_p95_ms"`
	NetBenefitMS        int64   `json:"net_benefit_ms,omitempty"`
	NetBenefitAvailable bool    `json:"net_benefit_available"`

	// 分组统计只在数据集带 category / variant 标注时才有内容（legacy 数据集为空）。
	ByCategory map[string]confusion `json:"by_category,omitempty"`
	ByVariant  map[string]confusion `json:"by_variant,omitempty"`

	Passed         bool     `json:"passed"`
	FailureReasons []string `json:"failure_reasons,omitempty"`
}

func main() {
	target := flag.String("url", "", "启用 L3 的网关 /v1/chat/completions 地址")
	baseline := flag.String("baseline-url", "", "关闭 L3 的冷态对照网关地址（可选；提供后才计算净收益）")
	key := flag.String("key", "sk-dev-local-only", "API Key")
	model := flag.String("model", "", "OpenAI 对外模型名")
	dataset := flag.String("dataset", "", "独立 JSONL 数据集绝对路径")
	out := flag.String("out-dir", "", "验收结果目录，必须为绝对路径")
	split := flag.String("split", "all", "只回放该划分：all | calibration | test（校准集与测试集必须分两轮跑）")
	validateOnly := flag.Bool("validate-only", false, "只解析数据集并打印统计，不发起任何 HTTP 请求，也不需要 -url/-model/-out-dir")
	profileWait := flag.Duration("profile-wait", 100*time.Millisecond, "每个 seed 后等待异步 profile 的时间")
	minPrecision := flag.Float64("min-precision", 0.99, "最低语义命中精度")
	minRecall := flag.Float64("min-recall", 0.75, "最低改写召回率（期望命中的 query 中实际命中的比例）")
	maxFalseHitRate := flag.Float64("max-false-hit-rate", 0, "最大错误 L3 命中率")
	maxP95 := flag.Int64("max-query-p95-ms", 80, "语义查询 P95 最大开销（ms）")
	minNetBenefit := flag.Int64("min-net-benefit-ms", 1, "总净收益最小值（ms；需 baseline-url）")
	flag.Parse()

	if *dataset == "" {
		fail("-dataset 为必填")
	}
	if !filepath.IsAbs(*dataset) {
		fail("-dataset 必须为绝对路径")
	}
	if *split != "all" && *split != "calibration" && *split != "test" {
		fail("-split 只能是 all / calibration / test")
	}

	samples, err := load(*dataset)
	if err != nil {
		fail(err.Error())
	}
	samples, err = filterSplit(samples, *split)
	if err != nil {
		fail(err.Error())
	}

	if *validateOnly {
		printDatasetSummary(*dataset, *split, samples)
		return
	}

	if *target == "" || *model == "" || *out == "" {
		fail("-url、-model、-out-dir 均为必填（只校验数据集请用 -validate-only）")
	}
	if !filepath.IsAbs(*out) {
		fail("-out-dir 必须为绝对路径")
	}
	if *profileWait < 0 || *minPrecision < 0 || *minPrecision > 1 || *minRecall < 0 || *minRecall > 1 ||
		*maxFalseHitRate < 0 || *maxFalseHitRate > 1 || *maxP95 <= 0 {
		fail("验收阈值非法")
	}
	if err := os.MkdirAll(*out, 0o755); err != nil {
		fail(err.Error())
	}

	targetResults := run(*target, *key, *model, samples, *profileWait)
	var baselineResults []result
	if *baseline != "" {
		baselineResults = run(*baseline, *key, *model, samples, 0)
	}
	rep := assess(*dataset, *target, *baseline, *split, samples, targetResults, baselineResults,
		*minPrecision, *minRecall, *maxFalseHitRate, *maxP95, *minNetBenefit)
	if err := write(*out, rep, targetResults, baselineResults); err != nil {
		fail(err.Error())
	}
	b, _ := json.MarshalIndent(rep, "", "  ")
	fmt.Println(string(b))
	if !rep.Passed {
		os.Exit(1)
	}
}

func load(path string) ([]sample, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	var out []sample
	scanner := bufio.NewScanner(f)
	scanner.Buffer(make([]byte, 1024), 1<<20)
	for line := 1; scanner.Scan(); line++ {
		if strings.TrimSpace(scanner.Text()) == "" {
			return nil, fmt.Errorf("数据集第 %d 行是空行", line)
		}
		var s sample
		if err := json.Unmarshal(scanner.Bytes(), &s); err != nil {
			return nil, fmt.Errorf("数据集第 %d 行: %w", line, err)
		}
		if s.ID == "" || (s.Phase != "seed" && s.Phase != "query") || len(s.Messages) == 0 {
			return nil, fmt.Errorf("数据集第 %d 行字段非法", line)
		}
		out = append(out, s)
	}
	if err := scanner.Err(); err != nil {
		return nil, err
	}
	if len(out) == 0 {
		return nil, errors.New("数据集为空")
	}
	return out, nil
}

// filterSplit 按 split 标注筛选样本。
//
// 注意它**不会**把 seed 行跨划分补进来：校准集与测试集必须各自建库、各自回放。
// 若数据集没有任何行带 split 标注（legacy 数据集），只允许 -split all。
func filterSplit(samples []sample, split string) ([]sample, error) {
	if split == "all" {
		return samples, nil
	}
	tagged := 0
	out := make([]sample, 0, len(samples))
	for _, s := range samples {
		if s.Split != "" {
			tagged++
		}
		if s.Split == split {
			out = append(out, s)
		}
	}
	if tagged == 0 {
		return nil, fmt.Errorf("数据集没有任何 split 标注，无法按 -split=%s 筛选（legacy 数据集只支持 -split all）", split)
	}
	if len(out) == 0 {
		return nil, fmt.Errorf("数据集里没有 split=%s 的样本", split)
	}
	return out, nil
}

func printDatasetSummary(path, split string, samples []sample) {
	byPhase := map[string]int{}
	byVariant := map[string]int{}
	bySplit := map[string]int{}
	byCategory := map[string]int{}
	seeds, queries, expectedHits := 0, 0, 0
	for _, s := range samples {
		byPhase[s.Phase]++
		if s.Variant != "" {
			byVariant[s.Variant]++
		}
		if s.Split != "" {
			bySplit[s.Split]++
		}
		if s.Category != "" {
			byCategory[s.Category]++
		}
		if s.Phase == "seed" {
			seeds++
			continue
		}
		queries++
		if s.ExpectedL3Hit {
			expectedHits++
		}
	}
	fmt.Printf("数据集: %s\n", path)
	fmt.Printf("筛选  : -split=%s\n", split)
	fmt.Printf("可读行数: %d（seed %d，query %d）\n", len(samples), seeds, queries)
	fmt.Printf("query 中期望命中 %d，期望不命中 %d\n", expectedHits, queries-expectedHits)
	fmt.Printf("phase   : %s\n", formatCounts(byPhase))
	if len(byVariant) > 0 {
		fmt.Printf("variant : %s\n", formatCounts(byVariant))
		fmt.Printf("split   : %s\n", formatCounts(bySplit))
		fmt.Printf("category: %s\n", formatCounts(byCategory))
	} else {
		fmt.Println("variant/split/category: 该数据集没有这些标注字段（属于 legacy 格式，本工具仍可正常读取）")
	}
	fmt.Println("结论: 数据集可被 tools/semantic-eval 正常解析")
}

func formatCounts(counts map[string]int) string {
	keys := make([]string, 0, len(counts))
	for k := range counts {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	parts := make([]string, 0, len(keys))
	for _, k := range keys {
		parts = append(parts, fmt.Sprintf("%s=%d", k, counts[k]))
	}
	return strings.Join(parts, ", ")
}

func run(url, key, model string, samples []sample, profileWait time.Duration) []result {
	client := &http.Client{Timeout: 90 * time.Second}
	results := make([]result, 0, len(samples))
	for _, s := range samples {
		body, _ := json.Marshal(map[string]any{"model": model, "messages": s.Messages, "temperature": 0, "max_tokens": 64})
		started := time.Now()
		req, err := http.NewRequest(http.MethodPost, url, bytes.NewReader(body))
		if err != nil {
			results = append(results, result{ID: s.ID, Phase: s.Phase, ExpectedL3Hit: s.ExpectedL3Hit, Error: err.Error()})
			continue
		}
		req.Header.Set("Content-Type", "application/json")
		req.Header.Set("Authorization", "Bearer "+key)
		resp, err := client.Do(req)
		r := result{
			ID:             s.ID,
			Phase:          s.Phase,
			ExpectedL3Hit:  s.ExpectedL3Hit,
			Variant:        s.Variant,
			Category:       s.Category,
			Split:          s.Split,
			IntentID:       s.IntentID,
			ExpectedAnswer: s.ExpectedAnswerID,
		}
		if err != nil {
			r.Error = err.Error()
		} else {
			r.Status = resp.StatusCode
			r.Layer = resp.Header.Get("X-Cache-Layer")
			r.SemanticQueryMS, _ = strconv.ParseInt(resp.Header.Get("X-Semantic-Query-Ms"), 10, 64)
			_, _ = io.Copy(io.Discard, resp.Body)
			_ = resp.Body.Close()
		}
		r.TotalMS = time.Since(started).Milliseconds()
		results = append(results, r)
		if s.Phase == "seed" && profileWait > 0 {
			time.Sleep(profileWait)
		}
	}
	return results
}

func assess(dataset, target, baseline, split string, samples []sample, got, base []result,
	minPrecision, minRecall, maxFalse float64, maxP95, minBenefit int64) report {
	_ = samples
	r := report{
		GeneratedAt:         time.Now().UTC().Format(time.RFC3339),
		Dataset:             dataset,
		Target:              target,
		Baseline:            baseline,
		Split:               split,
		NetBenefitAvailable: baseline != "",
		DatasetRows:         len(got),
	}
	for _, x := range got {
		if x.Phase == "seed" {
			r.Seeds++
		}
	}
	baseByID := map[string]result{}
	for _, x := range base {
		baseByID[x.ID] = x
	}

	overall := confusion{}
	byCategory := map[string]confusion{}
	byVariant := map[string]confusion{}
	var overhead []int64
	failed := 0

	for _, x := range got {
		if x.Phase != "query" {
			continue
		}
		if x.Error != "" || x.Status < http.StatusOK || x.Status >= http.StatusMultipleChoices {
			failed++
			continue
		}
		if x.SemanticQueryMS >= 0 {
			overhead = append(overhead, x.SemanticQueryMS)
		}
		gotHit := x.Layer == "L3"
		overall.observe(x.ExpectedL3Hit, gotHit)
		if x.Category != "" {
			c := byCategory[x.Category]
			c.observe(x.ExpectedL3Hit, gotHit)
			byCategory[x.Category] = c
		}
		key := x.Variant
		if key == "" {
			key = "unlabeled"
		}
		c := byVariant[key]
		c.observe(x.ExpectedL3Hit, gotHit)
		byVariant[key] = c
		if b, ok := baseByID[x.ID]; ok {
			r.NetBenefitMS += b.TotalMS - x.TotalMS
		}
	}
	overall.finish()
	for k, c := range byCategory {
		c.finish()
		byCategory[k] = c
	}
	for k, c := range byVariant {
		c.finish()
		byVariant[k] = c
	}
	if len(byCategory) > 0 {
		r.ByCategory = byCategory
	}
	if len(byVariant) > 0 {
		r.ByVariant = byVariant
	}

	r.Queries = overall.Queries
	r.ExpectedHitQueries = overall.ExpectedHitQueries
	r.SemanticHits = overall.SemanticHits
	r.TruePositiveHits = overall.TruePositive
	r.FalsePositiveHits = overall.FalsePositive
	r.FalseNegativeHits = overall.FalseNegative
	r.TrueNegativeHits = overall.TrueNegative
	r.Recall = overall.Recall
	r.FPR = overall.FPR

	if r.SemanticHits > 0 {
		r.Precision = float64(r.TruePositiveHits) / float64(r.SemanticHits)
	}
	if r.Queries > 0 {
		r.FalseHitRate = float64(r.FalsePositiveHits) / float64(r.Queries)
	}
	r.QueryP95MS = percentile(overhead, .95)

	if r.Queries == 0 {
		r.FailureReasons = append(r.FailureReasons, "没有可评估 query 样本")
	}
	if failed > 0 {
		r.FailureReasons = append(r.FailureReasons, fmt.Sprintf("%d 条 query 请求失败", failed))
	}
	if r.SemanticHits == 0 {
		r.FailureReasons = append(r.FailureReasons, "没有 L3 命中，无法证明语义收益")
	}
	if r.ExpectedHitQueries > 0 && r.Recall < minRecall {
		r.FailureReasons = append(r.FailureReasons,
			fmt.Sprintf("recall %.4f 低于阈值 %.4f（真改写未被识别：%d/%d 未命中）",
				r.Recall, minRecall, r.FalseNegativeHits, r.ExpectedHitQueries))
	}
	if r.Precision < minPrecision {
		r.FailureReasons = append(r.FailureReasons, "precision 低于阈值")
	}
	if r.FalseHitRate > maxFalse {
		r.FailureReasons = append(r.FailureReasons, "false_hit_rate 超过阈值")
	}
	if r.QueryP95MS > maxP95 {
		r.FailureReasons = append(r.FailureReasons, "query_p95_ms 超过预算")
	}
	if r.NetBenefitAvailable && r.NetBenefitMS < minBenefit {
		r.FailureReasons = append(r.FailureReasons, "net_benefit_ms 未达到阈值")
	}
	r.Passed = len(r.FailureReasons) == 0
	return r
}

func percentile(values []int64, p float64) int64 {
	if len(values) == 0 {
		return 0
	}
	cp := append([]int64(nil), values...)
	sort.Slice(cp, func(i, j int) bool { return cp[i] < cp[j] })
	return cp[int(math.Ceil(float64(len(cp))*p))-1]
}

// write 写出报告与逐请求 CSV。
//
// CSV 前 9 列是既有列名与顺序（2026-09-23 冻结），新标注列一律追加在后面，
// 以免打断已在解析它的脚本。
func write(out string, rep report, got, base []result) error {
	b, err := json.MarshalIndent(rep, "", "  ")
	if err != nil {
		return err
	}
	if err = os.WriteFile(filepath.Join(out, "echo32-acceptance-report.json"), b, 0o644); err != nil {
		return err
	}
	f, err := os.Create(filepath.Join(out, "echo32-acceptance-requests.csv"))
	if err != nil {
		return err
	}
	defer f.Close()
	w := csv.NewWriter(f)
	defer w.Flush()
	_ = w.Write([]string{"side", "id", "phase", "expected_l3_hit", "status", "layer", "semantic_query_ms", "total_ms", "error",
		"variant", "category", "split", "intent_id", "expected_answer_id"})
	for _, side := range []struct {
		name string
		rows []result
	}{{"l3", got}, {"baseline", base}} {
		for _, x := range side.rows {
			_ = w.Write([]string{side.name, x.ID, x.Phase, strconv.FormatBool(x.ExpectedL3Hit), strconv.Itoa(x.Status), x.Layer,
				strconv.FormatInt(x.SemanticQueryMS, 10), strconv.FormatInt(x.TotalMS, 10), x.Error,
				x.Variant, x.Category, x.Split, x.IntentID, x.ExpectedAnswer})
		}
	}
	return w.Error()
}

func fail(msg string) { fmt.Fprintln(os.Stderr, "semantic-eval:", strings.TrimSpace(msg)); os.Exit(2) }
