package api

import (
	"io"
	"net/http/httptest"
	"testing"
	"time"

	"maas-smart-gateway/internal/backend"
	"maas-smart-gateway/internal/registry"
)

func TestFinishRequestWithTimingRecordsOnlySuccessfulTPOT(t *testing.T) {
	cfg := testConfig()
	reg := registry.New(cfg, registry.Options{EWMAAlpha: 0.5})
	s := testServer(cfg)
	s.reg = reg
	inst := reg.Get("e1")

	inst.OnRequestStart()
	s.finishRequestWithTiming(inst, 120, 16, false)
	got := inst.Snapshot().Signals
	if got.EWMATPOTMS != 16 || got.EWMATPOTSamples != 1 {
		t.Fatalf("成功流式请求应写入 TPOT 样本，实际 %+v", got)
	}

	inst.OnRequestStart()
	s.finishRequestWithTiming(inst, 10000, 10000, true)
	got = inst.Snapshot().Signals
	if got.EWMATPOTMS != 16 || got.EWMATPOTSamples != 1 {
		t.Fatalf("失败请求不得污染 TPOT 样本，实际 %+v", got)
	}
}

func TestPipeStreamMeasuresAndRecordsTPOTFromUsage(t *testing.T) {
	cfg := testConfig()
	reg := registry.New(cfg, registry.Options{EWMAAlpha: 0.5})
	s := testServer(cfg)
	s.reg = reg
	inst := reg.Get("e1")
	inst.OnRequestStart()

	stream := &delayedSSEStream{chunks: [][]byte{
		[]byte("data: {\"choices\":[{\"delta\":{\"content\":\"one\"}}]}\n\n"),
		[]byte("data: {\"choices\":[],\"usage\":{\"prompt_tokens\":1,\"completion_tokens\":3,\"total_tokens\":4}}\n\n"),
		[]byte("data: [DONE]\n\n"),
	}}
	resp := &backend.Response{Stream: stream}
	rec := httptest.NewRecorder()
	req := httptest.NewRequest("POST", "/v1/chat/completions", nil)
	s.pipeStream(rec, req, resp, map[string]any{
		"model": "m1", "backend_id": "e1",
	}, time.Now(), "req-tpot", "e1", inst, nil, false, nil, streamCacheCtx{})

	got := inst.Snapshot().Signals
	if got.EWMATPOTSamples != 1 || got.EWMATPOTMS <= 0 {
		t.Fatalf("完整 SSE + usage 应写入正 TPOT 样本，实际 %+v", got)
	}
}

// delayedSSEStream 每次只给出一个 SSE 事件，避免 bufio 一次读完而无法验证
// 首 Token 与流结束之间的真实时间差。
type delayedSSEStream struct {
	chunks [][]byte
	index  int
}

func (s *delayedSSEStream) Read(p []byte) (int, error) {
	if s.index >= len(s.chunks) {
		return 0, io.EOF
	}
	time.Sleep(12 * time.Millisecond)
	chunk := s.chunks[s.index]
	s.index++
	return copy(p, chunk), nil
}

func (s *delayedSSEStream) Close() error { return nil }
