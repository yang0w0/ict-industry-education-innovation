"""Check the exact b7626 patch and exercise its real constructor block with a fake backend."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import tarfile
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
SOURCE = "src/llama-context.cpp"
SOURCE_SHA = "c372f2a1144686de27da738b8e666051857441e51bbb0e5a0105d4dc3cef3120"
START = "        // graph outputs buffer\n"
STOP = "\n    }\n\n    // init the memory module"


def constructor_slice(source):
    if source.count(START) != 1 or source.count(STOP) != 1:
        raise ValueError("Unexpected b7626 constructor boundary")
    head, body = source.split(START)
    block, tail = body.split(STOP)
    return head, block, tail


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cxx", default="g++")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--source", type=Path)
    source.add_argument("--archive", type=Path)
    args = parser.parse_args()
    if args.archive is not None:
        with tarfile.open(args.archive) as tree:
            with tree.extractfile("llama.cpp-b7626/" + SOURCE) as stream:
                raw = stream.read()
    else:
        raw = args.source.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA:
        raise ValueError("Expected the exact b7626 llama-context.cpp")

    with TemporaryDirectory(prefix="routecache-orp1-source-") as private:
        directory = Path(private)
        target = directory / SOURCE
        target.parent.mkdir()
        target.write_bytes(raw)
        patch = HERE / "llama-context-output-prealloc.patch"
        git = ["git", "-C", private, "-c", "core.autocrlf=false", "apply"]
        subprocess.run([*git, "--check", str(patch)], check=True)
        subprocess.run([*git, str(patch)], check=True)
        original_head, original_block, original_tail = constructor_slice(raw.decode())
        head, block, tail = constructor_slice(target.read_bytes().decode())
        if (head != original_head.replace("#include <cmath>\n", "#include <cmath>\n#include <cstdlib>\n", 1)
                or tail != original_tail or "output_reserve(params.n_seq_max)" not in original_block):
            raise ValueError("Reservation patch changed code outside its constructor block")
        if not all(evidence in tail for evidence in (
                "if (!buf_output || prev_size < new_size)",
                "std::fill(output_ids.begin(), output_ids.end(), -1);",
                "this->n_outputs = 0;",
        )):
            raise ValueError("Original allocator no-shrink and reset invariants are not present")

        (directory / "output-prealloc-constructor.inc").write_bytes((block + "\n").encode())
        executable = directory / ("output-prealloc.exe" if os.name == "nt" else "output-prealloc")
        subprocess.run([args.cxx, "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror", "-I", private,
                        str(HERE / "test_output_prealloc.cpp"), "-o", str(executable)], check=True)
        subprocess.run([str(executable)], check=True)
    print("Verified exact b7626 constructor-only patch, logical reset, capacity, startup witness and native failure")


if __name__ == "__main__":
    main()
