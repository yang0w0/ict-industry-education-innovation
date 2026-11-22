"""Compare a normal Stage1 refresh period to deferring refresh across the Mock window."""

import argparse
import json
from pathlib import Path
import sys

from build_qdrant_diagnostic import replace_one
import mock_joint_ab
from mock_singleton_reuse_ab import SWITCH
from replay import sha256


BASELINE_MS = 3000


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--trial-refresh-ms", type=int, default=240_000)
    args = parser.parse_args()
    binary, output = args.binary.resolve(strict=True), args.out.resolve()
    if args.trial_refresh_ms <= 0 or args.trial_refresh_ms == BASELINE_MS:
        parser.error("Choose a positive trial index refresh setting that differs from 3000 ms")
    original_load, original_argv = mock_joint_ab.load, sys.argv
    executed = {}

    def load(name, path):
        module = original_load(name, path)
        if path == mock_joint_ab.HARNESS / "run.py":
            original_launch = module.fixture.launch

            def launch(argv, cwd, logfile, env):
                if argv[0] == module.fixture.GATEWAY:
                    arm = cwd.parent.name
                    setting = args.trial_refresh_ms if "-wait-" in arm else BASELINE_MS
                    config = Path(argv[argv.index("-config") + 1]).resolve(strict=True)
                    if arm in executed or config.parent != cwd or not config.is_relative_to(output):
                        raise ValueError(f"Unexpected isolated gateway configuration {config}")
                    before = config.read_text("utf-8")
                    after = replace_one(before, f"index_refresh_ms: {BASELINE_MS}\n", f"index_refresh_ms: {setting}\n")
                    config.write_text(after, encoding="utf-8")
                    executed[arm] = {"index_refresh_ms": setting, "gateway_config_sha256": sha256(config)}
                    env = env | SWITCH
                return original_launch(argv, cwd, logfile, env)

            module.fixture.launch = launch
        return module

    try:
        mock_joint_ab.load = load
        sys.argv = [original_argv[0], "--source-wait-ab", str(binary), str(binary), "--out", str(output)]
        mock_joint_ab.main()
    finally:
        mock_joint_ab.load, sys.argv = original_load, original_argv
    manifest = {"common_env": SWITCH, "driver_sha256": sha256(Path(__file__)),
                "plan_sha256": sha256(output / "plan.json"), "executed": executed}
    with (output / "refresh-config.json").open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
