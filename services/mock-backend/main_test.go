package main

import (
	"net/http/httptest"
	"strings"
	"testing"
)

func TestMetricsModelNameDefaultsAndOverride(t *testing.T) {
	for _, tc := range []struct {
		name  string
		model string
		want  string
	}{
		{name: "historical default", want: "mock"},
		{name: "configured model", model: "qwen2.5-14b-instruct", want: "qwen2.5-14b-instruct"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			e := newEngine("mock-a")
			e.modelName = tc.model
			rr := httptest.NewRecorder()
			e.handleMetrics(rr, httptest.NewRequest("GET", "/metrics", nil))
			if got := rr.Body.String(); !strings.Contains(got, `model_name="`+tc.want+`"`) {
				t.Fatalf("指标未使用期望 model_name %q: %s", tc.want, got)
			}
		})
	}
}
