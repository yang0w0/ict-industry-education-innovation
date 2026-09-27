// --- 模块边界声明 ---
// 本文件属 M14「压测与材料工具」的 loadgen（tools/loadgen/）。
// 契约见 docs/interfaces/tooling.md；只读写本模块目录，不 import internal/*。
//
// 这些用例锁住三件容易悄悄坏掉的事：
//
//  1. **未启用混合长度时不得有任何行为变化**（parseLengthMix("") 必须返回 nil，
//     于是 requestLength 恒返回 cfg.MaxTokens）；
//  2. 占比与上限的校验必须报错而不是静默归一化/取默认值——"标称占比"与
//     "实际占比"变成两个数是本轮之前的既有教训；
//  3. 与 Mock 的长度交互必须按**实测**口径复刻（pinned / capped / inert），
//     否则 -mock-status-url 的预检结论会与真实行为不符，而那是实验的准入判据。
package main

import (
	"math"
	"os"
	"path/filepath"
	"testing"
)

func TestParseLengthMixDisabledIsNil(t *testing.T) {
	for _, spec := range []string{"", "   ", "\t"} {
		mix, err := parseLengthMix(spec, nil)
		if err != nil {
			t.Fatalf("parseLengthMix(%q) 返回错误: %v", spec, err)
		}
		if mix != nil {
			t.Fatalf("parseLengthMix(%q) 应为 nil（未启用 = 历史行为），实际 %+v", spec, mix)
		}
	}
	// 未启用时 requestLength 必须逐字返回 cfg.MaxTokens。
	cfg := Config{MaxTokens: 64}
	if name, maxTok := cfg.requestLength(0); name != "" || maxTok != 64 {
		t.Fatalf("未启用混合长度时 requestLength = (%q,%d)，期望 (\"\",64)", name, maxTok)
	}
	if name, maxTok := cfg.requestLength(12345); name != "" || maxTok != 64 {
		t.Fatalf("未启用混合长度时 requestLength = (%q,%d)，期望 (\"\",64)", name, maxTok)
	}
}

func TestParseLengthMixDefaults(t *testing.T) {
	mix, err := parseLengthMix("short:0.3,medium:0.2,long:0.4,xlong:0.1", nil)
	if err != nil {
		t.Fatalf("parseLengthMix 失败: %v", err)
	}
	want := []lengthTier{
		{Name: "short", Share: 0.3, MaxTokens: 96},
		{Name: "medium", Share: 0.2, MaxTokens: 192},
		{Name: "long", Share: 0.4, MaxTokens: 384},
		{Name: "xlong", Share: 0.1, MaxTokens: 1024},
	}
	if len(mix.Tiers) != len(want) {
		t.Fatalf("档位数 = %d，期望 %d", len(mix.Tiers), len(want))
	}
	for i := range want {
		if mix.Tiers[i] != want[i] {
			t.Errorf("第 %d 档 = %+v，期望 %+v（上限必须来自内置档位表，不得硬编码在别处）", i, mix.Tiers[i], want[i])
		}
	}
	// 上限必须落在赛题分档区间内（自查口径，见 lengthTierBands）。
	for _, tier := range mix.Tiers {
		band, ok := lengthTierBands[tier.Name]
		if !ok {
			continue
		}
		if tier.MaxTokens < band[0] || tier.MaxTokens > band[1] {
			t.Errorf("档位 %s 的上限 %d 不在赛题区间 %d~%d 内", tier.Name, tier.MaxTokens, band[0], band[1])
		}
	}
}

func TestParseLengthMixCeilingPrecedence(t *testing.T) {
	// 文件里的上限应当覆盖内置值。
	mix, err := parseLengthMix("short:0.5,long:0.5", map[string]int{"short": 48, "long": 640})
	if err != nil {
		t.Fatalf("parseLengthMix 失败: %v", err)
	}
	if mix.Tiers[0].MaxTokens != 48 || mix.Tiers[1].MaxTokens != 640 {
		t.Fatalf("-length-config 的上限未生效: %+v", mix.Tiers)
	}
	// 内联上限应当覆盖文件里的值（优先级：内联 > 文件 > 内置）。
	mix, err = parseLengthMix("short:0.5:64,long:0.5:512", map[string]int{"short": 48, "long": 640})
	if err != nil {
		t.Fatalf("parseLengthMix 失败: %v", err)
	}
	if mix.Tiers[0].MaxTokens != 64 || mix.Tiers[1].MaxTokens != 512 {
		t.Fatalf("内联上限未覆盖文件值: %+v", mix.Tiers)
	}
	// -length-config 里的自定义档位名也可用。
	mix, err = parseLengthMix("tiny:0.5,huge:0.5", map[string]int{"tiny": 8, "huge": 4096})
	if err != nil {
		t.Fatalf("自定义档位名失败: %v", err)
	}
	if mix.Tiers[0].MaxTokens != 8 || mix.Tiers[1].MaxTokens != 4096 {
		t.Fatalf("自定义档位上限错误: %+v", mix.Tiers)
	}
}

