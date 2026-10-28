package main

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"sync"
	"time"
)

// Hold bodies until all connections are open so the transport cannot reuse one
// idle connection for successive health checks. Nothing enters replay timing.
func warmTraceConnections(ctx context.Context, client *http.Client, cfg Config) error {
	if cfg.ConnectionWarm == 0 {
		return nil
	}
	ctx, cancel := context.WithTimeout(ctx, 30*time.Second)
	defer cancel()
	started := time.Now()
	responses := make([]*http.Response, cfg.ConnectionWarm)
	errors := make([]error, cfg.ConnectionWarm)
	for base := 0; base < len(responses); base += 128 {
		var workers sync.WaitGroup
		for i := base; i < min(base+128, len(responses)); i++ {
			workers.Go(func() {
				req, err := http.NewRequestWithContext(ctx, http.MethodGet, cfg.BaseURL+"/healthz", nil)
				if err == nil {
					responses[i], err = client.Do(req)
				}
				errors[i] = err
			})
		}
		workers.Wait()
	}
	complete := 0
	var firstError error
	for i, response := range responses {
		err := errors[i]
		if response != nil {
			_, readErr := io.Copy(io.Discard, io.LimitReader(response.Body, 1<<20))
			closeErr := response.Body.Close()
			if err == nil && response.StatusCode != http.StatusOK {
				err = fmt.Errorf("health status %d", response.StatusCode)
			}
			if err == nil {
				err = readErr
			}
			if err == nil {
				err = closeErr
			}
		}
		if err != nil && firstError == nil {
			firstError = err
		}
		if err == nil && response != nil {
			complete++
		}
	}
	if cfg.CSVPath != "" {
		file, err := os.OpenFile(cfg.CSVPath+".connection-warm.json", os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
		if err != nil {
			return err
		}
		report := map[string]any{"requested": cfg.ConnectionWarm, "completed": complete, "elapsed_ms": durationMS(time.Since(started)), "before_replay_clock": true}
		if firstError != nil {
			report["error"] = firstError.Error()
		}
		err = json.NewEncoder(file).Encode(report)
		closeErr := file.Close()
		if err != nil {
			return err
		}
		if closeErr != nil {
			return closeErr
		}
	}
	if firstError != nil {
		return fmt.Errorf("connection warmup failed (%d/%d): %w", complete, cfg.ConnectionWarm, firstError)
	}
	return nil
}
