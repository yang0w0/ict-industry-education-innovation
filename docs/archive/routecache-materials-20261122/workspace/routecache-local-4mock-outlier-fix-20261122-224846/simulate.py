import argparse
import asyncio
import collections
import contextlib
import json
from pathlib import Path
import signal
import socket
import subprocess
import time
import urllib.request

import yaml


HERE = Path(__file__).resolve().parent
HOST = "127.0.0.1"
RPS = 12.914
NODES = [f"origin-{i}" for i in range(4)]
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def port_reservations(count):
    with contextlib.ExitStack() as stack:
        sockets = [stack.enter_context(socket.socket()) for _ in range(count)]
        for listener in sockets:
            listener.bind((HOST, 0))
        return [listener.getsockname()[1] for listener in sockets]


def get(port, path, method="GET"):
    req = urllib.request.Request(f"http://{HOST}:{port}{path}", method=method)
    with HTTP.open(req, timeout=2) as response:
        return response.read()


def wait_for(predicate, limit=10):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        try:
            value = predicate()
            if value:
                return value
        except (OSError, ValueError):
            time.sleep(.1)
            continue
        time.sleep(.1)
    raise AssertionError(f"condition not met within {limit}s")


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def state_rows(payload):
    if isinstance(payload, dict):
        if {"id", "breaker", "healthy"} <= payload.keys():
            yield payload
        else:
            for value in payload.values():
                yield from state_rows(value)
    elif isinstance(payload, list):
        for value in payload:
            yield from state_rows(value)