func TestParseLengthMixRejectsBadInput(t *testing.T) {
	cases := []struct {
		name string
		spec string
	}{
		{"占比和不为 1", "short:0.3,long:0.5"},
		{"占比和超过 1", "short:0.8,long:0.8"},
		{"占比为 0", "short:0,long:1"},
		{"占比为负", "short:-0.5,long:1.5"},
		{"档位名重复", "short:0.5,short:0.5"},
		{"形态错误", "short"},
		{"占比不是数字", "short:x,long:0.5"},
		{"未知档位且无上限", "weird:1"},
		{"上限相同（两档不可区分）", "short:0.5:128,long:0.5:128"},
		{"上限为 0", "short:0.5:0,long:0.5:64"},
		{"空档位", "short:0.5,,long:0.5"},
	}
	for _, tc := range cases {
		if mix, err := parseLengthMix(tc.spec, nil); err == nil {
			t.Errorf("%s: parseLengthMix(%q) 竟然通过（%+v），必须报错", tc.name, tc.spec, mix)
		}
	}
	// 档位数上限。
	tooMany := "a:0.125:1,b:0.125:2,c:0.125:3,d:0.125:4,e:0.125:5,f:0.125:6,g:0.125:7,h:0.125:8,i:0.125:9"
	if _, err := parseLengthMix(tooMany, nil); err == nil {
		t.Errorf("超过 8 档应当报错")
	}
}

func TestLengthMixProportionsAreExact(t *testing.T) {
	mix, err := parseLengthMix("short:0.3,medium:0.2,long:0.4,xlong:0.1", nil)
	if err != nil {
		t.Fatalf("parseLengthMix 失败: %v", err)
	}
	// 低差异序列的偏差应有界：2400 条规模下每档误差 ≤ 2 条（0.09%）。
	const n = 2400
	counts := mix.plannedCounts(n)
	for _, tier := range mix.Tiers {
		got := counts[tier.Name]
		want := tier.Share * n
		if math.Abs(float64(got)-want) > 2 {
			t.Errorf("档位 %s 在前 %d 条里出现 %d 次，理想 %.1f 次（偏差必须 ≤ 2）", tier.Name, n, got, want)
		}
	}
	total := 0
	for _, c := range counts {
		total += c
	}
	if total != n {
		t.Fatalf("各档条数之和 = %d，期望 %d", total, n)
	}
	// 同一序号必须恒定得到同一档（纯函数，无状态：并发安全且与随机数无关）。
	for i := 0; i < 500; i++ {
		a := mix.tierForIndex(i)
		if b := mix.tierForIndex(i); a != b {
			t.Fatalf("第 %d 条两次挑档结果不同: %+v vs %+v", i, a, b)
		}
	}
}

func TestRadicalInverse2Bounded(t *testing.T) {
	for i := 0; i < 4096; i++ {
		u := radicalInverse2(i)
		if u < 0 || u >= 1 {
			t.Fatalf("radicalInverse2(%d) = %v，必须落在 [0,1)", i, u)
		}
	}
	if u := radicalInverse2(0); u != 0 {
		t.Fatalf("radicalInverse2(0) = %v，期望 0", u)
	}
	if u := radicalInverse2(1); u != 0.5 {
		t.Fatalf("radicalInverse2(1) = %v，期望 0.5", u)
	}
}

func TestClassifyLengthTierMatchesMockBehaviour(t *testing.T) {
	// 这些期望值来自对 mock-backend（未改动）的实测：
	// -tokens-min 20 -tokens-max 80 时，max_tokens=16 → 20/20 次恒为 16；
	// max_tokens=96/192/384/1536 → 一律落在 [20,80]（上限完全不生效）。
	cases := []struct {
		tokensMin, tokensMax, ceiling int
		kind                          string
		lo, hi                        int
	}{
		{20, 80, 16, "pinned", 16, 16},
		{20, 80, 32, "capped", 20, 32},
		{20, 80, 80, "capped", 20, 80},
		{20, 80, 96, "inert", 20, 80},
		{20, 80, 1536, "inert", 20, 80},
		{512, 1024, 96, "pinned", 96, 96},
		{512, 1024, 512, "pinned", 512, 512},
		{512, 1024, 1536, "inert", 512, 1024},
		// tokens-min == tokens-max（上一轮 min=max=256 的形态）：所有 ≤ 它的上限都被钉住。
		{1024, 1024, 96, "pinned", 96, 96},
		{1024, 1024, 1024, "pinned", 1024, 1024},
		{1024, 1024, 2048, "inert", 1024, 1024},
	}
	for _, tc := range cases {
		v := classifyLengthTier(tc.tokensMin, tc.tokensMax, tc.ceiling)
		if v.Kind != tc.kind || v.Lo != tc.lo || v.Hi != tc.hi {
			t.Errorf("classifyLengthTier(%d,%d,%d) = %s[%d,%d]，期望 %s[%d,%d]",
				tc.tokensMin, tc.tokensMax, tc.ceiling, v.Kind, v.Lo, v.Hi, tc.kind, tc.lo, tc.hi)
		}
	}
	// capped 的期望值 = E[min(T, ceiling)]，用整数均匀分布直接求和核对。
	v := classifyLengthTier(20, 80, 32)
	want := 0.0
	for tk := 20; tk <= 80; tk++ {
		if tk < 32 {
			want += float64(tk)
		} else {
			want += 32
		}
	}
	want /= 61
	if math.Abs(v.Expect-want) > 1e-9 {
		t.Errorf("capped 期望长度 = %v，期望 %v", v.Expect, want)
	}
}

