// --- 模块边界声明 ---
// 模块: M12 进程装配 (cmd/gateway/)
// 职责: 组合根——读配置、构造对象、注入依赖、管理启停生命周期。只做装配，不含业务逻辑。
// 允许修改: 本文件、cmd/gateway/ 下的文件。
// 禁止修改: 不得在装配层实现业务规则；默认值必须来自各模块的 DefaultConfig / DefaultOptions。
// 接口文档: docs/interfaces/gateway.md
// 改接口时必须同步: docs/interfaces/gateway.md
// ---

package main

import (
	"context"
	"errors"
	"io"
	"reflect"
	"strings"
	"testing"
	"time"

	"maas-smart-gateway/internal/accesslog"
	"maas-smart-gateway/internal/cache"
	"maas-smart-gateway/internal/config"
	"maas-smart-gateway/internal/routing"
)

func TestApplyStartupOverrides(t *testing.T) {
	for _, tc := range []struct {
		name, configured, override, routing string
		wantAddress, wantMode, wantError    string
	}{
		{name: "defaults", configured: ":8080", routing: "dynamic", wantAddress: ":8080", wantMode: "dynamic"},
		{name: "override", configured: "unusable", override: "[::1]:0", routing: " Round_Robin ", wantAddress: "[::1]:0", wantMode: "round_robin"},
		{name: "service", configured: ":http", routing: "dynamic", wantAddress: ":http", wantMode: "dynamic"},
		{name: "invalid routing", configured: ":8080", routing: "unknown", wantError: "-routing"},
		{name: "invalid configured listen", configured: "missing-port", routing: "dynamic", wantError: "监听地址"},
		{name: "invalid listen override", configured: ":8080", override: "missing-port", routing: "dynamic", wantError: "监听地址"},
		{name: "invalid port", configured: ":8080", override: ":65536", routing: "dynamic", wantError: "监听端口"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			var cfg config.Config
			cfg.Server.Listen = tc.configured
			mode, err := applyStartupOverrides(&cfg, tc.override, tc.routing)
			if tc.wantError != "" {
				if err == nil || !strings.Contains(err.Error(), tc.wantError) {
					t.Fatalf("expected error containing %q, got %v", tc.wantError, err)
				}
				return
			}
			if err != nil || mode != tc.wantMode || cfg.Server.Listen != tc.wantAddress {
				t.Fatalf("mode=%q, listen=%q, err=%v", mode, cfg.Server.Listen, err)
			}
		})
	}
}

func TestWiredAdmissionCeilingAfterHotRegistration(t *testing.T) {
	model := func(id string) config.ModelConfig {
		return config.ModelConfig{Name: id, BackendModel: id, MaxContext: 32768, Endpoints: []config.EndpointConfig{
			{ID: id, URL: "http://127.0.0.1:8000", Weight: 1},
		}}
	}
	for _, tc := range []struct {
		name          string
		explicit      int64
		existing, hot int
	}{{"node overrides default", 0, 72, 64}, {"explicit shared ceiling", 40, 40, 40}} {
		t.Run(tc.name, func(t *testing.T) {
			cfg := &config.Config{Models: []config.ModelConfig{model("calibrated")}}
			cfg.Routing.MaxConcurrencyPerInstance = tc.explicit
			cfg.Routing.Admission.Enabled = true
			cfg.Routing.Admission.Overrides = map[string]config.RoutingAdmissionBudget{
				"calibrated": {MaxInflightRequests: 72},
			}
			reg, sched, _, err := buildDynamicRouting(context.Background(), cfg, accesslog.New(io.Discard, accesslog.LevelInfo))
			if err != nil {
				t.Fatal(err)
			}
			t.Cleanup(sched.Close)
			reg.UpsertModel(model("hot"))
			for _, endpoint := range []struct {
				id   string
				want int
			}{{"calibrated", tc.existing}, {"hot", tc.hot}} {
				for i := 0; i < endpoint.want; i++ {
					_, _, lease, err := sched.Pick(endpoint.id, nil)
					if err != nil {
						t.Fatalf("%s reservation %d: %v", endpoint.id, i+1, err)
					}
					t.Cleanup(lease.Cancel)
				}
				_, _, lease, err := sched.Pick(endpoint.id, nil)
				if lease != nil {
					lease.Cancel()
				}
				if !errors.Is(err, routing.ErrAllAtCapacity) {
					t.Fatalf("%s expected capacity rejection at %d: %v", endpoint.id, endpoint.want, err)
				}
			}
		})
	}
}

