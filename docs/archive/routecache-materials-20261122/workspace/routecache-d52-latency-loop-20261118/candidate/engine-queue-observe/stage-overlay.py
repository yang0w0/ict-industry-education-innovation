"""Use a pinned vLLM 0.23.0 source root to stage a separate observability overlay."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from routecache_core_queue_loader import CORE_FILE, FILES, MANIFEST, PINS, SCHEMA, check_native_sources, verify_overlay


HERE = Path(__file__).resolve().parent


def stage_overlay(site, output):
    site = site.resolve(strict=True)
    output = output.absolute()
    if output.resolve() != output or output.is_relative_to(site):
        raise ValueError("Stage outside the installed vLLM source root")
    check_native_sources(site)
    patch = HERE / "core-observe.patch"
    with TemporaryDirectory(prefix="routecache-core-queue-") as temp:
        work = Path(temp)
        rel = "vllm/v1/engine/core.py"
        target = work / rel
        target.parent.mkdir(parents=True)
        target.write_bytes((site / rel).read_bytes())
        subprocess.run(["git", "-c", "core.autocrlf=false", "apply", str(patch)], cwd=work, check=True)
        generated = target.read_bytes()
    compile(generated, CORE_FILE, "exec", dont_inherit=True)
    files = {name: (HERE / name).read_bytes() for name in FILES if name != CORE_FILE}
    files[CORE_FILE] = generated
    inventory = {name: sha256(payload).hexdigest() for name, payload in sorted(files.items())}
    manifest = dict(schema=SCHEMA, source_sha256=PINS, files_sha256=inventory)
    output.mkdir(mode=0o700)
    for name, payload in files.items():
        (output / name).write_bytes(payload)
    (output / "logs").mkdir(mode=0o700)
    (output / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    verify_overlay(output)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site_packages", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(stage_overlay(args.site_packages, args.output), indent=2))
