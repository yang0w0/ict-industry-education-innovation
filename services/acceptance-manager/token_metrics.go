package main

import (
	"encoding/hex"
	"math"
)

const tokenObservationProfileOff = "off"
const tokenObservationProfileVerified = "visible-logprobs-bytes-v1"

func normalizedTokenProfile(p string) string {
	if p == "" {
		return tokenObservationProfileOff
	}
	return p
}
func validTokenProfile(p string) bool {
	p = normalizedTokenProfile(p)
	return p == tokenObservationProfileOff || p == tokenObservationProfileVerified
}

type tokenObservation struct {
	Profile                 string   `json:"profile"`
	State                   string   `json:"state"`
	Reason                  string   `json:"reason"`
	TokenCountSource        string   `json:"token_count_source"`
	UsageCompletionTokens   *int     `json:"usage_completion_tokens"`
	VisibleLogprobTokens    int      `json:"visible_logprob_tokens"`
	ContentBytes            int64    `json:"content_bytes"`
	TokenBytes              int64    `json:"token_bytes"`
	ContentSHA256           string   `json:"content_sha256"`
	TokenBytesSHA256        string   `json:"token_bytes_sha256"`
	ContentEvents           int      `json:"content_events"`
	FirstContentEventTokens int      `json:"first_content_event_tokens"`
	TimingBasis             string   `json:"timing_basis"`
	TPOTMS                  *float64 `json:"tpot_ms"`
}

func qualifiedTPOT(s liveSample, profile string) (*float64, string) {
	if normalizedTokenProfile(profile) != tokenObservationProfileVerified {
		return nil, "profile_off"
	}
	if s.MockWorkUnits {
		return nil, "mock_work_units"
	}
	if s.Cache == "HIT" || s.Cache == "MERGED" || s.Cache == "hit" || s.Cache == "merged" {
		return nil, "cache_replay"
	}
	if s.Status == nil || *s.Status != 200 {
		return nil, "http_error"
	}
	if !s.Complete || s.Failed || s.Class != "success" {
		return nil, "incomplete_response"
	}
	o := s.TokenObservation
	if o == nil {
		return nil, "missing_token_observation"
	}
	if o.Profile != profile {
		return nil, "profile_mismatch"
	}
	if o.State != "valid" || o.Reason != "" {
		reason := o.Reason
		if reason == "" {
			reason = "token_observation_unavailable"
		}
		return nil, reason
	}
	if o.TokenCountSource != "upstream_usage_verified_visible_logprobs" || o.TimingBasis != "content_event_receive_estimate" {
		return nil, "unqualified_token_source"
	}
	if o.UsageCompletionTokens == nil || *o.UsageCompletionTokens <= 1 {
		return nil, "insufficient_tokens"
	}
	n := *o.UsageCompletionTokens
	if n > 1<<20 || n != o.VisibleLogprobTokens || n != s.OutputUnits || !s.UsageObserved || !s.OutputUnitsValid {
		return nil, "token_count_mismatch"
	}
	if o.ContentBytes <= 0 || o.ContentBytes > 4<<20 || o.ContentBytes != o.TokenBytes || len(o.ContentSHA256) != 64 || o.ContentSHA256 != o.TokenBytesSHA256 {
		return nil, "token_bytes_mismatch"
	}
	if _, e := hex.DecodeString(o.ContentSHA256); e != nil {
		return nil, "token_bytes_mismatch"
	}
	if o.ContentEvents <= 1 {
		return nil, "single_content_event"
	}
	if o.FirstContentEventTokens != 1 || o.ContentEvents > n {
		return nil, "ambiguous_content_event_tokens"
	}
	if !s.FirstContentObserved || s.FirstContentNS == nil || s.LastContentNS == nil || *s.LastContentNS <= *s.FirstContentNS {
		return nil, "unresolved_content_clock"
	}
	v := float64(*s.LastContentNS-*s.FirstContentNS) / 1e6 / float64(n-1)
	if !validNumber(o.TPOTMS) || *o.TPOTMS <= 0 || math.Abs(*o.TPOTMS-v) > math.Max(1e-9, math.Abs(v)*1e-9) {
		return nil, "token_metric_clock_mismatch"
	}
	return &v, ""
}

func sanitizeTokenMetric(s *liveSample, profile string) {
	s.TPOT, s.TPOTUnavailableReason = qualifiedTPOT(*s, normalizedTokenProfile(profile))
}
func tokenMetricLimitation(profile string) string {
	if normalizedTokenProfile(profile) == tokenObservationProfileVerified {
		return "usage token count verified against generated-token logprob bytes; receive-chunk timing is an estimate; unsupported/ambiguous observations remain unavailable"
	}
	return "reliable token observation profile is off; generation window and Mock work units are separate; no real-token TPOT"
}
