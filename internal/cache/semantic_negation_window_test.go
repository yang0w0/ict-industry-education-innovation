package cache

import (
	"strings"
	"testing"
)

// zzToLower 是本文件用的小写化助手（与生产代码的 strings.ToLower 同义）。
func zzToLower(s string) string { return strings.ToLower(s) }

// 本文件钉住 negationAssertion 的**中文时间词窗口**。
//
// 缺陷（旧实现）：窗口按**字节**切——
//
//	text[maxInt(loc[0]-1, 0):loc[1]]      // 「时」前 1 字节 + 「时」
//	text[loc[0]:minInt(loc[1]+1, len)]     // 「时」+ 后 1 字节
//
// 多字节汉字下这两个窗口都切在字符中间，得到 4 字节的非法 UTF-8 片段；
// 而词表里的键全是两个汉字（6 字节），因此 **slotTimeWordBefore 与
// slotTimeWordAfter 两张表从未命中过**：每个「时」都被当成了条件从句标记，
// 断言部分被截断，否定词落在被截掉的前半段时就会**漏判否定**。
//
// 期望的窗口单位是**字符**：「超时」「时间」「时长」「同时」这类双字词，
// 前字 + 时 / 时 + 后字。修复后时间词里的「时」不再充当条件从句标记，
// 而不在词表里的相邻字仍然照旧充当标记。
//
// 用例全部使用非敏感的通用句子，不围绕任何具体回归用例的原句。

// zzNegationWindowCases 逐条钉住「否定词与中文时间词的相对位置」。
var zzNegationWindowCases = []struct {
	name string
	text string
	want string // 期望的 negation 槽位取值
}{
	// —— 时间词在否定词**之后**：否定词落在被截掉的前半段，旧实现会漏判 ——
	{"否定在前-超时", "不支持超时降级", "true"},
	{"否定在前-未完成超时", "未完成超时重试", "true"},
	{"否定在前-没有超时", "没有超时时间", "true"},
	{"否定在前-无超时时间", "无超时时间的窗口", "true"},

	// —— 时间词在否定词**之前**：旧实现恰好正确，修复后必须保持 ——
	{"否定在后-超时后", "超时后不支持降级", "true"},
	{"否定在后-时间到", "时间到就回退", "false"},

	// —— 中英混排 ——
	{"混排-否定在前", "不因 API 超时而回退", "true"},
	{"混排-否定在后", "超时后 API 不返回旧数据", "true"},
	{"混排-普通否定", "不支持 API 降级", "true"},

	// —— 字符串开头 / 结尾 ——
	{"开头-时间词", "超时不支持降级", "true"},
	{"结尾-时间词", "不允许缓存过期时间", "true"},
	{"结尾-无否定", "缓存过期时间", "false"},
	{"开头-单独时间词", "时间不够用", "true"},

	// —— 窗口内 / 窗口外的边界：不在词表里的相邻字仍然充当条件从句标记 ——
	{"窗口外-零时", "不支持零时降级", "false"},
	{"窗口外-即时", "不允许即时回退", "false"},
	{"窗口内-同时", "同时不支持降级", "true"},
	{"窗口内-小时", "不支持小时级降级", "true"},
	{"窗口内-时长", "不允许缓存过期时长", "true"},
	{"窗口内-时候", "不允许过期时候回退", "true"},

	// —— 普通否定表达仍然被保留 ——
	{"普通否定-无时", "不支持降级", "true"},
	{"普通否定-英文", "does not support degradation", "true"},

	// —— 不应判否定的原有场景保持正确 ——
	{"原有-是否", "检查网关是否健康用 /healthz 吗？", "false"},
	{"原有-对吗", "健康检查接口是 /healthz，对吗？", "false"},
	{"原有-条件从句里的否定", "所有实例都不可用时允许降级到轮询", "false"},
	{"原有-条件从句里的否定-断言", "当向量库不可用时，网关不回源", "true"},
	{"原有-无否定陈述", "跨副本共享缓存层的默认存活时间由配置项决定", "false"},
}

// TestSemanticNegationWindowKeepsTimeWordOutOfBoundary 是根因测试：
// 修复前这里会失败（否定被漏判）。
func TestSemanticNegationWindowKeepsTimeWordOutOfBoundary(t *testing.T) {
	for _, tc := range zzNegationWindowCases {
		t.Run(tc.name, func(t *testing.T) {
			lower := zzToLower(tc.text)
			if got := negationValue(lower); got != tc.want {
				t.Fatalf("negationValue(%q)=%q，期望 %q（断言部分=%q）", tc.text, got, tc.want, negationAssertion(lower))
			}
			// 槽位提取必须看到同一个否定值——硬门依赖的是槽位，不是断言文本。
			if got := extractSlots(tc.text)[string(slotNegation)]; got != tc.want {
				t.Fatalf("extractSlots(%q) 的 negation=%q，期望 %q", tc.text, got, tc.want)
			}
		})
	}
}

// TestSemanticNegationWindowKeepsClaimScope 覆盖同一缺陷在**主张范围**上的后果：
// 条件从句被错判之后，量词会被一起截掉，于是命中后的目标一致性复核
// 会把两条主张范围不同的文本判成一致。
//
// 旧实现把「同时」「超时」里的两个「时」都当成条件从句标记，断言被截成
// 「后回退」，量词集合变成空；修复后两个量词（只 / 少量）都保住了。
func TestSemanticNegationWindowKeepsClaimScope(t *testing.T) {
	const text = "同时只放行少量流量，超时后回退"
	if got := claimScopeValue(semanticEntry{Question: text}, slotQuantifier); got != "only|some" {
		t.Fatalf("条件从句里的「时」不得吃掉前面的量词，实际 %q", got)
	}
}

// TestSemanticNegationWindowBoundaryIsStillConditional 钉住「修复没有把条件从句
// 一起废掉」：不在时间词表里的相邻字仍然充当条件从句标记，条件里的否定
// 仍然不算主张。
func TestSemanticNegationWindowBoundaryIsStillConditional(t *testing.T) {
	cases := []struct {
		text string
		want string
	}{
		{"当向量库不可用时，网关会回源", "false"},
		{"当向量库不可用时，网关不回源", "true"},
		{"所有实例都不可用时允许降级到轮询", "false"},
		{"所有实例都不可用时不允许降级到轮询", "true"},
	}
	for _, tc := range cases {
		lower := zzToLower(tc.text)
		if got := negationValue(lower); got != tc.want {
			t.Fatalf("negationValue(%q)=%q，期望 %q", tc.text, got, tc.want)
		}
	}
}