func TestQueueRedispatchBudgetUsesEffectiveConfig(t *testing.T) {
	for _, tc := range []struct {
		name                     string
		wait, interval, explicit int
		want                     int
	}{
		{"omitted", 0, 0, 0, 41},
		{"one-ms", 2000, 1, 0, 2001},
		{"rounded", 101, 10, 0, 12},
		{"legacy-explicit", 2000, 1, 3, 3},
		{"explicit-budget", 2000, 1, 2001, 2001},
	} {
		t.Run(tc.name, func(t *testing.T) {
			cfg := &config.Config{}
			cfg.Routing.Queue.Enabled = true
			cfg.Routing.Queue.MaxWaitMS = tc.wait
			cfg.Routing.Queue.RetryIntervalMS = tc.interval
			cfg.Routing.Queue.MaxRedispatchAttempts = tc.explicit
			if got := gatewayQueueConfig(cfg).MaxRedispatchAttempts; got != tc.want {
				t.Fatalf("effective redispatch budget = %d, want %d", got, tc.want)
			}
		})
	}
}

// 冻结字面量：M0 的 `config/config.example.yaml` 与 M8 的 `DefaultSemanticTuning()`
// 共同声明的生效默认值。
//
// **刻意不引用实现常量**（既不写 `cache.DefaultSemanticTuning().X`，也不写
// `routing.DefaultServiceCurveX`）：用实现自己的常量做期望值会让断言恒真，
// 于是"默认值被改掉、而示例配置与文档没跟着改"这一类缺陷永远不会被发现
// （本项目已经因此撤回过一批恒真断言）。这些字面量的来源是示例配置里的注释，
// 实现与它们不一致时**测试失败**，由人决定改哪一边。
const (
	wantL3MaxConcurrentQueries = 16
	wantL3AcquireTimeoutMS     = 2
	wantL3MinStage2BudgetMS    = 20
	wantL3FPSampleCapacity     = 64
	wantL3BreakerThreshold     = 5
	wantL3BreakerOpenMS        = 3000

	wantStage1IndexRefreshMS    = 30000
	wantStage1IndexMaxEntries   = 10000
	wantStage1PostingFanout     = 64
	wantStage1LocalBudgetUS     = 2000
	wantStage1RepeatMissCap     = 4096
	wantServiceCurveWindow      = 64
	wantServiceCurveMinSamples  = 8
	wantServiceCurveKneeTol     = 0.10
	wantServiceCurveKneeSlope   = 0.08
	wantServiceCurveMaxAmp      = 4.0
	wantServiceCurveTTFTRatio   = 0.70
	wantServiceCurveTPOTRatio   = 0.80
	wantServiceCurveWarmupSmpls = 32
)

