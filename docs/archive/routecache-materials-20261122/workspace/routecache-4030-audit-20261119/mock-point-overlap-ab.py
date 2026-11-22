"""Hold retention, refresh and Qdrant transport fixed while testing first-read overlap."""

import argparse
import json
from pathlib import Path
import sys

import mock_joint_ab
from mock_point_refresh_ab import BASELINE_MS
from mock_singleton_reuse_ab import SWITCH
from replay import sha256


COMMON = SWITCH | {"ROUTECACHE_AUDIT_POINT_HINT_RETENTION": "true"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    binary, out = args.binary.resolve(strict=True), args.out.resolve()
    real_load, real_argv = mock_joint_ab.load, sys.argv
    executed = {}

    def load(name, path):
        module = real_load(name, path)
        if path == mock_joint_ab.HARNESS / "run.py":
            real_launch = module.fixture.launch

            def launch(argv, cwd, logfile, env):
                if argv[0] == module.fixture.GATEWAY:
                    arm = cwd.parent.name
                    config = Path(argv[argv.index("-config") + 1]).resolve(strict=True)
                    if arm in executed or not config.is_relative_to(out) or f"index_refresh_ms: {BASELINE_MS}\n" not in config.read_text("utf-8"):
                        raise ValueError(f"Unexpected isolated gateway configuration {config}")
                    overlap = "-wait-" in arm
                    executed[arm] = {"index_refresh_ms": BASELINE_MS, "first_read_overlap": overlap,
                                     "gateway_config_sha256": sha256(config)}
                    env = env | COMMON | {"ROUTECACHE_AUDIT_POINT_READ_DURING_WRITE": str(overlap).lower()}
                return real_launch(argv, cwd, logfile, env)

            module.fixture.launch = launch
        return module

    try:
        mock_joint_ab.load = load
        sys.argv = [real_argv[0], "--source-wait-ab", str(binary), str(binary), "--out", str(out)]
        mock_joint_ab.main()
    finally:
        mock_joint_ab.load, sys.argv = real_load, real_argv
    identity = {"common_env": COMMON, "driver_sha256": sha256(Path(__file__)),
                "plan_sha256": sha256(out / "plan.json"), "executed": executed}
    with (out / "overlap-config.json").open("x", encoding="utf-8") as file:
        json.dump(identity, file, indent=2)
        file.write("\n")


if __name__ == "__main__":
    main()
