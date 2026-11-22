"""Insert the trace into the sealed collector and registry. Check every insertion point."""

from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent


def instrument(tree, insert):
    collector = tree / "internal/collector/collector.go"
    registry = tree / "internal/registry/registry.go"
    main = tree / "cmd/gateway/main.go"
    insert(collector, "type Collector struct {", "type Collector struct {\n d52TPOT *d52TPOTTrace")
    scrape = "func (c *Collector) scrapeOne(ctx context.Context, v registry.InstanceView, inst *registry.Instance) {"
    insert(collector, scrape, scrape + """
        trace := c.d52TPOT.begin(v.ID)
        if trace != nil {
            defer func(){ trace.EndNS = time.Now().UnixNano() }()
        }
    """)
    for outcome, reason in (
        ("request_build_failed", '"构造指标请求失败: " + err.Error()'),
        ("http_transport_failed", '"指标采集失败: " + err.Error()'),
        ("response_read_failed", '"读取指标失败: " + err.Error()'),
        ("adapter_unrecognized", '"无法识别的指标格式"'),
        ("adapter_parse_failed", "err.Error()"),
    ):
        insert(collector, f"inst.MarkMetricsStale({reason})", f'markD52TPOTStale(inst, trace, "{outcome}", {reason})')
    insert(collector, "inst.MarkMetricsStale(reason)\n\t\tc.logOnce(v.ID, reason)\n\t\treturn\n\t}\n\n\treadLimit",
           'markD52TPOTStale(inst, trace, "http_status_failed", reason)\n\t\tc.logOnce(v.ID, reason)\n\t\treturn\n\t}\n\n\treadLimit')
    insert(collector, "inst.MarkMetricsStale(reason)", 'markD52TPOTStale(inst, trace, "response_too_large", reason)')
    needle = "defer func() { _ = resp.Body.Close() }()\n\n\tif resp.StatusCode < 200"
    insert(collector, needle, """defer func() { _ = resp.Body.Close() }()
        if trace != nil { trace.HeadersNS, trace.HTTP = time.Now().UnixNano(), resp.StatusCode }
        if resp.StatusCode < 200""")
    insert(collector, "capacityScrape.Received()\n\tif ok := c.applyMetricsObserved(v, inst, string(body), capacityScrape); ok {", """if trace != nil { trace.BodyNS = time.Now().UnixNano() }
        capacityScrape.Received()
        text := string(body)
        if ok := c.applyMetricsObserved(v, inst, text, capacityScrape, trace); ok {""")
    insert(collector, "c.clearScrapeError(v.ID)\n\t}\n}", "c.clearScrapeError(v.ID)\n\t}\n if trace != nil { trace.raw(text) }\n}")
    insert(collector, "c.applyMetricsObserved(v, inst, body, nil)", "c.applyMetricsObserved(v, inst, body, nil, nil)")
    insert(collector, "body string, capacityScrape *registry.CapacityScrape) bool {",
           "body string, capacityScrape *registry.CapacityScrape, trace *d52TPOTScrape) bool {")
    needle = "metrics, err := adapter.Scrape(context.Background(), v, body)"
    insert(collector, needle, needle + "\n if trace != nil { trace.parsed(metrics) }")
    needle = "inst.UpdateMetricsObserved(metrics, capacityScrape)"
    insert(collector, needle, 'if trace != nil { trace.Outcome = "ok"; metrics.D52TPOTUpdate = &trace.Update }\n ' + needle)

    insert(registry, "type BackendMetrics struct {", 'type BackendMetrics struct {\n D52TPOTUpdate *D52TPOTUpdate `json:"-"`')
    insert(registry, "type Signals struct {", 'type Signals struct {\n D52TPOTSequence uint64 `json:"-"`')
    insert(registry, "s.observeRequestTPOT(m, time.Now())", """now := time.Now()
        if t := m.D52TPOTUpdate; t != nil { t.begin(s, now) }
        s.observeRequestTPOT(m, now)
        if t := m.D52TPOTUpdate; t != nil { t.finish(s, true) }""")
    needle = "func (in *Instance) MarkMetricsStale(reason ...string) {\n\tin.mu.Lock()\n\tdefer in.mu.Unlock()"
    insert(registry, needle, """func (in *Instance) MarkMetricsStale(reason ...string) {
        in.markMetricsStaleD52(nil, reason...)
    }
    func (in *Instance) MarkMetricsStaleD52(t *D52TPOTUpdate, reason string) {
        in.markMetricsStaleD52(t, reason)
    }
    func (in *Instance) markMetricsStaleD52(t *D52TPOTUpdate, reason ...string) {
        in.mu.Lock()
        defer in.mu.Unlock()
        if t != nil {
            t.begin(&in.signals, time.Now())
            defer t.finish(&in.signals, false)
        }""")

    insert(main, "go col.Run(ctx)", """if path := os.Getenv("RC_D52_TPOT_TRACE"); path != "" {
        done := col.StartD52TPOTTrace(ctx, path)
        defer func() { stop(); <-done }()
    } else {
        go col.Run(ctx)
    }""")
    files = [collector, registry, main]
    for package in ("collector", "registry"):
        target = tree / "internal" / package / "d52_tpot_trace.go"
        shutil.copyfile(HERE / (package + "_trace.go"), target)
        files.append(target)
    return files
