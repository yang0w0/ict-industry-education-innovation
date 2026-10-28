// structurecheck 的自身测试。
//
// 这个工具是整套「模块边界」体系的守门人：它一旦误报，人们就会开始忽略它；
// 一旦漏报，体系会静默腐烂。两种失效都比没有工具更糟，所以核心的归一化与
// 剔除逻辑必须有测试守着。
//
// 测试只覆盖纯函数（不触盘、不依赖仓库根目录），因此可以在任何机器上跑。
package main

import (
	"strings"
	"testing"
)

// Copilot shares the authoritative agent rules and must not escape the gate.
func TestAgentShellsIncludeCopilotInstructions(t *testing.T) {
	for _, path := range agentShells {
		if path == ".github/copilot-instructions.md" {
			return
		}
	}
	t.Fatal("Copilot instructions must be checked alongside the other agent entry points")
}

// TestNormalizeAnchorIgnoresEnumeration 守的是「章节名带序号也能被按名检索到」。
//
// 总纲用的是 "## 1. 为什么这样做" 这种带序号的写法，而 links 与检索用的是
// "为什么这样做"。归一化必须把序号抹平，否则总纲的必需章节校验会全部误报。
func TestNormalizeAnchorIgnoresEnumeration(t *testing.T) {
	cases := []struct {
		heading string
		anchor  string
	}{
		{"1. 为什么这样做", "为什么这样做"},
		{"7. 接口文档索引", "接口文档索引"},
		{"一、铁律", "铁律"},
		{"3) 铁律", "铁律"},
		{"（二）模块地图", "模块地图"},
		{"为什么这样做", "为什么这样做"},
	}
	for _, tc := range cases {
		if got, want := normalizeAnchor(tc.heading), normalizeAnchor(tc.anchor); got != want {
			t.Errorf("normalizeAnchor(%q)=%q，期望与 normalizeAnchor(%q)=%q 相同",
				tc.heading, got, tc.anchor, want)
		}
	}
}

// TestNormalizeAnchorKeepsPureNumberHeading 守的是边界：整行都是序号时不能归一化成空串。
//
// 如果归一化成空串，一个纯数字标题会与所有「只含序号」的标题撞在一起，
// 让锚点校验出现假通过。
func TestNormalizeAnchorKeepsPureNumberHeading(t *testing.T) {
	if got := normalizeAnchor("2024"); got == "" {
		t.Fatal("纯数字标题被归一化成了空串，会与其它标题混淆")
	}
}

// TestCollectHeadingsSkipsFencedCode 守的是「模板示例标题不算真实章节」。
//
// 总纲里有一段用围栏包起来的「接口文档固定骨架」示例，里面就有
// "## 职责与边界" 这样的示例标题。如果把它算作真实章节，那么一份
// 章节残缺的模块文档会因为它引用了总纲的骨架而假通过。
func TestCollectHeadingsSkipsFencedCode(t *testing.T) {
	text := strings.Join([]string{
		"# 标题",
		"",
		"## 真实章节",
		"",
		"```markdown",
		"## 职责与边界",
		"## 对外接口",
		"```",
		"",
		"### 另一个真实章节",
		"",
		"~~~",
		"## 波浪号围栏里的标题",
		"~~~",
	}, "\n")

	headings := collectHeadings(text)
	for _, want := range []string{"标题", "真实章节", "另一个真实章节"} {
		if _, ok := headings[normalizeAnchor(want)]; !ok {
			t.Errorf("漏掉了真实标题 %q", want)
		}
	}
	for _, banned := range []string{"职责与边界", "对外接口", "波浪号围栏里的标题"} {
		if _, ok := headings[normalizeAnchor(banned)]; ok {
			t.Errorf("把代码块里的 %q 当成了真实章节", banned)
		}
	}
}

// TestStripCodeRemovesInlineCode 守的是「行内代码里的括号不算链接」。
func TestStripCodeRemovesInlineCode(t *testing.T) {
	text := "用法见 `docs/interfaces/api.md`，链接写法是 [文本](目标.md)。"
	stripped := stripCode(text)
	if strings.Contains(stripped, "docs/interfaces/api.md") {
		t.Error("行内代码没有被剔除，其中的路径会被误判成真实引用")
	}
	if !strings.Contains(stripped, "[文本](目标.md)") {
		t.Error("行内代码之外的正常链接被误删了")
	}
}

// TestStripCodeRemovesGenericFunctionNotation 守的是一个真实踩过的误报。
//
// Go 泛型写法 "func Some[T any](v T) Optional[T]" 里同时有 [] 和 ()，
// 不去掉代码块就会被链接正则读成 "[T any](v T)" —— 目标 "v T"，
// 于是文档校验报出一条指向 docs/interfaces/v T 的假链接。
func TestStripCodeRemovesGenericFunctionNotation(t *testing.T) {
	text := strings.Join([]string{
		"说明文字。",
		"",
		"```go",
		"func Some[T any](v T) Optional[T]",
		"```",
		"",
		"结尾文字。",
	}, "\n")

	if got := mdLinkRe.FindAllStringSubmatch(stripCode(text), -1); len(got) != 0 {
		t.Errorf("代码块里的泛型写法被误判成了 %d 个 Markdown 链接：%v", len(got), got)
	}
	if !strings.Contains(stripCode(text), "结尾文字。") {
		t.Error("围栏之后的内容被吞掉了，围栏闭合判断有误")
	}
}

// TestStripCodeToleratesUnclosedFence 守的是「围栏不配对时不要吃掉整篇文档」。
//
// 逐行实现的价值就在这里：即使作者忘了闭合围栏，也只影响其后内容，
// 不会让整份文档静默变成空串、从而让所有链接校验都假通过。
func TestStripCodeToleratesUnclosedFence(t *testing.T) {
	text := strings.Join([]string{
		"## 标题",
		"",
		"```go",
		"未闭合的围栏",
	}, "\n")

	stripped := stripCode(text)
	if len(stripped) == 0 {
		t.Fatal("围栏未闭合时把整篇文档吃掉了")
	}
	if _, ok := collectHeadings(text)["标题"]; !ok {
		t.Error("围栏之前的标题丢失了")
	}
}

// TestSplitAnchor 守的是 "path#anchor" 的拆分。
func TestSplitAnchor(t *testing.T) {
	cases := []struct {
		in     string
		path   string
		anchor string
	}{
		{"docs/interfaces/api.md", "docs/interfaces/api.md", ""},
		{"../README.md#跨设备路径规则", "../README.md", "跨设备路径规则"},
		{"#纯锚点", "", "纯锚点"},
	}
	for _, tc := range cases {
		p, a := splitAnchor(tc.in)
		if p != tc.path || a != tc.anchor {
			t.Errorf("splitAnchor(%q)=(%q,%q)，期望 (%q,%q)", tc.in, p, a, tc.path, tc.anchor)
		}
	}
}
