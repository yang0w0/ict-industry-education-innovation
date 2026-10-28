package registry

import (
	"testing"

	"maas-smart-gateway/internal/config"
)

// mkModel 构造一个测试用模型声明。
//
// MaxContext 与 testRegistry 中的值保持一致（32768）：否则"应用同一份拓扑"
// 会因为上下文上限不同而被判定为一次真实变更，幂等性测试就失去了意义。
func mkModel(name string, endpoints ...config.EndpointConfig) config.ModelConfig {
	return config.ModelConfig{
		Name:         name,
		BackendModel: name,
		MaxContext:   32768,
		Endpoints:    endpoints,
	}
}

func mkEP(id, url string) config.EndpointConfig {
	return config.EndpointConfig{ID: id, URL: url, Weight: 1}
}

// TestUpsertModelAddsAndUpdates 验证运行时新增与更新。
func TestUpsertModelAddsAndUpdates(t *testing.T) {
	reg := testRegistry()

	added, updated := reg.UpsertModel(mkModel("m2", mkEP("e3", "http://127.0.0.1:9003")))
	if added != 1 || updated != 0 {
		t.Fatalf("新增模型应新增 1 个实例，实际 added=%d updated=%d", added, updated)
	}
	if got := len(reg.Instances("m2")); got != 1 {
		t.Errorf("m2 应有 1 个实例，实际 %d", got)
	}
	if _, ok := reg.ModelConfig("m2"); !ok {
		t.Error("m2 的模型配置应可查")
	}

	// 更新同一实例的 URL：应当更新而不是新增，且**不能重建实例**
	// （重建会丢掉 EWMA 与熔断状态，让在线实例被当成冷节点）。
	inst := reg.Get("e3")
	inst.OnRequestEnd(0.5, 400, false)
	beforeSamples := inst.Snapshot().Signals.EWMASamples

	added2, updated2 := reg.UpsertModel(mkModel("m2",
		mkEP("e3", "http://127.0.0.1:9103"),
		mkEP("e4", "http://127.0.0.1:9004"),
	))
	if added2 != 1 {
		t.Errorf("应新增 1 个实例（e4），实际 %d", added2)
	}
	if updated2 != 1 {
		t.Errorf("应更新 1 个实例（e3 的 URL 变了），实际 %d", updated2)
	}
	if len(reg.Instances("m2")) != 2 {
		t.Errorf("m2 应有 2 个实例，实际 %d", len(reg.Instances("m2")))
	}
	if got := reg.Get("e3").Snapshot(); got.URL != "http://127.0.0.1:9103" {
		t.Errorf("e3 的 URL 应已更新，实际 %s", got.URL)
	}
	if got := reg.Get("e3").Snapshot().Signals.EWMASamples; got != beforeSamples {
		t.Errorf("更新不应重置运行期状态：EWMA 样本数从 %d 变成 %d", beforeSamples, got)
	}
}

// TestUpsertModelRemovesAbsentEndpoints 验证"声明式"语义：配置里没有的实例会被移除。
//
// 这条很关键。若只增不减，随时间推移会积累一批 API 上早已删除、
// 但仍会收到流量的"幽灵实例"——最难排查的一类问题：配置文件里找不到它，
// 但它确实在接流量。
func TestUpsertModelRemovesAbsentEndpoints(t *testing.T) {
	reg := testRegistry()
	// m1 原本有 e1、e2。
	if got := len(reg.Instances("m1")); got != 2 {
		t.Fatalf("前置条件不成立：m1 应有 2 个实例，实际 %d", got)
	}

	reg.UpsertModel(mkModel("m1", mkEP("e1", "http://127.0.0.1:9001")))

	views := reg.Instances("m1")
	if len(views) != 1 {
		t.Fatalf("配置里只剩 e1，实例数应为 1，实际 %d（出现幽灵实例）", len(views))
	}
	if views[0].ID != "e1" {
		t.Errorf("保留的应是 e1，实际 %s", views[0].ID)
	}
	if reg.Get("e2") != nil {
		t.Error("被移除的实例不应仍能通过 ID 查到——" +
			"否则 byID 索引会让请求被导向一个已下线的地址")
	}
}

