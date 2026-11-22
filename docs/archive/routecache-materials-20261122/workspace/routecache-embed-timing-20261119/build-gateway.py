"""Materialize and build the isolated R2 embedding timing candidate."""

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path, PureWindowsPath

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parent / "routecache-d52-latency-loop-20261118/candidate"
BASE = ARCHIVE / "steady-pack/src"
PARENT = ARCHIVE / "planning-point-lookup-r2/local-verified"
SOURCE_R2 = "ae591a9d23d54244b9e27554ccae2a09ff4bfe1ce184e628d78727b097af4809"
OVERLAY_R2 = "d3ce1d2e9877dfccf15cb663bd95c5b2a42641cc3bf8546d35ad3272f342f69a"
BINARY_R2 = "4146c2365e33dbd7fcce4e4e7b53e571477f5a8e6cdce5e6db17ddc6b54c7b76"


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def change(source, before, after):
    if source.count(before) != 1:
        raise RuntimeError(f"unexpected source at {before[:70]}")
    return source.replace(before, after, 1)


def instrument(source):
    source = change(source, '''	v, err := s.embeddingFlights.runObserved(ctx, s.opts, question, observation, s.embeddingDependencyAdmission())
	elapsed := time.Since(started)
	s.observeStage("embed", elapsed)''', '''	v, err := s.embeddingFlights.runObserved(ctx, s.opts, question, observation, s.embeddingDependencyAdmission())
	elapsed := time.Since(started)
	recordEmbeddingTiming("stage", 0, 0, started, elapsed, err != nil)
	s.observeStage("embed", elapsed)''')
    source = change(source,
        "func embedWithClient(ctx context.Context, service SemanticServiceOptions, input string, client *http.Client) ([]float64, error) {",
        "func embedWithClient(ctx context.Context, service SemanticServiceOptions, input string, client *http.Client) (vector []float64, resultErr error) {")
    return change(source, '''	semanticRecordRPC(ctx, semanticRPCEmbedding)
	resp, err := doSemanticHTTP(client, req)''','''	lane, ordinal := semanticRecordRPC(ctx, semanticRPCEmbedding)
	if embeddingTimingFile != nil {
		started := time.Now()
		defer func() {
			recordEmbeddingTiming("rpc", lane, ordinal, started, time.Since(started), resultErr != nil)
		}()
	}
	resp, err := doSemanticHTTP(client, req)''')


def relocate(raw):
    parts = PureWindowsPath(raw).parts
    return ARCHIVE.joinpath(*parts[parts.index("candidate") + 1:])


def main():
    if (
        sha(PARENT / "semantic.go") != SOURCE_R2 or sha(PARENT / "overlay.json") != OVERLAY_R2
        or sha(PARENT / "gateway-planning-point-lookup") != BINARY_R2
    ):
        raise RuntimeError("the archived R2 base changed")
    out = HERE / "build"
    out.mkdir(exist_ok=True)
    manifest = json.loads((PARENT / "overlay.json").read_text("utf-8"))
    files = {str(relocate(key)): str(relocate(value)) for key, value in manifest["Replace"].items()}
    if any(not Path(path).is_file() for path in files.values()):
        raise RuntimeError("the R2 overlay contains absent source")
    original = str(BASE / "internal/cache/semantic.go")
    if Path(files[original]) != PARENT / "semantic.go":
        raise RuntimeError("the archived semantic.go does not match the build overlay")
    semantic = out / "semantic.go"
    semantic.write_text(instrument((PARENT / "semantic.go").read_text("utf-8")), encoding="utf-8", newline="\n")
    recorder = out / "semantic_embedding_timing.go"
    shutil.copyfile(HERE / recorder.name, recorder)
    subprocess.run(["gofmt","-w",str(recorder)],check=True)
    files[original] = str(semantic)
    files[str(BASE / "internal/cache" / recorder.name)] = str(recorder)
    overlay = out / "overlay.json"
    overlay.write_text(json.dumps({"Replace":files},indent=2)+"\n",encoding="utf-8",newline="\n")
    env = {**os.environ,"GOTOOLCHAIN":"go1.27.4","GOPROXY":"off","GOWORK":"off","GOFLAGS":"",
           "GOARCH":"amd64","CGO_ENABLED":"0"}
    env.pop("GOOS",None)
    tests = "^Test.*(Embedding|SourceCorroboration|VerifiedPlanningLookup)"
    with (out / "go-test.log").open("wb") as log:
        subprocess.run(["go","test","-mod=readonly","-overlay",str(overlay),"-run",tests,"-count=1","./internal/cache"],
                       cwd=BASE,env=env,check=True,stdout=log,stderr=subprocess.STDOUT)
    binary = HERE / "gateway-linux-amd64"
    subprocess.run(["go","build","-mod=readonly","-trimpath","-overlay",str(overlay),"-o",str(binary),"./cmd/gateway"],
                   cwd=BASE,env=env | {"GOOS":"linux"},check=True)
    print(sha(binary))
    receipt = {"parent_sha256":BINARY_R2,"gateway_sha256":sha(binary),"parent_overlay_sha256":OVERLAY_R2,
               "patch_sources_sha256":{path.name:sha(path) for path in (semantic,recorder)},"tests":tests,
               "test_log_sha256":sha(out/"go-test.log"),"trace_format":["phase","lane","ordinal","start_unix_ns","duration_ns","failed"]}
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")


if __name__ == "__main__":
    main()