// TestL3AdmissionKeysAbsentKeepsUpstreamDefaults 守住"没写这一项"的语义。
//
// 装配层刻意**不从 M8 的 Default*() 出发**，而是让未配置的键保持零值、由 M8 的
// normalizeSemanticTuning 兜底。理由有两条，都在这里被钉住：
//
//  1. `stage1.index_max_entries` 的兜底是**上下文相关**的（0 → `opts.MaxEntries`，
//     不是常量 10000）。若装配层预填 10000，既有部署的本地索引容量会从
//     `max_entries` 悄悄变成 10000——一个谁都没要求过的行为变化。
//  2. `stage1.enabled` 是 `*bool` 三态：nil 表示"没表态"（M8 取默认开启），
//     false 表示显式的单阶段消融基线。折叠成 bool 会让这两者不可区分。
func TestL3AdmissionKeysAbsentKeepsUpstreamDefaults(t *testing.T) {
	s1, tuning := l3Stage1AndTuning(&config.SemanticCacheConfig{})

	if s1.Enabled != nil {
		t.Fatalf("未配置 stage1.enabled 时必须保持 nil（交给 M8 取默认开启），实际 %v", *s1.Enabled)
	}
	if s1.IndexMaxEntries != 0 {
		t.Fatalf("未配置 stage1.index_max_entries 时必须保持 0，让 M8 回落到 max_entries；"+
			"预填数值会静默改掉既有部署的索引容量，实际 %d", s1.IndexMaxEntries)
	}
	if s1.IndexRefresh != 0 || s1.PostingFanout != 0 || s1.LocalBudget != 0 ||
		s1.RepeatMissCapacity != 0 || s1.RepeatMissTTL != 0 {
		t.Fatalf("未配置的 stage1 键必须全部保持零值（由 M8 兜底），实际 %+v", s1)
	}
	if tuning.MaxConcurrentQueries != 0 || tuning.AcquireTimeout != 0 || tuning.FPSampleCapacity != 0 ||
		tuning.Breaker.FailureThreshold != 0 || tuning.Breaker.Open != 0 {
		t.Fatalf("未配置的 tuning 键必须保持零值（由 M8 兜底），实际 %+v", tuning)
	}

	// —— 例外：min_stage2_budget_ms ——
	//
	// 它**必须**在未配置时被显式写成 M8 的默认值，不能留 0。原因链：
	// M8 的 normalizeSemanticTuning 用 `MinStage2Budget < 0` 判据，**放过 0**，
	// 它的"补齐默认值"对 0 不生效；而预算门自己的判据是 `MinStage2Budget > 0`。
	// 两者叠加的后果是：装配成 0 ⇒ 生效 0s ⇒ "客户端剩余 deadline 够不够"
	// 这道门**永远处在关闭状态**，只有默认值 20ms 才是文档声明的行为。
	if got := tuning.MinStage2Budget; got != wantL3MinStage2BudgetMS*time.Millisecond {
		t.Fatalf("未配置 min_stage2_budget_ms 时必须装配成 M8 声明的默认 %dms（否则预算门永远关着），实际 %s",
			wantL3MinStage2BudgetMS, got)
	}
}

