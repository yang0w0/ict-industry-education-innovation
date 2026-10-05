package api

import (
	"testing"
	"time"

	"maas-smart-gateway/internal/registry"
)

func TestDecodeExposureCollectorKeepsMissingBackendPhasesInvalid(t *testing.T) {
	inst := &registry.Instance{ID: "exposure-test", Model: "m", URL: "http://unused"}
	inst.OnRequestStart()
	work := inst.BeginWork(100)
	work.StartDecode()
	defer work.Finish()
	start := time.Now()
	var c decodeExposureCollector
	c.Observe(inst, start)
	got := c.Finish(start.Add(100 * time.Millisecond))
	if got.Phase != "decode" || got.AllInflightSource != "registry_inflight" || got.DecodeSource != "registry_work_ticket" {
		t.Fatalf("source/phase mismatch: %+v", got)
	}
	if got.AllValidMS == 0 || got.DecodeValidMS == 0 {
		t.Fatalf("authoritative live phases missing: %+v", got)
	}
	if got.WaitingValidMS != 0 || got.PrefillValidMS != 0 {
		t.Fatalf("unobserved backend phases were invented: %+v", got)
	}
	if _, ok := got.DecodeLoadP95(); !ok {
		t.Fatal("reliable all-inflight exposure should be valid")
	}
}