// TestRemoveModel 验证摘除模型会同时清理 ID 索引。
func TestRemoveModel(t *testing.T) {
	reg := testRegistry()
	removed := reg.RemoveModel("m1")
	if removed != 2 {
		t.Errorf("应移除 2 个实例，实际 %d", removed)
	}
	if len(reg.Instances("m1")) != 0 {
		t.Error("模型移除后不应还有实例")
	}
	if reg.Get("e1") != nil || reg.Get("e2") != nil {
		t.Error("模型移除后其实例不应仍能通过 ID 查到")
	}
	if _, ok := reg.ModelConfig("m1"); ok {
		t.Error("模型移除后配置不应仍可查，否则 /v1/models 会列出一个 502 的模型")
	}
	// 移除不存在的模型不应 panic。
	if got := reg.RemoveModel("不存在"); got != 0 {
		t.Errorf("移除不存在的模型应返回 0，实际 %d", got)
	}
}

// TestRemoveEndpoint 验证单实例摘除。
func TestRemoveEndpoint(t *testing.T) {
	reg := testRegistry()
	if !reg.RemoveEndpoint("e2") {
		t.Fatal("e2 应被移除")
	}
	if reg.RemoveEndpoint("e2") {
		t.Error("重复移除应返回 false")
	}
	if got := len(reg.Instances("m1")); got != 1 {
		t.Errorf("m1 应剩 1 个实例，实际 %d", got)
	}
}

// TestApplyTopologyDeclarative 验证整体应用拓扑的声明式语义与变更摘要。
func TestApplyTopologyDeclarative(t *testing.T) {
	reg := testRegistry()

	diff := reg.ApplyTopology([]config.ModelConfig{
		// m1 保留但只留 e1。
		mkModel("m1", mkEP("e1", "http://127.0.0.1:9001")),
		// m3 是全新的。
		mkModel("m3", mkEP("e9", "http://127.0.0.1:9009")),
		// 没有任何实例的模型应被跳过，而不是注册出一个永远 502 的模型。
		mkModel("empty"),
	})

	if len(diff.AddedModels) != 1 || diff.AddedModels[0] != "m3" {
		t.Errorf("应新增模型 m3，实际 %v", diff.AddedModels)
	}
	if len(diff.RemovedModels) != 0 {
		t.Errorf("m1 仍在声明中，不应被整体移除，实际移除 %v", diff.RemovedModels)
	}
	if diff.RemovedEndpoints != 1 {
		t.Errorf("e2 应从 m1 中移除，实际移除 %d 个", diff.RemovedEndpoints)
	}
	if len(diff.Skipped) != 1 {
		t.Errorf("没有实例的模型应被跳过并记录，实际 %v", diff.Skipped)
	}

	if got := len(reg.Instances("m1")); got != 1 {
		t.Errorf("m1 应剩 1 个实例，实际 %d", got)
	}
	if got := len(reg.Instances("m3")); got != 1 {
		t.Errorf("m3 应有 1 个实例，实际 %d", got)
	}
	if len(reg.Instances("empty")) != 0 {
		t.Error("没有实例的模型不应被注册")
	}
}

// TestApplyTopologyIsIdempotent 验证重复应用同一份拓扑不会产生变更。
//
// 热加载天然会被重复调用（例如定时比对文件、或运维手抖点两次）。
// 若不幂等，每次调用都会"重建"实例并重置 EWMA，让调度器持续看到冷节点。
func TestApplyTopologyIsIdempotent(t *testing.T) {
	reg := testRegistry()
	model := mkModel("m1", mkEP("e1", "http://127.0.0.1:9001"), mkEP("e2", "http://127.0.0.1:9002"))
	model.BackendModel = "b1"
	topo := []config.ModelConfig{
		model,
	}

	first := reg.ApplyTopology(topo)
	// 首次应用不应报"更新"（实例本来就一致）。
	if first.UpdatedEndpoints != 0 {
		t.Errorf("首次应用一致拓扑不应产生更新，实际 %d", first.UpdatedEndpoints)
	}

	second := reg.ApplyTopology(topo)
	if !second.Empty() {
		t.Errorf("重复应用同一拓扑应无变更，实际 %+v —— "+
			"非幂等会让每次热加载都重置实例状态", second)
	}
}