// TestL3AdmissionConfiguredValuesReachRuntime 守住"配了就生效"。
//
// 这 13 个键曾经是"解析 + Validate + 示例文档齐全，却一个字段都没装配"的状态：
// 全部改成非默认值后运行时的生效参数逐字节不变。本用例是那条缺陷的回归锁。
func TestL3AdmissionConfiguredValuesReachRuntime(t *testing.T) {
	enabled := false
	thirty := 30
	cfg := &config.SemanticCacheConfig{
		Stage1: config.SemanticStage1Config{
			Enabled:            &enabled,
			LocalBudgetUS:      7777,
			IndexRefreshMS:     12345,
			IndexMaxEntries:    555,
			PostingFanout:      7,
			RepeatMissTTLMS:    9999,
			RepeatMissCapacity: 123,
		},
		MaxConcurrentQueries: 3,
		AcquireTimeoutMS:     33,
		MinStage2BudgetMS:    &thirty,
		FPSampleCapacity:     5,
		Breaker:              config.SemanticBreakerConfig{FailureThreshold: 99, OpenMS: 8888},
	}
	s1, tuning := l3Stage1AndTuning(cfg)

	// 显式 false 必须原样到达（它是一条消融基线，不是"没写"）。
	if s1.Enabled == nil || *s1.Enabled {
		t.Fatalf("显式 stage1.enabled=false 必须原样到达，实际 %v", s1.Enabled)
	}
	// index_max_entries 必须原样到达，不能被"0 → max_entries"的兜底吃掉。
	if s1.IndexMaxEntries != 555 {
		t.Errorf("stage1.index_max_entries 必须原样到达，实际 %d", s1.IndexMaxEntries)
	}
	if s1.LocalBudget != 7777*time.Microsecond {
		t.Errorf("stage1.local_budget_us 必须按微秒换算，实际 %s", s1.LocalBudget)
	}
	if s1.IndexRefresh != 12345*time.Millisecond {
		t.Errorf("stage1.index_refresh_ms 必须按毫秒换算，实际 %s", s1.IndexRefresh)
	}
	if s1.PostingFanout != 7 || s1.RepeatMissCapacity != 123 || s1.RepeatMissTTL != 9999*time.Millisecond {
		t.Errorf("stage1 的其余键必须原样到达，实际 %+v", s1)
	}
	if tuning.MaxConcurrentQueries != 3 || tuning.FPSampleCapacity != 5 {
		t.Errorf("tuning 的计数键必须原样到达，实际 %+v", tuning)
	}
	if tuning.AcquireTimeout != 33*time.Millisecond {
		t.Errorf("acquire_timeout_ms 必须按毫秒换算，实际 %s", tuning.AcquireTimeout)
	}
	if tuning.MinStage2Budget != 30*time.Millisecond {
		t.Errorf("min_stage2_budget_ms 必须按毫秒换算，实际 %s", tuning.MinStage2Budget)
	}
	if tuning.Breaker.FailureThreshold != 99 || tuning.Breaker.Open != 8888*time.Millisecond {
		t.Errorf("breaker 的两个键必须原样到达，实际 %+v", tuning.Breaker)
	}
}

// TestL3RepeatMissTTLZeroIsAnOperatorValue 守住反向陷阱：**合法的 0** 不被吞掉。
//
// `stage1.repeat_miss_ttl_ms` 的 0 是"关闭负缓存"，而它恰好也是 M0 的"未配置"。
// 两者在这里同值，因此**唯一**正确的写法是无条件写入（见实现注释）。
// 本用例钉住的是结果：0 到达运行时是 0，而不是被某个 `if v > 0` 守卫跳过之后
// 依赖"零值恰好也是 0"这种巧合——一旦 M8 把默认值改成非零，巧合立刻失效。
func TestL3RepeatMissTTLZeroIsAnOperatorValue(t *testing.T) {
	s1, _ := l3Stage1AndTuning(&config.SemanticCacheConfig{
		Stage1: config.SemanticStage1Config{RepeatMissTTLMS: 0, RepeatMissCapacity: 7},
	})
	if s1.RepeatMissTTL != 0 {
		t.Fatalf("显式 0 的 repeat_miss_ttl_ms 必须到达为 0（关闭负缓存），实际 %s", s1.RepeatMissTTL)
	}
	if s1.RepeatMissCapacity != 7 {
		t.Fatalf("同段其它键不能被 0 影响，实际 %d", s1.RepeatMissCapacity)
	}
}

