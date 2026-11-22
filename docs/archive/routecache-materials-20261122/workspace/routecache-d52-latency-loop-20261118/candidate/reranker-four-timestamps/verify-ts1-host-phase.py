"""Run the host-phase preloader against small GNU ELF provider and caller fixtures."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cxx", default="g++")
    parser.add_argument("--llama-source", required=True, type=Path)
    args = parser.parse_args()
    includes = [f"-I{args.llama_source / name}" for name in ("src", "include", "ggml/include")]
    flags = [args.cxx, "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror", *includes]
    source = HERE / "test_ts1_host_phase.cpp"
    with TemporaryDirectory(prefix="ts1-host-fixture-") as directory:
        root = Path(directory)

        def compile_mode(output, *extra):
            subprocess.run([*flags, *map(str, extra), "-o", str(output)], check=True)

        providers = {}
        for mode in ("LLAMA", "GGML"):
            soname = f"libfixture-{mode.lower()}.so.0"
            real = root / f"{soname}.0.0"
            compile_mode(real, "-shared", "-fPIC", f"-DFIXTURE_{mode}", source, f"-Wl,-soname,{soname}")
            (root / soname).symlink_to(real.name)
            providers[mode] = real
        wrapper = root / "host-phase.so"
        compile_mode(wrapper, "-shared", "-fPIC", "-DFIXTURE_WRAPPER", source, "-ldl")
        app = root / "callers"
        links = [f"-L{root}", "-Wl,-rpath,$ORIGIN", "-Wl,--no-as-needed",
                 "-l:libfixture-llama.so.0", "-l:libfixture-ggml.so.0"]
        compile_mode(app, source, *links, "-ldl")
        facade = root / "facade.so"
        fake_source = root / "facade.cpp"
        fake_source.write_text("int fixture_facade = 1;\n")
        compile_mode(facade, "-shared", "-fPIC", fake_source, *links)
        unloaded = root / "unloaded.so"
        shutil.copyfile(providers["LLAMA"], unloaded)

        def run(mode, *, llama_provider=providers["LLAMA"], facade_path=None):
            env = {key: value for key, value in os.environ.items()
                   if not key.startswith("LD_") and not key.startswith("ROUTECACHE_TS1_HOST_")}
            env.update(LD_PRELOAD=str(wrapper), ROUTECACHE_TS1_HOST_LLAMA_PROVIDER=str(llama_provider),
                       ROUTECACHE_TS1_HOST_GGML_PROVIDER=str(providers["GGML"]))
            command = [str(app), mode]
            if facade_path:
                command.append(str(facade_path))
            result = subprocess.run(command, env=env, check=True, capture_output=True, text=True)
            return [json.loads(line) for line in result.stdout.splitlines()]

        rows = run("enabled")
        assert all(row["event"] == "ts1_host_phase" for row in rows)
        spans = {row["v"][2]: row["v"] for row in rows}
        assert set(spans) == {"graph_build", "input_binding", "graph_alloc", "graph_reset", "graph_compute_async"}
        assert {row[0] for row in spans.values()} == {21}
        assert len({row[1] for row in spans.values()}) == 1 and all(0 < row[3] <= row[4] for row in spans.values())
        assert spans["input_binding"][5:] == [None, None]
        alloc, reset = spans["graph_alloc"], spans["graph_reset"]
        assert alloc[3] <= reset[3] <= reset[4] <= alloc[4]
        assert all(row[5:] == [None, None] or 0 < row[5] <= row[6] for row in spans.values())
        assert not run("fallback", llama_provider=providers["GGML"])
        assert not run("rejected", llama_provider=unloaded)
        assert not run("rejected", llama_provider=facade, facade_path=facade)
        assert len(run("overflow")) == 256
    print("TS1 host ELF verified provider ownership, baseline forwarding, nested phases, nullable CPU, and bounded rows")


if __name__ == "__main__":
    main()
