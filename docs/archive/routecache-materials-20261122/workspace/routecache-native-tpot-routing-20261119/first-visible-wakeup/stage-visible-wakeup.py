"""Stage old and first-visible-wakeup Linux gateways on the same test configuration."""
import hashlib
import json
from pathlib import Path
import shutil
import tarfile


HERE = Path(__file__).resolve().parent
PACKAGE = "gateway-first-visible-wakeup-linux-amd64.tar.gz"
PACKAGE_SHA = "b537ecdd86264d553009b2e5c8cbcbec32c85a065457e42586bf8737b36cc0f2"
WAKE_SHA = "a7260dd190e23b9ad88c602d4d37070bf1ea679fdd9ed387e36b7607766bf406"
CONTROL_SHA = "5be92e8f444dfa06fc836f6e5b50bed0aa71137dfbc2608ca5ee03fd0bd28dd7"
CONFIG_SHA = "886e86da46625d0932a9fa76d939359b8cdeae284e206e8598db7a99d2f5a1c1"
OTHER_MIX_SHA = "3e64a6a2bd962d518e56df4185c489a31e0dec54240bd969bb9d176e6a54bae2"
RESTRICT = {"mix62": ("gpu1", "gpu2"), "mix63": ("gpu2",)}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stage_binary():
    archive = HERE / PACKAGE
    if digest(archive) != PACKAGE_SHA:
        raise ValueError("candidate archive hash mismatch")
    target = HERE / "first-visible-package"
    target.mkdir(mode=0o700)
    with tarfile.open(archive, "r:gz") as bundle:
        members = bundle.getmembers()
        if [member.name for member in members] != ["gateway", "manifest.json"] or not all(m.isfile() for m in members):
            raise ValueError("unexpected archive members")
        for entry in members:
            with bundle.extractfile(entry) as source, (target/entry.name).open("xb") as output:
                shutil.copyfileobj(source, output)
    manifest = json.loads((target/"manifest.json").read_bytes())
    candidate = target/"gateway"
    if digest(candidate) != WAKE_SHA or manifest["binary_sha256"] != WAKE_SHA:
        raise ValueError("candidate binary hash mismatch")
    if digest(HERE/"native-tpot-package/gateway") != CONTROL_SHA:
        raise ValueError("control binary hash mismatch")
    candidate.chmod(0o700)


HOOK = r'''
def capture_prefill_queue(folder, cfg, phase):
    from urllib.error import URLError
    from urllib.request import urlopen
    result = {}
    try:
        assert cfg["server"]["listen"] == "127.0.0.1:19490"
        with urlopen("http://127.0.0.1:19490/debug/instances", timeout=1) as response:
            queue = json.load(response)["queue"]
        assert queue["enabled"]
        result = {key: int(queue[key]) for key in
                  ("release_wakeups_unspecified_total", "release_events", "release_coalesced")}
    except (URLError, ValueError, KeyError, TimeoutError) as exc:
        result = {"unavailable_reason": type(exc).__name__}
    (folder/f"prefill-queue-{phase}.safe.json").write_text(json.dumps(result), encoding="utf-8")
'''


def stage_runner():
    source = (HERE/"run_native_mixed.py").read_text(encoding="utf-8")

    def patch(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError("unexpected reference anchor: " + old)
        source = source.replace(old, new, 1)

    patch("routecache-c64-native-mixed-20261119", "routecache-c64-first-visible-wakeup-20261119")
    patch("assets=HERE/'native-tpot-package/gateway'\n"
          f"    assert base.digest(assets)=='{CONTROL_SHA}'",
          "assets={'control':HERE/'native-tpot-package/gateway','wakeup':HERE/'first-visible-package/gateway'}\n"
          f"    arm_digests={{'control':'{CONTROL_SHA}','wakeup':'{WAKE_SHA}'}}\n"
          "    assert {arm:base.digest(path) for arm,path in assets.items()}==arm_digests")
    patch("'gateway_binary_sha256':base.digest(assets)", "'gateway_binary_sha256_by_arm':arm_digests")
    patch("[str(assets),'-config'", "[str(assets[arm]),'-config'")
    patch("('gateway',assets)", "('gateway',assets[arm])")
    patch(f"            restricted={RESTRICT!r}[arm]", "            restricted=('gpu1','gpu2')")
    patch("                assert exact_route['admission']['overrides']=="
          "{node:{'max_inflight_requests':15} for node in " + repr(RESTRICT) + "[arm]}",
          "                assert exact_route['admission']['overrides']=="
          "{node:{'max_inflight_requests':15} for node in ('gpu1','gpu2')}")
    patch(OTHER_MIX_SHA, CONFIG_SHA)
    source = source.replace("'mix62'", "'control'").replace("'mix63'", "'wakeup'")
    patch("C64 mixed per-instance inflight caps with a pending-first-token cap of 9",
          "C64 event-driven waiting-slot release with identical per-instance admission settings")
    patch("                runner.warm_semantic_dependencies=warm_semantic_dependencies",
          "                for phase in ('before','after'):\n"
          "                    marker=f'snapshot(folder,\"{phase}\",hosts)'\n"
          "                    hooks=[line for line in source.splitlines() if line.strip()==marker]\n"
          "                    assert len(hooks)==1\n"
          "                    hook=hooks[0]\n"
          "                    pad=hook[:len(hook)-len(hook.lstrip())]\n"
          "                    source=source.replace(hook,hook+f'\\n{pad}capture_prefill_queue(folder,cfg,{phase!r})',1)\n"
          "                runner.capture_prefill_queue=capture_prefill_queue\n"
          "                runner.warm_semantic_dependencies=warm_semantic_dependencies")
    patch("                summary['queue_observation']=count_admitted_decode_preferences(folder/'G')",
          "                summary['queue_observation']=count_admitted_decode_preferences(folder/'G')\n"
          "                summary['prefill_queue_snapshots']={phase:base.read(folder/'G'/f'prefill-queue-{phase}.safe.json')\n"
          "                                                    for phase in ('before','after')}")
    patch("\ndef run():", "\n" + HOOK + "\n\ndef run():")
    source = source.replace("native-mixed-", "native-visible-wakeup-")
    source = source.replace("NATIVE_MIXED_", "NATIVE_VISIBLE_WAKEUP_")
    compile(source, "run_native_visible_wakeup.py", "exec")
    with (HERE/"run_native_visible_wakeup.py").open("x", encoding="utf-8") as output:
        output.write(source)


if __name__ == "__main__":
    stage_runner()
    stage_binary()
    print("staged", CONTROL_SHA, WAKE_SHA, CONFIG_SHA)
