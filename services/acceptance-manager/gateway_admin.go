package main

import (
	"context"
	"encoding/json"
	"io"
	"strings"
)

// M11 decodes config.ModelConfig directly. Those Go types have YAML tags only:
// JSON uses exported Go field names, not the YAML snake_case spellings.
// Keep this wire adapter separate from the desktop API's snake_case DTOs.
type gatewayModelRegistration struct {
	Name          string                        `json:"Name"`
	BackendModel  string                        `json:"BackendModel"`
	CacheRevision string                        `json:"CacheRevision"`
	Endpoints     []gatewayEndpointRegistration `json:"Endpoints"`
}

type gatewayEndpointRegistration struct {
	ID             string `json:"ID"`
	URL            string `json:"URL"`
	MetricsAdapter string `json:"MetricsAdapter,omitempty"`
}

// The owned llama.cpp child has no upstream API key and only listens on its
// dedicated loopback port. M3 does not forward the gateway's business key to an
// endpoint, so routing it through the Bearer-protected connector would fail 401.
// Registration and the readiness inference still go through the gateway.
func localGenerationRegistration(record localModelRecord, connection modelConnection, digest string) gatewayModelRegistration {
	return gatewayModelRegistration{Name: record.ModelID, BackendModel: record.ModelID, CacheRevision: "local-" + digest + "-" + newID(), Endpoints: []gatewayEndpointRegistration{{ID: "managed-" + connection.ID, URL: connection.BaseURL}}}
}

// GET is an explicit M11 topology view with snake_case keys. A successful POST
// alone cannot prove BackendModel was decoded rather than silently ignored.
func (m *Manager) registrationMatches(ctx context.Context, want gatewayModelRegistration) bool {
	resp, e := httpJSON(ctx, "GET", strings.TrimRight(m.c.GatewayURL, "/")+"/admin/models", m.adminKey, nil)
	if e != nil {
		return false
	}
	defer resp.Body.Close()
	var topology struct {
		OK     bool `json:"ok"`
		Models []struct {
			Name          string  `json:"name"`
			BackendModel  string  `json:"backend_model"`
			CacheRevision *string `json:"cache_revision"`
			Endpoints     []struct {
				ID  string `json:"id"`
				URL string `json:"url"`
			} `json:"endpoints"`
		} `json:"models"`
	}
	if resp.StatusCode != 200 || json.NewDecoder(io.LimitReader(resp.Body, 1<<20)).Decode(&topology) != nil || !topology.OK {
		return false
	}
	for _, model := range topology.Models {
		if model.Name != want.Name {
			continue
		}
		if model.BackendModel != want.BackendModel || model.CacheRevision == nil || *model.CacheRevision != want.CacheRevision {
			return false
		}
		if len(model.Endpoints) != len(want.Endpoints) {
			return false
		}
		for _, expected := range want.Endpoints {
			found := false
			for _, actual := range model.Endpoints {
				if actual.ID == expected.ID && actual.URL == expected.URL {
					found = true
					break
				}
			}
			if !found {
				return false
			}
		}
		return true
	}
	return false
}
