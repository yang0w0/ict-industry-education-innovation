"""Private, serialized development validation. Requires an explicit window grant."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import zipfile

ROOT = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["baseline", "candidate", "race", "full"], required=True)
    parser.add_argument("--grant-file", type=Path, required=True)
    parser.add_argument("--go", default=os.environ.get("MAAS_GATEWAY_GO_BIN", "go"))
    parser.add_argument("--gcc-root", type=Path)
    args = parser.parse_args()
    grant = args.grant_file.resolve()
    assert grant.is_file() and grant.read_text(encoding="utf-8-sig").strip(), "explicit coordinator grant required"
    source = ROOT / "source"
    baseline = json.loads((ROOT / "BASELINE.json").read_text(encoding="utf-8"))
    if args.phase == "baseline":
        source = ROOT / ("baseline-source-" + time.strftime("%Y%m%d-%H%M%S"))
        assert not source.exists(), "preserve baseline evidence; use a fresh owned directory"
        archive = Path(baseline["source_zip"])
        assert sha(archive) == baseline["sha256"]
        with zipfile.ZipFile(archive) as z:
            z.extractall(source)
        for p in (ROOT / "source/internal/api").glob("answer_guard_closure*_test.go"):
            shutil.copyfile(p, source / "internal/api" / p.name)
    evidence = ROOT / "evidence" / (args.phase + "-" + time.strftime("%Y%m%d-%H%M%S"))
    evidence.mkdir(parents=True, exist_ok=False)
    env = os.environ.copy()
    env.update({"GOMAXPROCS": "2", "GOFLAGS": "-p=2"})
    executable = str(Path(shutil.which(args.go) or args.go).resolve())
    if args.phase in ("baseline", "candidate"):
        commands = [[executable, "test", "-json", "./internal/api", "-run", "^TestAnswerClosure", "-count=1", "-timeout=90s"],
                    [executable, "test", "-json", "./internal/cache", "-run", "^TestSemanticAnswerGuard", "-count=1", "-timeout=60s"]]
    elif args.phase == "race":
        env["CGO_ENABLED"] = "1"
        if args.gcc_root:
            # Keep the verified ASCII junction: resolving it exposes a Unicode
            # physical path that this MinGW linker cannot open.
            gcc = args.gcc_root.absolute()
            env["CC"] = (gcc / "bin/gcc.exe").as_posix() + " -B" + (gcc / "lib/gcc/x86_64-w64-mingw32/16.2.0").as_posix() + "/ -B" + (gcc / "x86_64-w64-mingw32/lib").as_posix() + "/"
            env["PATH"] = str(gcc / "bin") + os.pathsep + env["PATH"]
        commands = [[executable, "test", "-race", "-json", "./internal/api", "./internal/cache", "-run", "^(TestAnswerClosure|TestAnswerGuard|TestSemanticAnswerGuard)", "-count=1", "-timeout=120s", "-ldflags=-extldflags=-Wl,--disable-dynamicbase,--disable-high-entropy-va,--image-base,0x140000000"]]
    else:
        commands = [[executable, "test", "-json", "./...", "-count=1", "-timeout=180s"],
                    [executable, "build", "./..."],
                    [executable, "build", "-o", str(evidence / "gateway.exe"), "./cmd/gateway"],
                    [executable, "run", "./tools/structurecheck", "-root", str(ROOT / "structure-source")]]
    source_map = {str(p.relative_to(source)).replace("\\", "/"): sha(p) for p in source.rglob("*") if p.is_file()}
    receipt = {"phase": args.phase, "source": str(source), "source_sha256": source_map,
               "grant": str(grant), "grant_sha256": sha(grant), "environment": {k: env.get(k) for k in ("GOMAXPROCS", "GOFLAGS", "GOTOOLCHAIN", "CGO_ENABLED", "CC")},
               "commands": [], "scope": "development functional/engineering only; no benchmark or independent blind set"}
    window = {"state": "OWNED", "pid": os.getpid(), "phase": args.phase, "grant": str(grant), "started_unix": time.time()}
    (ROOT / "performance-window.json").write_text(json.dumps(window, indent=2), encoding="utf-8")
    commands_terminal = True
    try:
        for i, command in enumerate(commands):
            log = evidence / f"command-{i+1}.log"
            start = time.time()
            commands_terminal = False
            with log.open("wb") as out:
                result = subprocess.run(command, cwd=source, env=env, stdout=out, stderr=subprocess.STDOUT, timeout=240)
            commands_terminal = True
            events = []
            for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    item = json.loads(line)
                    if item.get("Action") in ("pass", "fail", "skip"):
                        events.append({k: item[k] for k in ("Action", "Package", "Test", "Elapsed") if k in item})
                except ValueError:
                    pass
            row = {"command": command, "exit_code": result.returncode, "seconds": time.time()-start, "log": log.name, "events": events}
            receipt["commands"].append(row)
            (evidence / "RESULT.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
            print(json.dumps({"phase": args.phase, "command": i+1, "exit": result.returncode, "seconds": row["seconds"], "fails": [e.get("Test", e.get("Package")) for e in events if e["Action"] == "fail"]}), flush=True)
        receipt["complete"] = True
        receipt["all_pass"] = all(c["exit_code"] == 0 for c in receipt["commands"])
        if (evidence / "gateway.exe").exists():
            receipt["binary_sha256"] = sha(evidence / "gateway.exe")
        (evidence / "RESULT.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    finally:
        window.update(state="HELD_BETWEEN_PHASES" if commands_terminal else "NEEDS_CLEANUP", phase_ended_unix=time.time(), all_subprocesses_terminal=commands_terminal)
        (ROOT / "performance-window.json").write_text(json.dumps(window, indent=2), encoding="utf-8")
    print(str(evidence), flush=True)


if __name__ == "__main__":
    main()
