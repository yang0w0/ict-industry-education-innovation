"""Give the isolated Qdrant process its inherited hard descriptor limit before it opens collections."""
import json
import os
from pathlib import Path
import resource
import sys


if __name__ == "__main__":
    args = sys.argv[1:]
    executable = Path(args[0])
    if not executable.is_absolute() or executable.name != "qdrant":
        raise ValueError("expected absolute Qdrant executable")
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    resource.setrlimit(resource.RLIMIT_NOFILE, (hard, hard))
    current = resource.getrlimit(resource.RLIMIT_NOFILE)
    if current != (hard, hard):
        raise RuntimeError("Qdrant descriptor limit did not take effect")
    root = Path(__file__).resolve().parent
    with (root / "qdrant-nofile-launch.json").open("x") as stream:
        json.dump({"pid": os.getpid(), "parent_pid": os.getppid(), "soft_before": soft, "hard_before": hard,
                   "soft_after": current[0], "hard_after": current[1]}, stream)
    os.execv(executable, args)
