package api

import (
	"bytes"
	"testing"
)

func TestSSEVisibleContentBoundaries(t *testing.T) {
	cases := []struct {
		name, frame string
		want        bool
	}{
		{"metadata", "data: {\"content\":\"metadata\",\"choices\":[{\"delta\":{\"role\":\"assistant\"}}]}\n\n", false},
		{"message", "data: {\"choices\":[{\"message\":{\"content\":\"metadata\"},\"delta\":{\"role\":\"assistant\"}}]}\n\n", false},
		{"second-choice", "data: {\"choices\":[{\"delta\":{\"content\":\"\"}},{\"delta\":{\"content\":\"visible\"}}]}\n\n", true},
		{"invalid-json", "data: {\"choices\":[{\"delta\":{\"content\":\"visible\"\n\n", false},
		{"multiline", "data: {\"choices\":[{\"delta\":{\"content\":\ndata: \"visible\"}}]}\n\n", true},
		{"empty-array", "data: {\"choices\":[{\"delta\":{\"content\":[  ]}}]}\n\n", false},
		{"array", "data: {\"choices\":[{\"delta\":{\"content\":[\"\"]}}]}\n\n", true},
		{"escaped-key", "data: {\"choices\":[{\"delta\":{\"co\\u006etent\":\"a\"}}]}\n\n", true},
		{"escaped-text", "data: {\"choices\":[{\"delta\":{\"content\":\"\\u0000\"}}]}\n\n", true},
		{"null", "data: {\"choices\":[{\"delta\":{\"content\":null}}]}\n\n", false},
		{"non-data", "event: message\n: content\n\n", false},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			frame := []byte(tc.frame)
			before := append([]byte(nil), frame...)
			if got := sseFrameHasVisibleContent(frame); got != tc.want {
				t.Fatalf("visible=%v want=%v", got, tc.want)
			}
			if !bytes.Equal(frame, before) {
				t.Fatal("changed original event bytes")
			}
		})
	}
}

func BenchmarkSSEVisibleContent(b *testing.B) {
	frame := []byte("data: {\"id\":\"chunk\",\"choices\":[{\"index\":0,\"delta\":{\"content\":\"word\"}}]}\n\n")
	b.ReportAllocs()
	for b.Loop() {
		sseFrameHasVisibleContent(frame)
	}
}
