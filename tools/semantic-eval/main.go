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

type sample struct {
	ID            string           `json:"id"`
	Phase         string           `json:"phase"` // seed or query
	ExpectedL3Hit bool             `json:"expected_l3_hit"`
	Messages      []map[string]any `json:"messages"`
}

type result struct {
	ID              string `json:"id"`
	Phase           string `json:"phase"`
	ExpectedL3Hit   bool   `json:"expected_l3_hit"`
	Status          int    `json:"status"`
	Layer           string `json:"layer"`
	SemanticQueryMS int64  `json:"semantic_query_ms"`
	TotalMS         int64  `json:"total_ms"`
	Error           string `json:"error,omitempty"`
}

type report struct {
	GeneratedAt         string   `json:"generated_at"`
	Dataset             string   `json:"dataset"`
	Target              string   `json:"target"`
	Baseline            string   `json:"baseline,omitempty"`
	Queries             int      `json:"queries"`
	SemanticHits        int      `json:"semantic_hits"`
	TruePositiveHits    int      `json:"true_positive_hits"`
	FalsePositiveHits   int      `json:"false_positive_hits"`
	Precision           float64  `json:"precision"`
	FalseHitRate        float64  `json:"false_hit_rate"`
	QueryP95MS          int64    `json:"query_p95_ms"`
	NetBenefitMS        int64    `json:"net_benefit_ms,omitempty"`
	NetBenefitAvailable bool     `json:"net_benefit_available"`
	Passed              bool     `json:"passed"`
	FailureReasons      []string `json:"failure_reasons,omitempty"`
}

func main() {
	target := flag.String("url", "", "启用 L3 的网关 /v1/chat/completions 地址")
	baseline := flag.String("baseline-url", "", "关闭 L3 的冷态对照网关地址（可选；提供后才计算净收益）")
	key := flag.String("key", "sk-dev-local-only", "API Key")
	model := flag.String("model", "", "OpenAI 对外模型名")
	dataset := flag.String("dataset", "", "独立 JSONL 数据集绝对路径")
	out := flag.String("out-dir", "", "验收结果目录，必须为绝对路径")
	profileWait := flag.Duration("profile-wait", 100*time.Millisecond, "每个 seed 后等待异步 profile 的时间")
	minPrecision := flag.Float64("min-precision", 0.99, "最低语义命中精度")
	maxFalseHitRate := flag.Float64("max-false-hit-rate", 0, "最大错误 L3 命中率")
	maxP95 := flag.Int64("max-query-p95-ms", 80, "语义查询 P95 最大开销（ms）")
	minNetBenefit := flag.Int64("min-net-benefit-ms", 1, "总净收益最小值（ms；需 baseline-url）")
	flag.Parse()

	if *target == "" || *model == "" || *dataset == "" || *out == "" {
		fail("-url、-model、-dataset、-out-dir 均为必填")
	}
	if !filepath.IsAbs(*dataset) || !filepath.IsAbs(*out) {
		fail("-dataset 与 -out-dir 必须为绝对路径")
	}
	if *profileWait < 0 || *minPrecision < 0 || *minPrecision > 1 || *maxFalseHitRate < 0 || *maxFalseHitRate > 1 || *maxP95 <= 0 {
		fail("验收阈值非法")
	}
	samples, err := load(*dataset)
	if err != nil {
		fail(err.Error())
	}
	if err := os.MkdirAll(*out, 0o755); err != nil {
		fail(err.Error())
	}

	targetResults := run(*target, *key, *model, samples, *profileWait)
	var baselineResults []result
	if *baseline != "" {
		baselineResults = run(*baseline, *key, *model, samples, 0)
	}
	rep := assess(*dataset, *target, *baseline, targetResults, baselineResults, *minPrecision, *maxFalseHitRate, *maxP95, *minNetBenefit)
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
		r := result{ID: s.ID, Phase: s.Phase, ExpectedL3Hit: s.ExpectedL3Hit}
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

func assess(dataset, target, baseline string, got, base []result, minPrecision, maxFalse float64, maxP95, minBenefit int64) report {
	r := report{GeneratedAt: time.Now().UTC().Format(time.RFC3339), Dataset: dataset, Target: target, Baseline: baseline, NetBenefitAvailable: baseline != ""}
	baseByID := map[string]result{}
	for _, x := range base {
		baseByID[x.ID] = x
	}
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
		if x.Layer == "L3" {
			r.SemanticHits++
			if x.ExpectedL3Hit {
				r.TruePositiveHits++
			} else {
				r.FalsePositiveHits++
			}
		}
		r.Queries++
		if b, ok := baseByID[x.ID]; ok {
			r.NetBenefitMS += b.TotalMS - x.TotalMS
		}
	}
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
	_ = w.Write([]string{"side", "id", "phase", "expected_l3_hit", "status", "layer", "semantic_query_ms", "total_ms", "error"})
	for _, side := range []struct {
		name string
		rows []result
	}{{"l3", got}, {"baseline", base}} {
		for _, x := range side.rows {
			_ = w.Write([]string{side.name, x.ID, x.Phase, strconv.FormatBool(x.ExpectedL3Hit), strconv.Itoa(x.Status), x.Layer, strconv.FormatInt(x.SemanticQueryMS, 10), strconv.FormatInt(x.TotalMS, 10), x.Error})
		}
	}
	return w.Error()
}
func fail(msg string) { fmt.Fprintln(os.Stderr, "semantic-eval:", strings.TrimSpace(msg)); os.Exit(2) }