// TestMinStage2BudgetDistinguishesAbsentFromExplicitZero 是缺陷 C-1 的**回归判据**。
//
// 缺陷：`min_stage2_budget_ms: 0` 与"不写这一项"装配出**同一个值**（都是
// M8 默认 20ms），于是"关掉预算门"这个合法运行点**无法从 YAML 表达**。
//
// 为什么 0 在这个键上是合法的：M8 的 `normalizeSemanticTuning` **特意用
// `< 0` 而不是 `<= 0`** 收敛它（其余准入键一律 `<= 0`），而 `admitStage2`
// 的判据是 `> 0` ⇒ **0 = 不做预算门**是设计意图，不是"没配"。
//
// 判据（逐条断言）：不写 ⇒ M8 默认 20ms（门开着）；写 0 ⇒ 0（门关着）；
// 写 n ⇒ n。前两条**必须不同**——相同就说明"是否配置"这一位又丢了。
func TestMinStage2BudgetDistinguishesAbsentFromExplicitZero(t *testing.T) {
	_, absent := l3Stage1AndTuning(&config.SemanticCacheConfig{})
	if absent.MinStage2Budget != wantL3MinStage2BudgetMS*time.Millisecond {
		t.Fatalf("不写该键时应生效 M8 默认 %dms，实际 %s", wantL3MinStage2BudgetMS, absent.MinStage2Budget)
	}
	zero := 0
	_, explicitZero := l3Stage1AndTuning(&config.SemanticCacheConfig{MinStage2BudgetMS: &zero})
	if explicitZero.MinStage2Budget != 0 {
		t.Fatalf("显式 min_stage2_budget_ms: 0 必须到达为 0（关闭预算门），实际 %s", explicitZero.MinStage2Budget)
	}
	if absent.MinStage2Budget == explicitZero.MinStage2Budget {
		t.Fatalf("「不写」与「显式 0」装配出了同一个生效值 %s —— 0 被静默吞掉，"+
			"「关闭预算门」这个合法运行点无法从 YAML 表达（缺陷 C-1 复发）", absent.MinStage2Budget)
	}
	fortyFour := 44
	_, explicit := l3Stage1AndTuning(&config.SemanticCacheConfig{MinStage2BudgetMS: &fortyFour})
	if explicit.MinStage2Budget != 44*time.Millisecond {
		t.Fatalf("显式 44 应生效 44ms，实际 %s", explicit.MinStage2Budget)
	}
}

// TestOnlyMinStage2BudgetUsesPointerPresence 守住"只改这一个键"的范围约束。
//
// 其余 12 个准入键的 0 在各自语义里就是"未配置"（见 docs/interfaces/config.md
// 的 13 键表），把它们也改成指针会**改掉既有语义**。本用例钉住这一点。
func TestOnlyMinStage2BudgetUsesPointerPresence(t *testing.T) {
	s1, tuning := l3Stage1AndTuning(&config.SemanticCacheConfig{})
	if tuning.MaxConcurrentQueries != 0 || tuning.AcquireTimeout != 0 || tuning.FPSampleCapacity != 0 ||
		tuning.Breaker.FailureThreshold != 0 || tuning.Breaker.Open != 0 ||
		s1.LocalBudget != 0 || s1.IndexRefresh != 0 || s1.IndexMaxEntries != 0 ||
		s1.PostingFanout != 0 || s1.RepeatMissCapacity != 0 || s1.RepeatMissTTL != 0 {
		t.Fatalf("除 min_stage2_budget_ms 之外的准入键在未配置时必须保持零值（由 M8 兜底），实际 %+v / %+v", s1, tuning)
	}
}

