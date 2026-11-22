package cache

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"regexp"
	"strings"
	"unicode/utf8"
)

var temporalQuestion = regexp.MustCompile(`(?i)今天|今日|明天|昨天|当前|实时|最新|现在|目前|此刻|近日|截至|至今|本周|本月|本年度|\b(today|yesterday|tomorrow|right now|real[- ]time|current|currently|latest|as of|this week|this month)\b`)

// semanticRequestAllowed applies the same eligibility to reads and learning.
func (s *semanticCache) semanticRequestAllowed(in SemanticInput) bool {
	if limit := s.opts.MaxTemperature; limit != nil {
		t := in.Parameters.Temperature
		if t == nil || !(*t >= 0 && *t <= *limit) {
			return false
		}
	}
	if !s.opts.SingleTurnOnly && !s.opts.SkipTemporal {
		return true
	}
	if s.opts.SingleTurnOnly && len(in.Parameters.Tools) > 0 {
		return false
	}
	var messages []struct {
		Role         string          `json:"role"`
		Content      json.RawMessage `json:"content"`
		ToolCalls    json.RawMessage `json:"tool_calls"`
		FunctionCall json.RawMessage `json:"function_call"`
	}
	if json.Unmarshal(in.NormalizedMessages, &messages) != nil {
		return false
	}
	user := false
	for _, m := range messages {
		if s.opts.SingleTurnOnly && (len(m.ToolCalls) != 0 || len(m.FunctionCall) != 0) {
			return false
		}
		if !s.opts.SingleTurnOnly && m.Role != "user" {
			continue
		}
		var text string
		if len(m.Content) == 0 || m.Content[0] != '"' || json.Unmarshal(m.Content, &text) != nil {
			return false
		}
		switch m.Role {
		case "system", "developer":
			if user && s.opts.SingleTurnOnly {
				return false
			}
		case "user":
			if (user && s.opts.SingleTurnOnly) || strings.TrimSpace(text) == "" || s.opts.SkipTemporal && temporalQuestion.MatchString(text) {
				return false
			}
			user = true
		default:
			return false
		}
	}
	return user
}

// Isolation hashes complete role-framed instructions, including content beyond
// the scoring context window. Concatenated text cannot alias message boundaries.
func semanticExactPromptScope(normalized []byte) string {
	var messages []struct {
		Role    string
		Content json.RawMessage
	}
	digest := sha256.New()
	if json.Unmarshal(normalized, &messages) == nil {
		for _, msg := range messages {
			if msg.Role == "system" || msg.Role == "developer" {
				writeSemanticRerankKey(digest, msg.Role)
				writeSemanticRerankKey(digest, string(msg.Content))
			}
		}
	}
	return hex.EncodeToString(digest.Sum(nil)[:16])
}

func semanticCandidateAllowed(opts SemanticOptions, query, candidate semanticEntry, cosine float64) bool {
	if cosine < opts.MinCosine || opts.strictCompletion && !completeStopAnswer(candidate.Value) {
		return false
	}
	return semanticLengthAllowed(query.Question, candidate.Question, opts.MinLengthRatio, opts.MaxLengthRatio)
}

func semanticLengthAllowed(query, candidate string, minRatio, maxRatio float64) bool {
	if minRatio == 0 && maxRatio == 0 {
		return true
	}
	length := utf8.RuneCountInString(query)
	if length == 0 {
		return false
	}
	ratio := float64(utf8.RuneCountInString(candidate)) / float64(length)
	return (minRatio == 0 || ratio >= minRatio) && (maxRatio == 0 || ratio <= maxRatio)
}
