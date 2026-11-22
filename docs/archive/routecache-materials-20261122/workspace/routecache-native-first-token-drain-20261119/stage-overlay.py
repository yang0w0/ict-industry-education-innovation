
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parent
CORE = Path("v1/engine/core.py")
PATCH = ROOT / "ready-first-token-drain.patch"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def stage_package(source, target, remaining):
    """Mirror the public package, with an ordinary file for the patched leaf."""
    target.mkdir()
    selected = remaining[0]
    for item in source.iterdir():
        if item.name == "__pycache__":
            continue
        destination = target / item.name
        if item.name != selected:
            destination.symlink_to(item.resolve(), target_is_directory=item.is_dir())
        elif len(remaining) == 1:
            destination.write_bytes(item.read_bytes())
        else:
            stage_package(item, destination, remaining[1:])


def main():
    parser = argparse.ArgumentParser(
        description="Stage an isolated, source-verified vLLM package for the first-token trial."
    )
    parser.add_argument("--source-vllm", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not args.source_vllm.is_absolute() or not args.output.is_absolute():
        parser.error("absolute source and output paths required")
    source = args.source_vllm.resolve(strict=True)
    output = args.output.resolve()
    if output.exists() or output.is_relative_to(source) or source.is_relative_to(output):
        parser.error("output must be a new directory separate from the source package")
    manifest = json.loads((ROOT / "build-manifest.json").read_bytes())
    original = source / CORE
    if sha(original.read_bytes()) != manifest["core_before_sha256"]:
        parser.error("installed vLLM core.py does not match the measured source")
    if sha(PATCH.read_bytes()) != manifest["patch_sha256"]:
        parser.error("patch SHA-256 mismatch")

    output.mkdir(mode=0o700)
    stage_package(source, output / "vllm", CORE.parts)
    for option in (["--check"], []):
        subprocess.run(
            ["git", "-c", "core.autocrlf=false", "-C", str(output), "apply",
             "--whitespace=error-all", *option, str(PATCH)],
            check=True,
        )
    candidate = output / "vllm" / CORE
    content = candidate.read_bytes()
    if sha(content) != manifest["core_candidate_sha256"]:
        parser.error("built candidate SHA-256 mismatch")
    if sha(original.read_bytes()) != manifest["core_before_sha256"]:
        parser.error("installed source changed while staging")
    compile(content, str(candidate), "exec")
    print(output)


if __name__ == "__main__":
    main()