// TestUpstreamL3DefaultsMatchDocumentedLiterals 把"示例配置里写的默认值"与
// "实现里真的会兜底成的默认值"对起来。
//
// 它是上面两个用例的补集：那里断言装配层**不该**代替 M8 填默认值，这里断言
// M8 填出来的默认值就是文档记载的那些数。少了这一条，"装配层不填"这件事
// 只能靠人相信 M8 的默认值没被改过。
func TestUpstreamL3DefaultsMatchDocumentedLiterals(t *testing.T) {
	def := cache.DefaultSemanticTuning()
	for _, c := range []struct {
		name string
		got  int64
		want int64
	}{
		{"DefaultSemanticTuning().MaxConcurrentQueries", int64(def.MaxConcurrentQueries), wantL3MaxConcurrentQueries},
		{"DefaultSemanticTuning().AcquireTimeout", int64(def.AcquireTimeout / time.Millisecond), wantL3AcquireTimeoutMS},
		{"DefaultSemanticTuning().MinStage2Budget", int64(def.MinStage2Budget / time.Millisecond), wantL3MinStage2BudgetMS},
		{"DefaultSemanticTuning().FPSampleCapacity", int64(def.FPSampleCapacity), wantL3FPSampleCapacity},
		{"DefaultSemanticTuning().Breaker.FailureThreshold", int64(def.Breaker.FailureThreshold), wantL3BreakerThreshold},
		{"DefaultSemanticTuning().Breaker.Open", int64(def.Breaker.Open / time.Millisecond), wantL3BreakerOpenMS},
	} {
		if c.got != c.want {
			t.Errorf("%s 与示例配置/文档声明的 %d 不一致，实际 %d（改默认值必须同时改示例配置与文档）",
				c.name, c.want, c.got)
		}
	}

	s1def := cache.DefaultStage1Options()
	for _, c := range []struct {
		name string
		got  int64
		want int64
	}{
		{"DefaultStage1Options().IndexRefresh", int64(s1def.IndexRefresh / time.Millisecond), wantStage1IndexRefreshMS},
		{"DefaultStage1Options().IndexMaxEntries", int64(s1def.IndexMaxEntries), wantStage1IndexMaxEntries},
		{"DefaultStage1Options().PostingFanout", int64(s1def.PostingFanout), wantStage1PostingFanout},
		{"DefaultStage1Options().LocalBudget", int64(s1def.LocalBudget / time.Microsecond), wantStage1LocalBudgetUS},
		{"DefaultStage1Options().RepeatMissCapacity", int64(s1def.RepeatMissCapacity), wantStage1RepeatMissCap},
	} {
		if c.got != c.want {
			t.Errorf("%s 与示例配置/文档声明的 %d 不一致，实际 %d", c.name, c.want, c.got)
		}
	}
}

// TestServiceCurveStrategyNameMatchesRoutingEnum 守住 M0 与 M7 的策略名一致。
//
// M0 是纯数据模块，按依赖方向不能 import M7，所以 `routing.strategy` 的取值
// 在两个模块里各有一份字面量。两份漂移的症状是"配置校验通过、策略却匹配不上"，
// 于是 `service_curve` 静默退化成 weighted_cost——正是本次要消灭的缺陷类。
// 组合根是唯一同时 import 两者的地方，因此这条对应关系在这里被钉住。
func TestServiceCurveStrategyNameMatchesRoutingEnum(t *testing.T) {
	if config.RoutingStrategyServiceCurve != routing.StrategyServiceCurve {
		t.Fatalf("M0 的 RoutingStrategyServiceCurve=%q 与 M7 的 StrategyServiceCurve=%q 必须逐字相同",
			config.RoutingStrategyServiceCurve, routing.StrategyServiceCurve)
	}
}

func TestApplyPredictionGuardConfigWiring(t *testing.T) {
	sc := routing.DefaultConfig()
	applyPredictionGuardConfig(&sc, config.RoutingPredictionGuardConf{
		Enabled: true, Mode: "enforce", WindowSamples: 128, WindowTTLMS: 600000,
		MinSamples: 24, UnderestimateQuantile: 0.95, FallbackUnderestimateMS: 80,
		StaleAfterMS: 3000, StalePenaltyMS: 40, UncertaintyMS: 18,
	})
	pg := sc.PredictionGuard
	if !pg.Enabled || pg.Mode != "enforce" || pg.WindowSamples != 128 || pg.WindowTTLMS != 600000 || pg.MinSamples != 24 || pg.UnderestimateQuantile != 0.95 || pg.FallbackUnderestimateMS != 80 || pg.StaleAfterMS != 3000 || pg.StalePenaltyMS != 40 || pg.UncertaintyMS != 18 {
		t.Fatalf("M0 enforce parameters did not reach M7: %+v", pg)
	}
	if got := predictionGuardDescription(pg); got == "off" || !strings.Contains(got, "mode=enforce") {
		t.Fatalf("enabled guard must be visible in startup description: %q", got)
	}
}

