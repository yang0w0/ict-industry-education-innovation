// --- 模块边界声明 ---
// 模块: M7 调度 (internal/routing/)
// 职责: 解码工作量投影与只读新旧公式对照。
// 接口文档: docs/interfaces/routing.md
// ---
package routing

import "math"

const (
	DecodeLoadLegacy     = "legacy"
	DecodeLoadShadow     = "shadow"
	DecodeLoadOutputOnly = "output_only"
)

// DecodeLoadComparison holds two calculations from the same decision snapshot.
// Backlog is a historical output-share estimate, not a live decoder queue.
// Predictions use the source/unit of the enclosing service-curve candidate.
type DecodeLoadComparison struct {
	Mode                         string  `json:"mode"`
	BacklogSource                string  `json:"backlog_source"`
	BacklogOutputUnits           float64 `json:"backlog_output_units"`
	LegacyBacklogOutputUnits     float64 `json:"legacy_backlog_output_units"`
	OutputOnlyBacklogOutputUnits float64 `json:"output_only_backlog_output_units"`
	PromptUnits                  int     `json:"prompt_units"`
	ExpectedOutputUnits          int     `json:"expected_output_units"`
	SafetyMarginUnits            int     `json:"safety_margin_units"`
	LegacyLoad                   float64 `json:"legacy_load"`
	OutputOnlyLoad               float64 `json:"output_only_load"`
	LegacyAmplification          float64 `json:"legacy_amplification"`
	OutputOnlyAmplification      float64 `json:"output_only_amplification"`
	LegacyTPOTMS                 float64 `json:"legacy_tpot_ms"`
	OutputOnlyTPOTMS             float64 `json:"output_only_tpot_ms"`
	Knee                         float64 `json:"knee"`
	KneeSource                   string  `json:"knee_source"`
	Slope                        float64 `json:"slope"`
	TokensPerStream              float64 `json:"tokens_per_stream"`
	LegacyTokensPerStream        float64 `json:"legacy_tokens_per_stream"`
	OutputOnlyTokensPerStream    float64 `json:"output_only_tokens_per_stream"`
}

// decodeLoadAmplification is shared by scoring and the read-only comparison.
// Keep the legacy arithmetic order: shadow must not change existing picks.
func decodeLoadAmplification(load, streams, tokensPerStream, knee, slope, maxAmp float64) float64 {
	ampStreams := 1.0
	if excess := streams - knee; excess > 0 {
		ampStreams = 1 + slope*excess
	}
	ampLoad := 1.0
	if tokensPerStream > 0 {
		if excess := (load - knee*tokensPerStream) / tokensPerStream; excess > 0 {
			ampLoad = 1 + slope*excess
		}
	}
	amp := math.Max(ampStreams, ampLoad)
	if amp > maxAmp {
		amp = maxAmp
	}
	if amp < 1 {
		amp = 1
	}
	return amp
}

func finitePositive(x float64) float64 {
	if x <= 0 || math.IsNaN(x) || math.IsInf(x, 0) {
		return 0
	}
	return x
}
