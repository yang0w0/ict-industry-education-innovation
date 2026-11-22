"""Pure argument planning. Does not copy, launch, or contact any process."""
from pathlib import Path


def phase_spec(preparation, phase):
    assert phase in ("functional", "G")
    binding = preparation["M13_observation"][phase]
    spec = {"source": binding["binary_source"],
            "sha256": binding["binary_sha256"],
            "private_copy": binding["planned_private_copy"], "extra_argv": []}
    if phase == "G":
        path = Path(binding["iteration_trace_path"])
        assert path.is_absolute() and not path.exists(), "fresh trace path required"
        spec["extra_argv"] = ["-iteration-trace", str(path),
                              "-iteration-trace-cap", "50000"]
    return spec
