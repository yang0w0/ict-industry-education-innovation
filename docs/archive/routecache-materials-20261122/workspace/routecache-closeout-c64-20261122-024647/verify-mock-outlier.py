import concurrent.futures
from http.client import HTTPConnection
import json
from pathlib import Path
import runpy
import sys
import time
import urllib.error

import yaml


project, results = map(Path, sys.argv[1:])
fixture = results / "original-final"
runner = runpy.run_path(str(fixture / "run_c64.py"))
folder = results / ("outlier-fault-" + time.strftime("%H%M%S"))
nodes = runner["NODES"]
ports = runner["free_ports"](5)
gateway = ports.pop()
http = runner["http"]


def request(index):
    query = {"model": "mock", "messages": [{"role": "user", "content": f"Short calculation {index}"}],
             "stream": True, "max_tokens": 16, "temperature": 0}
    try:
        _, data = http(gateway, "v1/chat/completions", query, timeout=8)
        return data.endswith(b"data: [DONE]\n\n")
    except (OSError, urllib.error.HTTPError):
        return False


with runner["Processes"](folder) as owned:
    for node, port in zip(nodes, ports, strict=True):
        backend = owned.start(node, [fixture / "mock.exe", "-addr", f"127.0.0.1:{port}",
            "-node-id", node, "-model-name", "mock", "-tokens-min", 4, "-tokens-max", 4,
            "-base-latency-ms", 120, "-tpot-ms", 8, "-queue-threshold", 16])
        runner["ready"](port, "health", backend)
    profile = yaml.safe_load((project / "config/config.blueprint.yaml").read_text(encoding="utf-8"))
    profile["server"]["listen"] = f"127.0.0.1:{gateway}"
    profile["gateway"]["mode"] = "router_only"
    profile["models"][0]["endpoints"] = [
        {"id": node, "url": f"http://127.0.0.1:{port}", "weight": 1} for node, port in zip(nodes, ports, strict=True)
    ]
    profile["cache"]["enabled"] = False
    profile["cache"]["l3"]["enabled"] = False
    config = folder / "gateway.yaml"
    config.write_text(yaml.safe_dump(profile), encoding="utf-8")
    gw = owned.start("gateway", [results / "gateway.exe", "-config", config])
    runner["ready"](gateway, "healthz", gw)
    with concurrent.futures.ThreadPoolExecutor(max_workers=64) as pool:
        assert all(pool.map(request, range(192)))
        warm = [json.loads(http(p, "admin/status")[1])["completed"] for p in ports]
        assert min(warm) >= profile["breaker"]["outlier"]["min_requests"], warm
        for attempt in range(3):
            conn = HTTPConnection("127.0.0.1", ports[-1], timeout=2)
            try:
                conn.request("POST", "/admin/fault?baseLatencyMs=4000", body=b"", headers={"Connection": "close"})
                reply = conn.getresponse()
                assert reply.status == 200, reply.status
                response = json.loads(reply.read())
                break
            except ConnectionResetError:
                if attempt == 2:
                    raise
                time.sleep(.2)
            finally:
                conn.close()
        assert response["base_latency_ms"] == 4000, response
        assert http(ports[-1], "health")[0]
        start = time.monotonic()
        attempts = [pool.submit(request, i + 192) for i in range(64)]
        samples = []
        while time.monotonic() - start < 6:
            status = json.loads(http(gateway, "debug/instances", timeout=.5)[1])["instances"]
            states = {x["id"]: x["breaker"] for x in status}
            elapsed = time.monotonic() - start
            samples.append({"elapsed_ms": elapsed * 1000, "breakers": states})
            if states[nodes[-1]] == "open":
                break
            time.sleep(.05)
        healthy = http(ports[-1], "health")[0]
        passed = sum(bool(task.result()) for task in attempts)
    report = {"injected_upstream_prefill_ms": response["base_latency_ms"],
              "warmup_completed": dict(zip(nodes, warm, strict=True)), "http_health_stayed_200": bool(healthy),
              "isolation_elapsed_ms": samples[-1]["elapsed_ms"],
              "healthy_peers_remained_closed": all(row["breakers"][node] == "closed" for row in samples for node in nodes[:-1]),
              "slow_node_isolated": samples[-1]["breakers"][nodes[-1]] == "open",
              "test_streams_completed_successfully": passed, "samples": samples}
    runner["save"](folder / "verification.json", report)
    print(json.dumps({k: v for k, v in report.items() if k != "samples"}))
    assert report["slow_node_isolated"] and report["isolation_elapsed_ms"] < 3000
    assert report["http_health_stayed_200"] and report["healthy_peers_remained_closed"]