func TestSummarizeLengthTiersPinnedAndDistinct(t *testing.T) {
	mix, err := parseLengthMix("short:0.5,long:0.5", nil)
	if err != nil {
		t.Fatalf("parseLengthMix 失败: %v", err)
	}
	// 钉住的场景：实测长度恒等于上限。
	accs := map[string]*lengthAcc{
		"short": {ceiling: 96, completion: []float64{96, 96, 96}, ttft: []float64{10, 20, 30}, tpot: []float64{1, 2, 3}},
		"long":  {ceiling: 384, completion: []float64{384, 384}, ttft: []float64{40, 50}, tpot: []float64{4, 5}},
	}
	stats := summarizeLengthTiers(mix, accs)
	if !stats["short"].Pinned || !stats["long"].Pinned {
		t.Fatalf("恒等于上限的档位应判为 pinned: %+v", stats)
	}
	if stats["short"].CompletionMax != 96 || stats["long"].CompletionMin != 384 {
		t.Fatalf("实测分布错误: %+v", stats)
	}
	distinct, overlap := lengthDistinct(mix, stats)
	if !distinct || len(overlap) != 0 {
		t.Fatalf("两档区间不重叠应判为可区分，实际 distinct=%v overlap=%v", distinct, overlap)
	}

	// 未生效的场景（Mock 的 tokens-min 太低）：两档都被随机长度填满 → 区间重叠。
	accs["short"] = &lengthAcc{ceiling: 96, completion: []float64{20, 50, 80}}
	accs["long"] = &lengthAcc{ceiling: 384, completion: []float64{20, 50, 80}}
	stats = summarizeLengthTiers(mix, accs)
	if stats["short"].Pinned || stats["long"].Pinned {
		t.Fatalf("随机长度不应判为 pinned: %+v", stats)
	}
	distinct, overlap = lengthDistinct(mix, stats)
	if distinct || len(overlap) != 1 {
		t.Fatalf("区间重叠应判为不可区分，实际 distinct=%v overlap=%v", distinct, overlap)
	}
	if _, ok := stats["medium"]; ok {
		t.Fatalf("未出现在数据里的档位不应产生统计项")
	}
}

func TestLoadLengthCeilings(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "length-config.json")
	content := "{\n  \"tiers\": [\n    {\"name\": \"short\", \"max_tokens\": 64},\n    {\"name\": \"xlong\", \"max_tokens\": 2048}\n  ]\n}\n"
	if err := os.WriteFile(path, []byte(content), 0o644); err != nil {
		t.Fatalf("写临时配置失败: %v", err)
	}
	ceilings, err := loadLengthCeilings(path)
	if err != nil {
		t.Fatalf("loadLengthCeilings 失败: %v", err)
	}
	if ceilings["short"] != 64 || ceilings["xlong"] != 2048 {
		t.Fatalf("解析结果错误: %v", ceilings)
	}
	// 空路径 = 全部走内置档位表。
	if got, err := loadLengthCeilings(""); err != nil || got != nil {
		t.Fatalf("空路径应返回 (nil,nil)，实际 (%v,%v)", got, err)
	}
	// 坏文件必须报错而不是静默忽略。
	bad := filepath.Join(dir, "bad.json")
	if err := os.WriteFile(bad, []byte("{not json"), 0o644); err != nil {
		t.Fatalf("写临时配置失败: %v", err)
	}
	if _, err := loadLengthCeilings(bad); err == nil {
		t.Fatalf("坏 JSON 必须报错")
	}
	if _, err := loadLengthCeilings(filepath.Join(dir, "missing.json")); err == nil {
		t.Fatalf("文件不存在必须报错")
	}
}