// TestServiceCurveTierNamesMatchRoutingEnum 守住按档基线的档位名白名单。
//
// `routing.service_curve.baseline_*` 是按档位名查表的映射。档位名写错的后果是
// **静默失效**：M7 查不到就退化成"这一档没有基线"，报告里只看到预算来源变成
// provisional/candidates，没有任何一处报错。因此 M0 用白名单在加载阶段拦下它，
// 而白名单必须与 M7 的 `OutputClass.String()` 逐字一致——由本用例守住。
func TestServiceCurveTierNamesMatchRoutingEnum(t *testing.T) {
	want := []string{
		routing.OutputClassShort.String(),
		routing.OutputClassMedium.String(),
		routing.OutputClassLong.String(),
		routing.OutputClassXLong.String(),
	}
	got := config.RoutingServiceCurveTierNames
	if len(got) != len(want) {
		t.Fatalf("档位名数量不一致：M0 有 %v，M7 有 %v", got, want)
	}
	for i := range want {
		if got[i] != want[i] {
			t.Fatalf("第 %d 个档位名不一致：M0=%q M7=%q（全部 M0=%v M7=%v）", i, got[i], want[i], got, want)
		}
	}
}

// TestApplyServiceCurveConfigWiring 守住 `routing.service_curve` 的装配。
func TestApplyServiceCurveConfigWiring(t *testing.T) {
	// (a) 全缺省：M7 的 ServiceCurve 必须保持零值，让 NewScheduler 的
	// normalizeServiceCurveConfig 去填默认值（默认值只有一个真相来源）。
	sc := routing.DefaultConfig()
	applyServiceCurveConfig(&sc, config.RoutingServiceCurveConf{})
	if !reflect.DeepEqual(sc.ServiceCurve, routing.ServiceCurveConfig{}) {
		t.Fatalf("配置里没写 service_curve 时不得改动 M7 的配置，实际 %+v", sc.ServiceCurve)
	}
	if got := sc.ServiceCurve.ServiceCurveDescription(sc.Strategy); got != "off(strategy=weighted_cost)" {
		t.Fatalf("未选 service_curve 策略时必须报告 off，实际 %q", got)
	}

	// (b) 运营取值必须逐字段到达。
	ttl := 0 // 显式 0：不过期（合法运营取值，与"没写"不同）
	slope := 0.0
	tie := 0.0
	applyServiceCurveConfig(&sc, config.RoutingServiceCurveConf{
		DecodeExposureTraining:    true,
		WindowSamples:             128,
		WindowTTLMS:               &ttl,
		MinSamples:                12,
		KneeTolerance:             0.25,
		KneeSlopeDefault:          &slope,
		KneeFallbackStreams:       9,
		MaxAmplification:          2.5,
		TTFTBudgetRatio:           0.60,
		TPOTBudgetRatio:           0.75,
		GatewayDispatchOverheadMS: 3.5,
		BaselineWarmupSamples:     7,
		TieEpsilon:                &tie,
		BaselineTTFTP99MS:         map[string]float64{"short": 120, "long": 400},
		BaselinePureTPOTP99MS:     map[string]float64{"short": 9, "long": 21},
	})
	if sc.ServiceCurve.WindowSamples != 128 || sc.ServiceCurve.MinSamples != 12 ||
		!sc.ServiceCurve.DecodeExposureTraining ||
		sc.ServiceCurve.KneeTolerance != 0.25 || sc.ServiceCurve.KneeFallbackStreams != 9 ||
		sc.ServiceCurve.MaxAmplification != 2.5 || sc.ServiceCurve.TTFTBudgetRatio != 0.60 ||
		sc.ServiceCurve.TPOTBudgetRatio != 0.75 || sc.ServiceCurve.GatewayDispatchOverheadMS != 3.5 ||
		sc.ServiceCurve.BaselineWarmupSamples != 7 {
		t.Fatalf("service_curve 的普通数值键必须逐字段到达，实际 %+v", sc.ServiceCurve)
	}
	// 三个指针键：显式 0 必须到达为 0，而不是被 `> 0` 守卫跳过。
	if sc.ServiceCurve.WindowTTLMS != 0 {
		t.Errorf("显式 window_ttl_ms=0（不过期）必须到达为 0，实际 %d", sc.ServiceCurve.WindowTTLMS)
	}
	if sc.ServiceCurve.KneeSlopeDefault != 0 {
		t.Errorf("显式 knee_slope_default=0（不建模放大）必须到达为 0，实际 %v", sc.ServiceCurve.KneeSlopeDefault)
	}
	if sc.ServiceCurve.TieEpsilon != 0 {
		t.Errorf("显式 tie_epsilon=0（沿用 routing.tie_epsilon）必须到达为 0，实际 %v", sc.ServiceCurve.TieEpsilon)
	}
	if len(sc.ServiceCurve.BaselineTTFTP99MS) != 2 || sc.ServiceCurve.BaselineTTFTP99MS["long"] != 400 {
		t.Errorf("按档 TTFT 基线必须到达，实际 %v", sc.ServiceCurve.BaselineTTFTP99MS)
	}
	if len(sc.ServiceCurve.BaselinePureTPOTP99MS) != 2 || sc.ServiceCurve.BaselinePureTPOTP99MS["long"] != 21 {
		t.Errorf("按档纯解码 TPOT 基线必须到达，实际 %v", sc.ServiceCurve.BaselinePureTPOTP99MS)
	}

	// (c) 选中 service_curve 之后，生效形态必须被如实报出来（这是运维唯一
	// 能确认"配置到底生效成什么"的地方）。
	desc := sc.ServiceCurve.ServiceCurveDescription(config.RoutingStrategyServiceCurve)
	if desc == "" || desc[:3] != "on(" {
		t.Fatalf("选中 service_curve 时必须报告 on(...) 形态，实际 %q", desc)
	}
}

