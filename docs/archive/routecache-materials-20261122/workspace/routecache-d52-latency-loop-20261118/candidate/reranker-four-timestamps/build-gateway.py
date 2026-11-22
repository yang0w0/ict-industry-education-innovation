"""Build the default-off TS1 gateway from the sealed 7ff7c98d overlay."""

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "steady-pack/src"
CACHE = BASE / "internal/cache"
PARENT = HERE.parent / "rerank-no-speculation/local-verified"
PARENT_SHA = "7ff7c98d323bb107b73dfb23948d47216349e97497fe37984723bc01b3e96048"
OVERLAY_SHA = "f49788f3c134beb46303cb3ed28005962d0140b39de67fff3d996bb3bc237423"
TEST_NAMES = "^Test(RerankTS1|RerankHTTPTimingTerminalPaths|RerankNoSpeculation)"


def digest(path):
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def replace(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"Frozen gateway source anchor changed: {before.strip().splitlines()[0]}")
    return source.replace(before, after, 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    parent_overlay = PARENT / "overlay.json"
    if digest(parent_overlay) != OVERLAY_SHA or digest(PARENT / "gateway-rerank-no-speculation") != PARENT_SHA:
        raise ValueError("The sealed 7ff7 gateway or overlay changed")
    env = {**os.environ, "GOTOOLCHAIN": "go1.27.4", "GOPROXY": "off"}
    for key in ("GOOS", "GOARCH", "CGO_ENABLED", "ROUTECACHE_TS1_SCOPE"):
        env.pop(key, None)
    linux = {**env, "GOOS": "linux", "GOARCH": "amd64", "CGO_ENABLED": "0"}

    def build(overlay, binary):
        subprocess.run(["go", "build", "-mod=readonly", "-trimpath", "-overlay", str(overlay),
                        "-o", str(binary), "./cmd/gateway"], cwd=BASE, env=linux, check=True)

    with TemporaryDirectory(dir=HERE, prefix=".parent-check-") as temp:
        parent_binary = Path(temp) / "gateway"
        build(parent_overlay, parent_binary)
        if digest(parent_binary) != PARENT_SHA:
            raise ValueError("The unmodified parent overlay no longer reproduces 7ff7")

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    overlay = json.loads(parent_overlay.read_bytes())
    replacements = overlay["Replace"]
    patches = {
        "semantic.go": ("attempt = timing.begin(ctx, lane, ordinal)\n",
                        "attempt = timing.begin(ctx, lane, ordinal)\n"
                        "\t\tclient = rerankTS1Client(client, req, attempt, semanticRerankTS1Scope)\n"),
        "semantic_rerank_http_timing.go": ("return newSemanticRerankHTTPRecorder(os.Stderr, processStart)\n",
                                            "recorder := newSemanticRerankHTTPRecorder(os.Stderr, processStart)\n"
                                            "\trecorder.writeTS1Start(semanticRerankTS1Scope)\n\treturn recorder\n"),
    }
    source_hashes = {}
    for name, (before, after) in patches.items():
        key = str(CACHE / name)
        source, target = Path(replacements[key]), out / name
        target.write_text(replace(source.read_text(encoding="utf-8"), before, after), encoding="utf-8", newline="\n")
        replacements[key] = str(target)
        source_hashes[name] = digest(target)
    for name in ("semantic_rerank_ts1.go", "semantic_rerank_ts1_test.go"):
        source = HERE / name
        replacements[str(CACHE / name)] = str(source)
        source_hashes[name] = digest(source)
    generated = out / "overlay.json"
    generated.write_text(json.dumps(overlay, indent=2) + "\n", encoding="utf-8")
    log_path = out / "test.log"
    with log_path.open("wb") as log:
        subprocess.run(["go", "test", "-mod=readonly", "-overlay", str(generated), "-count=1", "-v", "-run", TEST_NAMES,
                        "./internal/cache"], cwd=BASE, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
    binary = out / "gateway-ts1"
    build(generated, binary)
    receipt = dict(parent_sha256=PARENT_SHA, gateway_sha256=digest(binary), overlay_sha256=digest(generated),
                   sources_sha256=source_hashes, test_log_sha256=digest(log_path))
    (out / "gateway-build.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt))


if __name__ == "__main__":
    main()