func TestPredictionIdentityGenerationFollowsBackendLifecycle(t *testing.T) {
	reg := testRegistry()
	model := config.ModelConfig{
		Name: "m1", BackendModel: "engine-a", CacheRevision: "weights-r1", MaxContext: 32768,
		Endpoints: []config.EndpointConfig{mkEP("e1", "http://127.0.0.1:9001"), mkEP("e2", "http://127.0.0.1:9002")},
	}
	reg.ApplyTopology([]config.ModelConfig{model})
	initial := reg.Get("e1").Snapshot()
	if initial.IdentityGeneration == 0 || initial.BackendModel != "engine-a" || initial.Revision != "weights-r1" {
		t.Fatalf("missing backend identity snapshot: %+v", initial)
	}

	reg.ApplyTopology([]config.ModelConfig{model})
	if got := reg.Get("e1").Snapshot().IdentityGeneration; got != initial.IdentityGeneration {
		t.Fatalf("unchanged reload changed identity generation: %d -> %d", initial.IdentityGeneration, got)
	}

	changed := model
	changed.Endpoints = append([]config.EndpointConfig(nil), model.Endpoints...)
	changed.Endpoints[0].URL = "http://127.0.0.1:9101"
	reg.ApplyTopology([]config.ModelConfig{changed})
	urlGeneration := reg.Get("e1").Snapshot().IdentityGeneration
	if urlGeneration == initial.IdentityGeneration {
		t.Fatal("URL change must advance backend identity generation")
	}

	changed.BackendModel = "engine-b"
	reg.ApplyTopology([]config.ModelConfig{changed})
	modelGeneration := reg.Get("e1").Snapshot().IdentityGeneration
	if modelGeneration == urlGeneration {
		t.Fatal("backend model change must advance backend identity generation")
	}

	changed.CacheRevision = "weights-r2"
	reg.ApplyTopology([]config.ModelConfig{changed})
	revisionGeneration := reg.Get("e1").Snapshot().IdentityGeneration
	if revisionGeneration == modelGeneration {
		t.Fatal("revision change must advance backend identity generation")
	}

	reg.RemoveEndpoint("e1")
	changed.Endpoints = []config.EndpointConfig{changed.Endpoints[0], changed.Endpoints[1]}
	reg.UpsertModel(changed)
	readded := reg.Get("e1").Snapshot()
	if readded.IdentityGeneration == revisionGeneration {
		t.Fatal("delete and re-register must start a new identity generation")
	}
}

// TestUpsertModelRejectsDuplicateIDAcrossModels 验证跨模型的实例 ID 冲突被拒绝。
//
// 实例 ID 是全局唯一的索引键。若允许两个模型共用同一 ID，
// byID 会指向后写入的那个，导致指标与日志把请求记到错误的实例上。
func TestUpsertModelRejectsDuplicateIDAcrossModels(t *testing.T) {
	reg := testRegistry()
	// e1 已属于 m1，这里让 m2 也想用 e1。
	added, _ := reg.UpsertModel(mkModel("m2", mkEP("e1", "http://127.0.0.1:9999")))

	if added != 0 {
		t.Errorf("跨模型复用实例 ID 应被拒绝，实际新增了 %d 个", added)
	}
	if got := len(reg.Instances("m2")); got != 0 {
		t.Errorf("m2 不应获得任何实例，实际 %d", got)
	}
	// 原实例必须保持原样，不能被悄悄改到别的模型名下。
	if got := reg.Get("e1").Snapshot(); got.Model != "m1" || got.URL != "http://127.0.0.1:9001" {
		t.Errorf("e1 被错误地改动: model=%s url=%s", got.Model, got.URL)
	}
}
