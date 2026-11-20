package api

import (
	"bytes"
	"encoding/json"
	"strings"
	"unicode/utf8"
)

func isSSEDoneLine(line []byte) bool {
	line = bytes.TrimSpace(line)
	return bytes.HasPrefix(line, []byte("data:")) && bytes.Equal(bytes.TrimSpace(line[len("data:"):]), []byte("[DONE]"))
}

// cacheStreamObject rejects ambiguity before normalization can erase it.
// sseJSONField also rejects duplicate, escaped and case-aliased field names.
func cacheStreamObject(raw []byte, allowed ...string) (map[string]json.RawMessage, bool) {
	var object map[string]json.RawMessage
	if json.Unmarshal(raw, &object) != nil || object == nil {
		return nil, false
	}
	for key := range object {
		known := false
		for _, name := range allowed {
			if key == name {
				known = true
				break
			}
		}
		if !known {
			return nil, false
		}
		if _, ok := sseJSONField(raw, []byte(key)); !ok {
			return nil, false
		}
	}
	return object, true
}

// cacheStreamEnvelope proves the original SSE is one completed ordinary text
// choice. A synthesized finish_reason must never serve as completion evidence.
// It runs only during bounded cache extraction, after forwarding the source.
func cacheStreamEnvelope(raw []byte, guarded bool) [][]byte {
	if !utf8.Valid(raw) {
		return nil
	}
	chunkFields := []string{"id", "object", "created", "model", "choices", "usage", "system_fingerprint", "service_tier", "timings", "mock_diagnostic"}
	choiceFields := []string{"index", "delta", "message", "finish_reason", "logprobs"}
	if !guarded {
		// These vLLM metadata fields are independent of the text completion.
		chunkFields = append(chunkFields, "prompt_token_ids")
		choiceFields = append(choiceFields, "token_ids", "stop_reason")
	}
	var data []string
	var payloads [][]byte
	finished, done, content := false, false, false
	id, model := "", ""
	consume := func() bool {
		if len(data) == 0 {
			return true
		}
		payload := []byte(strings.Join(data, "\n"))
		data = nil
		if bytes.Equal(bytes.TrimSpace(payload), []byte("[DONE]")) {
			if done || !finished {
				return false
			}
			done = true
			return true
		}
		if done {
			return false
		}
		chunk, ok := cacheStreamObject(payload, chunkFields...)
		if !ok {
			return false
		}
		payloads = append(payloads, payload)
		for key, prior := range map[string]*string{"id": &id, "model": &model} {
			if value, exists := chunk[key]; exists {
				var next string
				if json.Unmarshal(value, &next) != nil || *prior != "" && next != *prior {
					return false
				}
				*prior = next
			}
		}
		if value, exists := chunk["object"]; exists {
			var object string
			if json.Unmarshal(value, &object) != nil || object != "chat.completion.chunk" && object != "chat.completion" {
				return false
			}
		}
		var choices []json.RawMessage
		if json.Unmarshal(chunk["choices"], &choices) != nil || choices == nil || len(choices) > 1 {
			return false
		}
		if len(choices) == 0 {
			return true
		} // usage-only terminal metadata
		if finished {
			return false
		}
		choice, ok := cacheStreamObject(choices[0], choiceFields...)
		index := bytes.TrimSpace(choice["index"])
		// Legacy single-choice streams can omit index. An explicit index
		// still needs to identify the one choice the replay can represent.
		if !ok || (guarded || len(index) != 0) && string(index) != "0" {
			return false
		}
		messages := 0
		for _, key := range []string{"delta", "message"} {
			value, exists := choice[key]
			if !exists {
				continue
			}
			message, ok := cacheStreamObject(value, "role", "content")
			if !ok {
				return false
			}
			messages++
			if role, exists := message["role"]; exists {
				var text string
				if json.Unmarshal(role, &text) != nil || text != "assistant" {
					return false
				}
			}
			if value, exists := message["content"]; exists && !bytes.Equal(bytes.TrimSpace(value), []byte("null")) {
				var text string
				if json.Unmarshal(value, &text) != nil {
					return false
				}
				content = content || text != ""
			}
		}
		if messages > 1 {
			return false
		}
		if value, exists := choice["finish_reason"]; exists && !bytes.Equal(bytes.TrimSpace(value), []byte("null")) {
			var reason string
			if json.Unmarshal(value, &reason) != nil || reason != "stop" {
				return false
			}
			finished = true
		}
		return messages == 1 || finished
	}
	for _, line := range strings.Split(string(raw), "\n") {
		line = strings.TrimSuffix(line, "\r")
		if line == "" {
			if !consume() {
				return nil
			}
			continue
		}
		if strings.HasPrefix(line, ":") {
			continue
		}
		field, value, _ := strings.Cut(line, ":")
		value = strings.TrimPrefix(value, " ")
		switch field {
		case "data":
			data = append(data, value)
		case "event":
			if value != "" && value != "message" {
				return nil
			}
		case "id", "retry":
		default:
			return nil
		}
	}
	if len(data) != 0 || !finished || !done || !content {
		return nil
	}
	return payloads
}

// cacheJSONCompletion admits complete OpenAI-style responses as their original
// JSON. It only checks protocol completion and rejects ambiguous terminal fields.
func cacheJSONCompletion(raw []byte) bool {
	if !utf8.Valid(raw) || !json.Valid(raw) {
		return false
	}
	upstreamError, ok := sseJSONField(raw, []byte("error"))
	if !ok || len(upstreamError) != 0 && !bytes.Equal(upstreamError, []byte("null")) {
		return false
	}
	value, ok := sseJSONField(raw, []byte("choices"))
	var choices []json.RawMessage
	if !ok || json.Unmarshal(value, &choices) != nil || len(choices) == 0 {
		return false
	}
	for _, choice := range choices {
		reason, ok := sseJSONField(choice, []byte("finish_reason"))
		var finish string
		if !ok || json.Unmarshal(reason, &finish) != nil {
			return false
		}
		switch finish {
		case "stop", "tool_calls", "function_call":
		default:
			return false
		}
		message, ok := sseJSONField(choice, []byte("message"))
		if !ok || len(message) == 0 || message[0] != '{' {
			return false
		}
		content, ok := sseJSONField(message, []byte("content"))
		if !ok || len(content) != 0 && content[0] != '"' && !bytes.Equal(content, []byte("null")) {
			return false
		}
	}
	return true
}
