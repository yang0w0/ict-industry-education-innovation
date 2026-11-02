package main

import (
	"bytes"
	"encoding/binary"
	"encoding/json"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func tinyGGUF(t *testing.T, root string) string {
	t.Helper()
	var b bytes.Buffer
	b.WriteString("GGUF")
	for _, v := range []any{uint32(3), uint64(0), uint64(3)} {
		if e := binary.Write(&b, binary.LittleEndian, v); e != nil {
			t.Fatal(e)
		}
	}
	str := func(v string) { _ = binary.Write(&b, binary.LittleEndian, uint64(len(v))); b.WriteString(v) }
	for _, pair := range [][2]string{{"general.name", "metadata fixture"}, {"general.architecture", "llama"}} {
		str(pair[0])
		_ = binary.Write(&b, binary.LittleEndian, uint32(8))
		str(pair[1])
	}
	str("general.file_type")
	_ = binary.Write(&b, binary.LittleEndian, uint32(4))
	_ = binary.Write(&b, binary.LittleEndian, uint32(2))
	path := filepath.Join(root, "fixture.gguf")
	if e := os.WriteFile(path, b.Bytes(), 0600); e != nil {
		t.Fatal(e)
	}
	return path
}

func TestLocalModelBoundedDiscoveryAndRegistrationKeepWeights(t *testing.T) {
	m := testManager(t)
	m.resource.Mode = "hybrid"
	root := t.TempDir()
	m.localModels.roots = []string{root}
	path := tinyGGUF(t, root)
	w := call(t, m, "POST", "/local-models/scan", "", map[string]any{"root": root})
	var scan struct {
		Items []localCandidate `json:"items"`
	}
	if w.Code != 200 || json.Unmarshal(w.Body.Bytes(), &scan) != nil || len(scan.Items) != 1 || scan.Items[0].Architecture != "llama" {
		t.Fatalf("discovery: %s", w.Body.String())
	}
	if w := call(t, m, "POST", "/local-models/scan", "", map[string]any{"root": filepath.Dir(root)}); w.Code != 400 {
		t.Fatal("scan escaped approved root")
	}
	w = call(t, m, "POST", "/local-models/register", "", map[string]any{"path": path, "candidate_id": scan.Items[0].ID})
	var record localModelRecord
	if w.Code != 201 || json.Unmarshal(w.Body.Bytes(), &record) != nil || record.GatewayVerified || record.ProcessStarted {
		t.Fatalf("weights-only registration promoted readiness: %s", w.Body.String())
	}
	m.probeActive = true
	if w := call(t, m, "DELETE", "/local-models/"+record.ID, "", nil); w.Code != 409 {
		t.Fatal("active resource allowed registration removal")
	}
	m.probeActive = false
	if w := call(t, m, "DELETE", "/local-models/"+record.ID, "", nil); w.Code != 204 {
		t.Fatalf("remove registry: %s", w.Body.String())
	}
	if _, e := os.Stat(path); e != nil {
		t.Fatal("registry removal deleted user weights")
	}
}

func TestLocalConnectorUsesValidOwnedIDAndLogsHidePrompts(t *testing.T) {
	m := testManager(t)
	id := newID()
	m.models["local-"+id] = modelConnection{ID: id, ModelID: "local-" + id, Mode: "real", Status: "pending_verification"}
	w := httptest.NewRecorder()
	m.ServeHTTP(w, httptest.NewRequest("GET", "http://localhost/connectors/"+id+"/health", nil))
	if w.Code != 200 {
		t.Fatalf("local connector rejected owned identifier: %s", w.Body.String())
	}
	log := &boundedModelLog{redact: true}
	secret := "private user prompt and bearer credential"
	_, _ = log.Write([]byte(secret))
	b, _ := json.Marshal(log.lines)
	if strings.Contains(string(b), secret) || len(log.lines) != 1 {
		t.Fatal("raw engine output disclosed through model logs")
	}
}
