"""Prepare the native TPOT trial using the existing, verified same-host C64 fixture."""
import hashlib
import json
from pathlib import Path
import shutil
import tarfile


HERE = Path(__file__).resolve().parent
ARCHIVE = "gateway-native-tpot-linux-amd64.tar.gz"
ARCHIVE_SHA = "63053ddea67560991eb8355276c249b642959e73e7f4d16d038536584822283a"
BINARY_SHA = "5be92e8f444dfa06fc836f6e5b50bed0aa71137dfbc2608ca5ee03fd0bd28dd7"
CONTROL_SHA = "95478243754b9939360388a07c5d9a531ad75e4fe5565aa5efc0457126c33467"
DECODE_SHA = "a794868f7de50665f62325386a904d55c605b24036c4902ba93e8e9107329b93"


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def stage_binary():
    archive = HERE / ARCHIVE
    if digest(archive) != ARCHIVE_SHA:
        raise ValueError("unrecognized gateway candidate archive")
    target = HERE / "native-tpot-package"
    target.mkdir(mode=0o700)
    with tarfile.open(archive, "r:gz") as bundle:
        members = bundle.getmembers()
        if [member.name for member in members] != ["gateway", "manifest.json"] or not all(
            member.isfile() for member in members
        ):
            raise ValueError("candidate archive does not contain only the declared files")
        for entry in members:
            with bundle.extractfile(entry) as src, (target / entry.name).open("xb") as sink:
                shutil.copyfileobj(src, sink)
    binary = target / "gateway"
    manifest = json.loads((target / "manifest.json").read_bytes())
    if digest(binary) != BINARY_SHA or manifest["binary_sha256"] != BINARY_SHA:
        raise ValueError("candidate executable hash mismatch")
    binary.chmod(0o700)


MARKER_COUNTER = r'''
def count_admitted_decode_preferences(folder):
    expected = set()
    with (folder / "aiperf/profile_export.jsonl").open() as stream:
        for line in stream:
            row = json.loads(line)
            if row["metadata"].get("benchmark_phase") != "profiling":
                continue
            headers = {k.lower(): v for k, v in
                       ((row.get("trace_data") or {}).get("response_headers") or {}).items()}
            request_id = headers.get("x-request-id")
            if request_id is None or request_id in expected:
                raise ValueError("missing gateway request identity in profiled stream")
            expected.add(request_id)
    seen, count = set(), 0
    with (folder / "gateway.log").open() as stream:
        for line in stream:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            rid = row.get("request_id")
            if row.get("msg") != "request" or rid not in expected:
                continue
            if rid in seen:
                raise ValueError("duplicate profiled gateway access record")
            seen.add(rid)
            count += "first_token_decode_preferred=true" in (row.get("route_explain") or "")
    if seen != expected:
        raise ValueError("unmatched profiled gateway access records")
    return count
'''


def make_runner():
    source = (HERE / "run_l3_warm.py").read_text(encoding="utf-8")
    def patch(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError(f"unexpected reference runner text: {old}")
        source = source.replace(old, new, 1)
    patch("b.root/'routecache-l3-warm-ab-20261119-r1'", "b.root/'routecache-native-tpot-ab-20261119'")
    patch("assets=paired/'gateway-pair/candidate'", "assets=HERE/'native-tpot-package/gateway'")
    patch("assert base.digest(assets)==plan['gateway_arms']['candidate']['binary_sha256']",
          f"assert base.digest(assets)=='{BINARY_SHA}'")
    patch("'warm_only':", "'control':")
    patch("            if arm=='warm_balance':\n                config['routing']['tie_epsilon']=0.10",
          "            config['routing']['tie_epsilon']=0.10\n            config['routing']['weights']['tpot']=0.15 if arm=='decode' else 0")
    patch("'warm_balance':", "'decode':")
    patch("            base.save(file,config)",
          "            base.save(file,config)\n"
          f"            expected_hash='{DECODE_SHA}' if arm=='decode' else '{CONTROL_SHA}'\n"
          "            assert base.digest(file)==expected_hash")
    patch("                summary['semantic_warm']=base.read(folder/'G/semantic-warm.safe.json')",
          "                summary['semantic_warm']=base.read(folder/'G/semantic-warm.safe.json')\n"
          "                summary['admitted_decode_preferences']=count_admitted_decode_preferences(folder/'G')\n"
          "                if arm=='control': assert summary['admitted_decode_preferences']==0")
    patch("def run():", MARKER_COUNTER + "\n\ndef run():")
    patch("C64 L3 worker warm-up and first-token balancing ablation", "C64 first-token native TPOT weight ablation")
    source = source.replace("l3-warm-progress.safe.json", "native-tpot-progress.safe.json")
    source = source.replace("l3-warm-comparison.safe.json", "native-tpot-comparison.safe.json")
    source = source.replace("L3_WARM_", "NATIVE_TPOT_")
    compile(source, "run_native_tpot_ab.py", "exec")
    (HERE / "run_native_tpot_ab.py").write_text(source, encoding="utf-8")


if __name__ == "__main__":
    make_runner()
    stage_binary()
