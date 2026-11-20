package registry

import "testing"

func TestParsePrometheusMetricPair(t *testing.T) {
	const engine0 = "latency_count{engine=\"0\",model_name=\"qwen\"} 120\n" +
		"latency_sum{model_name=\"qwen\",engine=\"0\"} 2.5\n"
	const engine1 = "latency_sum{model_name=\"qwen\",engine=\"1\"} 9\n" +
		"latency_count{model_name=\"qwen\",engine=\"1\"} 200\n"
	for _, tc := range []struct {
		name, body string
		filters    map[string]string
		wantSum    float64
		wantCount  float64
		ok         bool
	}{
		{"different label order", engine0, map[string]string{"model_name": "qwen"}, 2.5, 120, true},
		{"unmatched sum ignored", "latency_sum{engine=\"1\",model_name=\"qwen\"} 9\n" + engine0, nil, 2.5, 120, true},
		{"engine filter selects a pair", engine0 + engine1, map[string]string{"engine": "1", "model_name": "qwen"}, 9, 200, true},
		{"ambiguous engines", engine0 + engine1, map[string]string{"model_name": "qwen"}, 0, 0, false},
		{"cannot pair across engines", "latency_sum{engine=\"1\"} 9\nlatency_count{engine=\"0\"} 120", nil, 0, 0, false},
		{"cannot pair across models", "latency_sum{model_name=\"other\"} 9\nlatency_count{model_name=\"qwen\"} 120", nil, 0, 0, false},
		{"missing label differs from empty", "latency_sum 2\nlatency_count{engine=\"\"} 10", nil, 0, 0, false},
		{"empty filter still requires label", "latency_sum 2\nlatency_count 10", map[string]string{"engine": ""}, 0, 0, false},
		{"duplicated series", engine0 + "latency_sum{engine=\"0\",model_name=\"qwen\"} 3.5", nil, 0, 0, false},
		{"nonfinite pair", "latency_sum NaN\nlatency_count 120", nil, 0, 0, false},
		{"unlabeled pair", "latency_sum 2\nlatency_count 10", nil, 2, 10, true},
		{"escaped and quoted delimiters", "latency_sum{engine=\"a},\\\"b\\n\"} 2\nlatency_count{engine=\"a},\\\"b\\n\"} 10", nil, 2, 10, true},
		{"escaped newline differs from literal n", "latency_sum{engine=\"a\\nb\"} 2\nlatency_count{engine=\"anb\"} 10", nil, 0, 0, false},
		{"malformed duplicated labels", "latency_sum{engine=\"1\",engine=\"0\"} 2\nlatency_count{engine=\"0\"} 10", nil, 0, 0, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			sum, count, ok := ParsePrometheusMetricPair(tc.body, "latency_sum", "latency_count", tc.filters)
			if sum != tc.wantSum || count != tc.wantCount || ok != tc.ok {
				t.Fatalf("got (%v, %v, %v), want (%v, %v, %v)", sum, count, ok, tc.wantSum, tc.wantCount, tc.ok)
			}
		})
	}
}

func TestPrometheusMetricRejectsNonFiniteSamples(t *testing.T) {
	for _, value := range []string{"NaN", "+Inf", "-Inf"} {
		t.Run(value, func(t *testing.T) {
			if got, ok := ParsePrometheusMetric("load "+value+"\n", "load", nil); ok {
				t.Fatalf("non-finite sample marked usable: %v", got)
			}
		})
	}
}