class LocalStack:
    def __init__(self, repo, kind):
        self.repo = repo
        self.kind = kind
        self.path = HERE / kind
        self.path.mkdir(exist_ok=False)
        self.commands = []
        self.procs = []
        self.gateway, *ports = port_reservations(9)
        self.origins, self.fixture_ports = ports[:4], ports[4:]

    def start_process(self, label, args):
        command = [str(x) for x in args]
        with (self.path / f"{label}.log").open("wb") as output:
            proc = subprocess.Popen(command, cwd=self.repo, stdout=output, stderr=subprocess.STDOUT,
                                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        self.procs.append((label, proc))
        self.commands.append({"label": label, "command": command, "pid": proc.pid})
        write_json(self.path / "processes.json", self.commands)

    def __enter__(self):
        try:
            original = yaml.safe_load((self.repo / "config/config.blueprint.yaml").read_text(encoding="utf-8"))
            cfg = yaml.safe_load((self.repo / "config/config.blueprint.yaml").read_text(encoding="utf-8"))
            cfg["server"]["listen"] = f"{HOST}:{self.gateway}"
            cfg["models"][0]["endpoints"] = [
                {"id": name, "url": f"http://{HOST}:{port}", "weight": 1}
                for name, port in zip(NODES, self.fixture_ports)
            ]
            cfg["cache"]["l2"]["driver"] = "memory"
            cfg["cache"]["l2"].pop("compression", None)
            cfg["cache"]["l2"].pop("sliding_ttl", None)
            cfg["cache"]["l3"]["enabled"] = False
            for key in ("routing", "breaker", "retry", "collector"):
                assert cfg[key] == original[key]
            assert cfg["cache"]["singleflight"] == original["cache"]["singleflight"]
            config_path = self.path / "gateway.yaml"
            config_path.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
            binary = "gateway-before.exe" if self.kind == "before-a" else "gateway-local.exe"
            for i, port in enumerate(self.origins):
                self.start_process(NODES[i], [
                    HERE / "mock-backend.exe", f"-addr={HOST}:{port}", f"-node-id={NODES[i]}",
                    f"-seed={610+i}", "-base-latency-ms=70", "-tpot-ms=5", "-tokens-min=6",
                    "-tokens-max=6", "-queue-threshold=16", "-queue-slope-ms=5",
                    "-max-queue-delay-ms=120", "-prefix-cache-capacity=0",
                ])
            for port in self.origins:
                wait_for(lambda: get(port, "/health"))
            self.start_process("fixture", [HERE / "fixture.exe"] + [
                f"{HOST}:{port}=http://{HOST}:{origin}" for port, origin in zip(self.fixture_ports, self.origins)
            ])
            for port in self.fixture_ports:
                wait_for(lambda: get(port, "/health"))
            self.start_process("gateway", [HERE / binary, "-config", config_path])
            wait_for(lambda: self.states() == dict.fromkeys(NODES, "closed"))
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *_):
        exits = []
        for label, proc in reversed(self.procs):
            method = "already_exited"
            if proc.poll() is None:
                try:
                    proc.send_signal(signal.CTRL_BREAK_EVENT)
                    proc.wait(4)
                    method = "ctrl_break"
                except (OSError, subprocess.TimeoutExpired):
                    proc.terminate()
                    try:
                        proc.wait(4)
                        method = "terminate"
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(4)
                        method = "kill"
            exits.append({"label": label, "pid": proc.pid, "exit_code": proc.returncode, "method": method})
        write_json(self.path / "cleanup.json", exits)

    def instances(self):
        payload = json.loads(get(self.gateway, "/debug/instances"))
        return {row["id"]: row for row in state_rows(payload)}

    def states(self):
        return {node: row["breaker"] for node, row in self.instances().items() if row["healthy"]}

    def instance_errors(self):
        return {node: row["total_failures"] for node, row in self.instances().items()}

    def log(self):
        rows = []
        for line in (self.path / "gateway.log").read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
        return rows

    def stats(self, rows):
        req = [row for row in rows if row.get("msg") == "request"]
        transitions = [row for row in rows if row.get("msg") == "breaker_transition"]
        return {
            "statuses": dict(collections.Counter(row["status"] for row in req)),
            "live_499": sum(row.get("status") == 499 and row.get("cache_delivery_mode") == "live_fanout" for row in req),
            "post_header_timeouts": sum(row.get("status") == 503 and row.get("upstream_failure_scope") == "upstream_prefill" for row in req),
            "queue_503": sum(row.get("status") == 503 and row.get("overload") and not row.get("backend_id") for row in req),
            "queue_503_reasons": dict(collections.Counter(
                row.get("queue_reject", row.get("route_reject", "")) for row in req
                if row.get("status") == 503 and row.get("overload") and not row.get("backend_id")
            )),
            "access_failures": dict(collections.Counter(
                row.get("upstream_failure_scope", "none") for row in req if row.get("status", 200) >= 500
            )),
            "healthy_ejections": [row for row in transitions if row["breaker"] == "open" and row["healthy"]],
            "transitions": transitions,
        }

    async def chat(self, tag, timeout):
        body = json.dumps({"model": "mock", "stream": True, "temperature": 0, "max_tokens": 6,
                           "messages": [{"role": "user", "content": tag + " verify local replica health"}]}).encode()
        request = (f"POST /v1/chat/completions HTTP/1.1\r\nHost: {HOST}\r\nContent-Type: application/json\r\n"
                   f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n").encode() + body
        start = time.monotonic()
        writer = None
        headers = b""
        try:
            async with asyncio.timeout(timeout):
                reader, writer = await asyncio.open_connection(HOST, self.gateway)
                writer.write(request)
                await writer.drain()
                headers = await reader.readuntil(b"\r\n\r\n")
                answer = await reader.read()
            status = int(headers.split(b" ", 2)[1])
            result = f"http_{status}" if status != 200 or b"data: [DONE]" in answer else "incomplete_200"
        except TimeoutError:
            result = "client_timeout_after_headers" if headers else "client_timeout_before_headers"
        except (OSError, asyncio.IncompleteReadError) as exc:
            result = type(exc).__name__
        finally:
            if writer:
                writer.close()
                with contextlib.suppress(OSError):
                    await writer.wait_closed()
        return {"request": tag, "result": result, "elapsed_ms": round((time.monotonic() - start) * 1000, 3)}

    async def burst(self, tag, count, timeout):
        return await asyncio.gather(*(self.chat(f"{tag}-{i:04}", timeout) for i in range(count)))

    def transition(self, previous, next_state):
        return next((row for row in self.log() if row.get("msg") == "breaker_transition" and
                     row.get("instance") == NODES[0] and row.get("previous") == previous and
                     row.get("breaker") == next_state), None)

    async def overload(self):
        closed = []
        for wave in range(3):
            closed += await self.burst(f"close-c128-{wave}", 128, 3.0)
            await asyncio.sleep(.35)
        await asyncio.sleep(.8)
        cut = self.log()
        report = {"scenario": self.kind, "closed_concurrency": 128, "c128_waves": 3, "c128": self.stats(cut),
                  "c128_client": dict(collections.Counter(row["result"] for row in closed)),
                  "c128_last_state": self.states(), "c128_instance_failures": self.instance_errors()}
        write_json(self.path / "clients-c128.json", closed)
        write_json(self.path / "result.json", report)
        assert report["c128"]["live_499"] >= 80, report
        if self.kind == "before-a":
            assert report["c128"]["healthy_ejections"], report
            return
        assert not report["c128"]["healthy_ejections"] and report["c128_last_state"] == dict.fromkeys(NODES, "closed"), report
        assert report["c128_instance_failures"] == dict.fromkeys(NODES, 0), report

        initial = asyncio.create_task(self.burst("first-burst", 128, 30.0))
        await asyncio.sleep(1.0)
        start = time.monotonic()
        rate = []
        actual_times = []
        for i in range(round(RPS * 20)):
            await asyncio.sleep(max(0, start + i / RPS - time.monotonic()))
            actual_times.append(time.monotonic())
            rate.append(asyncio.create_task(self.chat(f"first-open-{i:04}", 30.0)))
        arrivals = (len(actual_times) - 1) / (actual_times[-1] - actual_times[0])
        rows = await initial + await asyncio.gather(*rate)
        await asyncio.sleep(1.0)
        report["open_arrival_rps"] = round(arrivals, 4)
        report["first_and_queue"] = self.stats(self.log()[len(cut):])
        report["first_and_queue_client"] = dict(collections.Counter(row["result"] for row in rows))
        report["final_state"] = self.states()
        report["final_instance_failures"] = self.instance_errors()
        write_json(self.path / "clients-first-and-queue.json", rows)
        write_json(self.path / "result.json", report)
        assert report["first_and_queue"]["post_header_timeouts"] >= 20, report
        assert report["first_and_queue"]["queue_503"] > 0, report
        assert not report["first_and_queue"]["healthy_ejections"], report
        assert report["final_state"] == dict.fromkeys(NODES, "closed"), report
        assert report["final_instance_failures"] == dict.fromkeys(NODES, 0), report

    async def single_node_fault(self):
        clients = await self.burst("warm", 64, 10.0)
        get(self.origins[0], "/admin/config?errorRate=1&errorStatus=500", "POST")
        get(self.fixture_ports[0], "/fixture/disconnect?enabled=1", "POST")
        opened = None
        for wave in range(14):
            clients += await self.burst(f"fault-{wave}", 36, 8.0)
            await asyncio.sleep(.25)
            opened = self.transition("closed", "open")
            if opened:
                break
        assert opened and opened["reason"] == "error_rate_outlier" and opened["healthy"], opened
        states_at_open = self.states()
        for wave in range(3):
            clients += await self.burst(f"isolated-{wave}", 36, 8.0)
            await asyncio.sleep(.2)

        get(self.origins[0], "/admin/config?errorRate=0", "POST")
        get(self.fixture_ports[0], "/fixture/disconnect?enabled=0", "POST")
        for wave in range(30):
            clients += await self.burst(f"recover-{wave}", 28, 8.0)
            await asyncio.sleep(.3)
            if self.transition("half_open", "closed"):
                break
        await asyncio.sleep(.3)
        logs = self.log()
        half = self.transition("open", "half_open")
        closed = self.transition("half_open", "closed")
        open_ts = opened["ts"]
        half_ts = half["ts"] if half else None
        survivors = dict(collections.Counter(
            row["backend_id"] for row in logs if row.get("msg") == "request" and row.get("status") == 200 and
            row.get("backend_id") and half_ts and open_ts < row["ts"] < half_ts
        ))
        report = {"scenario": self.kind, "during_open": states_at_open, "post_open_200_by_replica": survivors,
                  "final_state": self.states(), **self.stats(logs)}
        write_json(self.path / "clients-fault-recovery.json", clients)
        write_json(self.path / "result.json", report)
        assert len(report["healthy_ejections"]) == 1 and opened["instance"] == NODES[0], report
        window = opened.get("outlier_window", {})
        reasons = window.get("failure_reasons", {})
        assert set(reasons) == {"status_5xx", "transport"} and all(n > 0 for n in reasons.values()), report
        assert sum(reasons.values()) == window["failures"] and window["requests"] >= 20 and window["error_rate"] > .15, report
        assert half and closed and closed["reason"] == "inference_success", report
        assert set(survivors) == set(NODES[1:]) and all(n > 0 for n in survivors.values()), report
        assert report["final_state"] == dict.fromkeys(NODES, "closed"), report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("repo", type=Path)
    parser.add_argument("kind", choices=["before-a", "fixed-a", "fixed-b"])
    args = parser.parse_args()
    with LocalStack(args.repo, args.kind) as stack:
        asyncio.run(stack.single_node_fault() if args.kind == "fixed-b" else stack.overload())
    print(f"{args.kind}: passed")
