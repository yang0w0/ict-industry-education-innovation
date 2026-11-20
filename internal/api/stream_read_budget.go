package api

import (
	"bufio"
	"bytes"
	"encoding/json"
	"errors"
	"time"

	"maas-smart-gateway/internal/backend"
)

var (
	errStreamFirstVisibleTimeout = errors.New("upstream first visible event timed out")
	errStreamIdleTimeout         = errors.New("upstream stream progress timed out")
)

// streamReadBudget belongs to the sole upstream reader. Only time spent
// waiting on source input consumes a budget, so downstream write/flush and
// semantic selection cannot be misclassified as source stalls.
type streamReadBudget struct {
	first, idle time.Duration
	remaining   time.Duration
	progressed  bool
	events      sseVisibilityObserver
}

func newStreamReadBudget(firstMS, idleMS int) *streamReadBudget {
	if firstMS == 0 && idleMS == 0 {
		return nil
	}
	first, idle := time.Duration(firstMS)*time.Millisecond, time.Duration(idleMS)*time.Millisecond
	return &streamReadBudget{first: first, idle: idle, remaining: first, events: sseVisibilityObserver{limit: 1 << 20}}
}

func (b *streamReadBudget) readLine(reader *bufio.Reader, response *backend.Response) ([]byte, error) {
	if b == nil {
		return reader.ReadBytes('\n')
	}
	budget := b.first
	if b.progressed {
		budget = b.idle
	}
	var line []byte
	var err error
	if budget > 0 && !bufferedSSELineReady(reader) {
		line, err = b.readWithDeadline(reader, response)
	} else {
		line, err = reader.ReadBytes('\n')
	}
	if err == nil {
		b.observe(line)
	}
	return line, err
}

func (b *streamReadBudget) readWithDeadline(reader *bufio.Reader, response *backend.Response) ([]byte, error) {
	timeout := errStreamFirstVisibleTimeout
	if b.progressed {
		timeout = errStreamIdleTimeout
	}
	if b.remaining <= 0 {
		response.Abort()
		return nil, timeout
	}
	started := time.Now()
	aborted := make(chan struct{})
	timer := time.AfterFunc(b.remaining, func() {
		response.Abort()
		close(aborted)
	})
	line, err := reader.ReadBytes('\n')
	if !timer.Stop() {
		<-aborted
		return nil, timeout
	}
	b.remaining -= time.Since(started)
	return line, err
}

func (b *streamReadBudget) observe(line []byte) {
	if b != nil && (!b.progressed || b.idle > 0) && streamEventHasProgress(b.events.collect(line)) {
		b.progressed = true
		b.remaining = b.idle
	}
}

func streamEventHasProgress(frame []byte) bool {
	if len(frame) == 0 {
		return false
	}
	type toolDelta struct {
		Name      string `json:"name"`
		Arguments string `json:"arguments"`
	}
	var event struct {
		Error   json.RawMessage `json:"error"`
		Choices []struct {
			Delta struct {
				Content      json.RawMessage `json:"content"`
				FunctionCall toolDelta       `json:"function_call"`
				ToolCalls    []struct {
					Function toolDelta `json:"function"`
				} `json:"tool_calls"`
			} `json:"delta"`
		} `json:"choices"`
	}
	if json.Unmarshal(sseFrameData(frame), &event) != nil || len(event.Error) != 0 && !bytes.Equal(event.Error, []byte("null")) {
		return false
	}
	for _, choice := range event.Choices {
		content := choice.Delta.Content
		if len(content) > 2 && (content[0] == '"' ||
			content[0] == '[' && len(bytes.TrimSpace(content[1:len(content)-1])) > 0) {
			return true
		}
		if choice.Delta.FunctionCall.Name != "" || choice.Delta.FunctionCall.Arguments != "" {
			return true
		}
		for _, call := range choice.Delta.ToolCalls {
			if call.Function.Name != "" || call.Function.Arguments != "" {
				return true
			}
		}
	}
	return false
}