// TestServiceCurveDefaultsMatchDocumentedLiterals 守住 M7 声明、示例配置记载的
// service_curve 默认值没有被悄悄改掉。
func TestServiceCurveDefaultsMatchDocumentedLiterals(t *testing.T) {
	def := routing.DefaultServiceCurveConfig()
	for _, c := range []struct {
		name string
		got  float64
		want float64
	}{
		{"DefaultServiceCurveConfig().WindowSamples", float64(def.WindowSamples), wantServiceCurveWindow},
		{"DefaultServiceCurveConfig().MinSamples", float64(def.MinSamples), wantServiceCurveMinSamples},
		{"DefaultServiceCurveConfig().KneeTolerance", def.KneeTolerance, wantServiceCurveKneeTol},
		{"DefaultServiceCurveConfig().KneeSlopeDefault", def.KneeSlopeDefault, wantServiceCurveKneeSlope},
		{"DefaultServiceCurveConfig().MaxAmplification", def.MaxAmplification, wantServiceCurveMaxAmp},
		{"DefaultServiceCurveConfig().TTFTBudgetRatio", def.TTFTBudgetRatio, wantServiceCurveTTFTRatio},
		{"DefaultServiceCurveConfig().TPOTBudgetRatio", def.TPOTBudgetRatio, wantServiceCurveTPOTRatio},
		{"DefaultServiceCurveConfig().BaselineWarmupSamples", float64(def.BaselineWarmupSamples), wantServiceCurveWarmupSmpls},
	} {
		if c.got != c.want {
			t.Errorf("%s 与示例配置/文档声明的 %v 不一致，实际 %v", c.name, c.want, c.got)
		}
	}
}
