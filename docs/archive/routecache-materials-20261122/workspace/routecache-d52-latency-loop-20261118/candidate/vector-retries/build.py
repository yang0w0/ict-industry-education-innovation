"""Build a count-only observation on the sealed cold-GPU candidate."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "src"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("unexpected source revision")
    return source.replace(old, new)


def main():
    cache = BASE / "internal/cache"
    obs = cache / "semantic_observation.go"
    search = cache / "semantic.go"
    original = search.read_text(encoding="utf-8")
    signature = "func (s *semanticCache) searchObserved("
    prefix, rest = original.split(signature)
    rest = replace_once(rest, 's.observeStage("vector", elapsed)\n\t\tif observation != nil {',
                        's.observeStage("vector", elapsed)\n\t\tif observation != nil {\n\t\t\tobservation.RefreshRetries = refreshRetries')
    rest = replace_once(rest, 'if !retrying && s.opts.lookupQueryBudget() > 0 {',
                        'if observation != nil && refreshRetries < ^uint16(0) {\n\t\t\t\trefreshRetries++\n\t\t\t}\n\t\t\tif !retrying && s.opts.lookupQueryBudget() > 0 {')
    pos = rest.index("started := time.Now()")
    rest = rest[:pos] + "var refreshRetries uint16\n\t" + rest[pos:]
    marker = 'RPCObserved  bool                     `json:"-"`'
    obsdata = replace_once(obs.read_text(encoding="utf-8"), marker,
                           marker + '\n\tRefreshRetries uint16 `json:"refresh_retries,omitempty"`')
    env = dict(os.environ, GOTOOLCHAIN="go1.27.4", GOWORK="off", GOFLAGS="", GOPROXY="off")
    output = HERE / "gateway-cold-vector-retries"
    with tempfile.TemporaryDirectory(dir=HERE) as name:
        tmp = Path(name)
        mapping = {str(cache / "refresh_observation_test.go"): str(HERE / "refresh_observation_test.go")}
        for path, source in ((obs, obsdata), (search, prefix + signature + rest)):
            target = tmp / path.name
            target.write_text(source, encoding="utf-8", newline="\n")
            mapping[str(path)] = str(target)
        overlay = tmp / "overlay.json"
        overlay.write_text(json.dumps({"Replace": mapping}), encoding="utf-8")
        opts = ["-overlay", str(overlay)]
        subprocess.run(["go", "test", *opts, "-count=1", "-run",
                        "Test(VectorRefreshObservation|SemanticObservationBoundedJSON|SemanticCompleteLookupSharedSearchLifecycle|SemanticSearchResetDoesNotRetryRefresh)",
                        "./internal/cache"], cwd=BASE, env=env, check=True)
        linux = dict(env, GOOS="linux", GOARCH="amd64", CGO_ENABLED="0", GOAMD64="v1")
        control = tmp / "base"
        subprocess.run(["go", "build", "-trimpath", "-o", str(control), "./cmd/gateway"], cwd=BASE, env=linux, check=True)
        expected = json.loads((HERE.parent / "candidate-receipt.json").read_bytes())["binary_sha256"]
        if sha(control) != expected:
            raise ValueError("cold baseline is not reproducible with these sources and build options")
        subprocess.run(["go", "build", *opts, "-trimpath", "-o", str(tmp / "candidate"), "./cmd/gateway"], cwd=BASE, env=linux, check=True)
        (tmp / "candidate").replace(output)
    report = {"base_sha256": expected, "candidate_sha256": sha(output),
              "observed_field": "semantic_observation.vector.refresh_retries",
              "counter": "recognized metadata refresh responses; unsigned saturation at 65535; zero omitted",
              "scope": "Only updates the sampled request observation. The retry budget, response and dispatch do not change."}
    (HERE / "receipt.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
