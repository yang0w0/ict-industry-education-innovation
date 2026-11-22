"""Own the benchmark lock and only the seven temporary supporting services."""
import fcntl
import json
import os
from pathlib import Path
import sys
import time

from state import DEPLOY, LOCK, MANAGER, load, snapshot

HERE = Path(__file__).resolve().parent


def save(name, value):
    dest = HERE/name
    tmp = dest.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2))
    tmp.chmod(0o600)
    tmp.replace(dest)


def main():
    os.umask(0o077)
    sys.path.insert(0, str(MANAGER))
    import manage_d52 as manager
    with LOCK.open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = snapshot()
        assert state["hostname"] == "autodl-container-16vw4zvw9r-dd5196c5"
        assert not state["recognized_tasks"] and not state["listeners"]
        assert state["gpu_clients"] == {"exit": 0, "rows": []}
        assert not any(r["owned_alive"] for r in state["recorded"])
        cfg = load(MANAGER/"runtime-before-mps.json")
        current = load(MANAGER/"runtime.json")
        assert cfg["services"] == current["services"] and not cfg.get("mps", {}).get("enabled")
        assert not current.get("mps", {}).get("enabled") and not any(
            k.startswith("CUDA_MPS_") for s in cfg["services"] for k in s["env"])
        assert state["hashes"][str(DEPLOY/"gateway-latest")] == "a501fe9bf99a95c53e302113ef33cb638b722c328994bf988c048e278a3f1f83"
        cards = [[v.strip() for v in row.split(",")] for row in state["gpu"]["rows"]]
        assert len(cards) == 2 and all("RTX PRO 6000 Blackwell" in g[1] and int(g[3]) >= 97000 and int(g[4]) == 0 for g in cards)
        assert [int(g[0]) for g in cards] == [0, 1]
        cfg["gpu_uuids"] = [g[2] for g in cards]
        cfg["services"] = [s for s in cfg["services"] if s["name"] != "gateway"]
        assert len(cfg["services"]) == 7
        for s in cfg["services"]:
            if s["name"].startswith("vllm-"):
                a = s["args"]
                assert [a[a.index(k)+1] for k in ("--max-num-seqs", "--max-model-len", "--max-num-batched-tokens")] == ["32", "32768", "8192"]
                assert s["env"]["CUDA_VISIBLE_DEVICES"] == ("0" if s["port"] in [19011, 19012] else "1")
            assert Path(s["args"][0]).is_file() and Path(s["cwd"]).is_dir()
        save("runtime.json", cfg)
        manager.R = HERE
        save("supervisor.json", dict(stage="STARTING", pid=os.getpid(), unix=time.time()))
        try:
            manager.start()
            save("support-ready.json", manager.status())
            save("supervisor.json", dict(stage="READY", pid=os.getpid(), unix=time.time()))
            until = time.monotonic() + 5400
            while not (HERE/"finish").is_file() and time.monotonic() < until:
                time.sleep(2)
        finally:
            manager.stop_rows(load(HERE/"processes.json", []))
            save("support-stopped.json", manager.status())
            save("supervisor.json", dict(stage="STOPPED", pid=os.getpid(), unix=time.time()))


if __name__ == "__main__":
    main()
