"""Start the 4090 D GPU BGE sidecar with the current default."""
import argparse
import json
import os
from pathlib import Path

from cuda_reranker import check_cuda, reranker_command


GPU_RUN = "routecache-int4-c64-gpu-rerank-20261119"
REFERENCE = "routecache-token-budget-20261119-131927"
MODEL = "bge-reranker-base-q4_k_m.gguf"
PORT = 19482


def resolve_assets(reference):
    reference = reference.resolve(strict=True)
    source = reference / "b2048"
    pointer = reference.parent / GPU_RUN / "tools" / "llama-cuda.path"
    executable = Path(pointer.read_text(encoding="utf-8").strip())
    if not executable.is_absolute():
        raise ValueError("the existing llama-cuda.path must be absolute")
    model = (source / "models" / MODEL).resolve(strict=True)
    device = (source / "reranker-gpu.uuid").read_text(encoding="utf-8").strip()
    return executable.resolve(strict=True), model, device


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path,
                        default=Path(__file__).resolve().parent.parent / REFERENCE)
    parser.add_argument("--print-command", action="store_true")
    args = parser.parse_args()
    binary, model, device = resolve_assets(args.reference)
    command = reranker_command(binary, model, PORT, verbosity=3)
    if args.print_command:
        print(json.dumps({"argv": command, "cuda_visible_devices": device}))
        return
    environment, _ = check_cuda(binary, device)
    os.chdir(binary.parent)
    os.execve(binary, command, environment)


if __name__ == "__main__":
    main()
