"""Source boundary/lexical checks only. This is NOT a Go parser or Go test."""
import hashlib
import difflib
import json
from pathlib import Path
import re
import zipfile
import recompute_capacity

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "source"
ALLOWED = {
    "internal/config/config.go", "internal/config/capacity_observer_test.go", "internal/registry/registry.go", "internal/registry/topology.go",
    "internal/registry/capacity_observer.go", "internal/registry/capacity_observer_test.go",
    "internal/collector/collector.go", "internal/collector/capacity_observer_test.go",
    "internal/routing/scheduler.go", "internal/routing/capacity_observer_test.go",
    "internal/api/server.go", "internal/api/scalar_observation.go", "internal/api/capacity_observer_test.go",
    "cmd/gateway/main.go",
} | {"docs/interfaces/" + name + ".md" for name in ("config", "registry", "collector", "routing", "api", "gateway")}


def lexical_balance(text):
    tokens = re.findall(r'//[^\n]*|/\*[\s\S]*?\*/|`[^`]*`|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[{}\[\]()]', text)
    stack = []
    for token in tokens:
        if token in ("{", "[", "("):
            stack.append(token)
        elif token in ("}", "]", ")"):
            assert stack and stack.pop() == {"}": "{", "]": "[", ")": "("}[token], "unbalanced delimiter"
    assert not stack, "unclosed delimiter"


def main():
    parent = json.loads((ROOT / "PARENT-FILES-SHA256.json").read_text(encoding="utf-8-sig"))
    archive_path = ROOT / "PARENT-SOURCE.zip"
    assert hashlib.sha256(archive_path.read_bytes()).hexdigest() == "2ad1e77f4defb4d18b8f7365885acf3c5ae457fb45b1d826d0bbbdfef17709d0"
    with zipfile.ZipFile(archive_path) as archive:
        originals = {name: archive.read(name).decode("utf-8-sig") for name in ALLOWED if name in parent}
    files = {str(p.relative_to(SOURCE)).replace("\\", "/"): p for p in SOURCE.rglob("*") if p.is_file()}
    assert set(parent) <= set(files), "parent source removed"
    current = {name: hashlib.sha256(p.read_bytes()).hexdigest() for name, p in files.items()}
    changed = {name: digest for name, digest in current.items() if parent.get(name) != digest}
    assert set(changed) == ALLOWED, ("source boundary", sorted(set(changed) ^ ALLOWED))
    for name in changed:
        text = files[name].read_text(encoding="utf-8-sig")
        added = "\n".join(line[2:] for line in difflib.ndiff(originals.get(name, "").splitlines(), text.splitlines()) if line.startswith("+ "))
        assert not re.search(r"(?<![A-Za-z0-9_])[A-Za-z]:[\\/]", added), ("new absolute source path", name)
        if name.endswith(".go"): lexical_balance(text)
        else:
            assert "被动容量观察闭环" in text and "Go/原生验证 NOT_RUN" in text
    s = (SOURCE / "internal/routing/scheduler.go").read_text(encoding="utf-8")
    assert s.count("req.Capacity.Admit()") == 1 and "r.count++\n\treq.Capacity.Admit()" in s
    assert s.count("decision.Capacity = req.Capacity") == 2
    c = (SOURCE / "internal/collector/collector.go").read_text(encoding="utf-8")
    scrape = c[c.index("func (c *Collector) scrapeOne"):c.index("// clearScrapeError")]
    assert scrape.count("c.client.Do(req)") == 1
    assert scrape.index("BeginCapacityScrape") < scrape.index("c.client.Do(req)") < scrape.index("capacityScrape.Received()") < scrape.index("applyMetricsObserved")
    assert "BeginCapacityScrape" not in c[:c.index("func (c *Collector) scrapeOne")]
    a = (SOURCE / "internal/api/server.go").read_text(encoding="utf-8")
    callback = a[a.index("callAdapter := func()"):a.index("resp, sendErr, adapterCalled = overlap.invoke")]
    assert callback.index("recordAttempt(attemptDispatchAt)") < callback.index("return s.adapter.Do(")
    controls = recompute_capacity.self_test()
    result = {"kind": "python_offline_static_and_synthetic_only", "parent_files": len(parent), "candidate_files": len(files),
              "changed_files": changed, "negative_controls": controls, "go_parse": "NOT_RUN", "gofmt": "NOT_RUN", "go_tests": "NOT_RUN", "native": "NOT_RUN", "route_change": False}
    (ROOT / "OFFLINE-VALIDATION-01.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({"changed_files": len(changed), "source_boundary": "PASS", "lexical_delimiters": "PASS_NOT_GO_PARSE", "synthetic_negative_controls": controls["negative"], "go": "NOT_RUN", "native": "NOT_RUN"}))


if __name__ == "__main__": main()
