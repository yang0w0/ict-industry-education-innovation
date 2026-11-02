package main

import (
	"net/http"
	"strings"
)

// A standard run must never fall through to custom task execution.
func (m *Manager) handleStandard(w http.ResponseWriter, r *http.Request) {
	path := strings.TrimPrefix(r.URL.Path, "/api/v1/standard/")
	blockers := []string{"trusted signed bundle verification and installed frozen-protocol runner admission required"}
	if path == "capabilities" && r.Method == http.MethodGet {
		reply(w, 200, map[string]any{"signature_scheme": "Ed25519", "approval_schema": "routecache-standard-approval-v1", "import_supported": false, "start_enabled": false, "trusted_key_ids": []string{}, "confirmed": []string{}, "tentative": []string{}, "blockers": blockers})
		return
	}
	if path == "approvals" && r.Method == http.MethodGet {
		reply(w, 200, map[string]any{"items": []any{}, "next_cursor": ""})
		return
	}
	fail(w, 409, "standard_not_admitted", "标准 D/O 尚未通过独立签名、冻结协议 runner 与资源协调准入")
}
