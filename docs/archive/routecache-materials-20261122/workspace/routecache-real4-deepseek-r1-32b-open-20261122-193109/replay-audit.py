"""Record L3 publication times and reconcile them with the persisted Redis text."""
from base64 import b64decode
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import socket
import threading
import time

from answer_audit import completion_text, user_question


PATTERN = "routecache:sem-v*:doc:*"
CHANNEL = "__keyspace@0__:"


class RedisWire:
    def __init__(self, port):
        self.socket = socket.create_connection(("127.0.0.1", port), timeout=8)
        self.reader = self.socket.makefile("rb")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        self.reader.close()
        self.socket.close()

    def read(self):
        line = self.reader.readline()
        if not line.endswith(b"\r\n"):
            raise EOFError("Incomplete Redis reply")
        category, value = line[:1], line[1:-2]
        if category == b"*":
            return [self.read() for _ in range(int(value))]
        if category == b"$":
            size = int(value)
            if size == -1:
                return None
            body = self.reader.read(size + 2)
            if len(body) != size + 2 or not body.endswith(b"\r\n"):
                raise EOFError("Incomplete Redis bulk reply")
            return body[:-2]
        if category == b":":
            return int(value)
        if category == b"+":
            return value
        raise RuntimeError(f"Redis reply {line[:200]!r}")

    def pipeline(self, commands):
        frames = []
        for command in commands:
            frames.append(f"*{len(command)}\r\n".encode())
            for arg in command:
                data = str(arg).encode("utf-8")
                frames.extend((f"${len(data)}\r\n".encode(), data, b"\r\n"))
        self.socket.sendall(b"".join(frames))
        return [self.read() for _ in commands]

    def command(self, *args):
        return self.pipeline([args])[0]


class PublicationAudit:
    """Subscribe during measurement. Scan values only after measuring and draining."""

    def __init__(self, port, folder):
        self.port = port
        self.folder = folder
        self.stop = threading.Event()
        self.failure = None
        self.previous = None
        self.subscriber = None
        self.worker = None
        self.tally = 0
        self.inventory = 0

    def start(self):
        with RedisWire(self.port) as redis:
            self.previous = redis.command("CONFIG","GET","notify-keyspace-events")[1].decode("ascii")
            enabled = "".join(dict.fromkeys(self.previous + "Kh"))
            redis.command("CONFIG","SET","notify-keyspace-events",enabled)
        self.subscriber = RedisWire(self.port)
        pattern = CHANNEL + PATTERN
        ack = self.subscriber.command("PSUBSCRIBE",pattern)
        if ack[:2] != [b"psubscribe",pattern.encode()]:
            raise RuntimeError("L3 publication observer did not subscribe")
        self.subscriber.socket.settimeout(None)
        self.worker = threading.Thread(target=self.watch, name="l3-publications", daemon=True)
        self.worker.start()

    def watch(self):
        try:
            with (self.folder/"l3-publications.jsonl").open("w",encoding="utf-8") as log:
                while not self.stop.is_set():
                    message = self.subscriber.read()
                    if len(message) == 4 and message[0] == b"pmessage" and message[3] == b"hset":
                        key = message[2].decode("ascii").removeprefix(CHANNEL)
                        log.write(json.dumps({"key":key,"observed_ns":time.time_ns()})+"\n")
                        self.tally += 1
        except (OSError,EOFError,RuntimeError,ValueError) as error:
            if not self.stop.is_set():
                self.failure = str(error)

    def snapshot(self):
        with RedisWire(self.port) as redis, (self.folder/"l3-persisted.jsonl").open("w",encoding="utf-8") as log:
            cursor, keys = "0",set()
            while True:
                cursor,new = redis.command("SCAN",cursor,"MATCH",PATTERN,"COUNT",512)
                keys.update(key.decode("ascii") for key in new)
                cursor = cursor.decode("ascii")
                if cursor == "0":
                    break
            keys = sorted(keys)
            for index in range(0,len(keys),128):
                batch = keys[index:index+128]
                commands = [("HGET",key,"payload") for key in batch]
                for key,raw in zip(batch,redis.pipeline(commands),strict=True):
                    if not raw:
                        continue
                    entry = json.loads(raw)
                    if entry.get("entry_kind") != "routecache_semantic":
                        continue
                    value = b64decode(entry["value"],validate=True)
                    text = completion_text(json.loads(value))
                    row = {"key":key,"prompt_scope":entry["prompt_scope"],"question":entry["question"],
                           "stored_at_s":entry["stored_at"],"expires_at_s":entry["expires_at"],
                           "text":text,"value_sha256":sha256(value).hexdigest()}
                    self.inventory += 1
                    log.write(json.dumps(row,ensure_ascii=False)+"\n")

    def close(self):
        self.stop.set()
        try:
            if self.subscriber is not None:
                try:
                    self.subscriber.socket.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                if self.worker is not None:
                    self.worker.join(5)
                    if self.worker.is_alive():
                        raise RuntimeError("L3 publication observer failed to stop")
                self.subscriber.close()
        finally:
            if self.previous is not None:
                with RedisWire(self.port) as redis:
                    redis.command("CONFIG","SET","notify-keyspace-events",self.previous)
        (self.folder/"l3-audit.json").write_text(json.dumps(
            {"hash_publications":self.tally,"persisted_profiles":self.inventory,"failure":self.failure,
             "read_only_inventory_after_drain":True,"publication_flags_restored":True},indent=2)+"\n",encoding="utf-8")
        if self.failure:
            raise RuntimeError(f"L3 publication observer failed: {self.failure}")


def jsonl(path):
    with path.open(encoding="utf-8") as handle:
        yield from map(json.loads,handle)


def prompt_scope(body):
    prompts = [message["content"].strip() for message in body["messages"]
               if message["role"] in ("system","developer") and message["content"].strip()]
    return sha256("\n".join(prompts).encode("utf-8")).hexdigest()[:32]


def persisted_index(folder):
    events = defaultdict(list)
    for record in jsonl(folder/"l3-publications.jsonl"):
        events[record["key"]].append(record["observed_ns"])
    index = defaultdict(list)
    for row in jsonl(folder/"l3-persisted.jsonl"):
        observed = events[row["key"]]
        # Multiple publications lack an immutable link to the retained version.
        if len(observed) == 1 and row["stored_at_s"] * 10**9 <= observed[0]:
            index[(row["prompt_scope"],row["question"])].append(row | {"published_before_ns":observed[0]})
    return index


def earlier_origin_candidates(folder, labels, observations, raw_records, stream, body_digest, compare_answer):
    """Index exact, genuinely stored origin output by its frozen benchmark family."""
    profiles = persisted_index(folder)
    candidates = defaultdict(list)
    if not profiles:
        return candidates
    for rec in raw_records:
        metadata = rec.get("metadata") or {}
        label = labels.get(metadata.get("conversation_id"),{})
        if label.get("kind") != "semantic" or not label.get("anchor"):
            continue
        header, access = observations(metadata.get("x_request_id"))
        if header.get("x-cache-layer") or access.get("cache_layer"):
            continue
        if access.get("cache_outcome") != "MISS" or not access.get("backend_id"):
            continue
        body = rec.get("payload")
        if not body or body_digest(body) != label.get("payload_sha256"):
            continue
        scopes = prompt_scope(body)
        persisted = profiles.get((scopes,user_question(body)))
        if not persisted:
            continue
        answer, complete, _, _, _, _, finishes, thought, refused = stream(rec)
        begin = metadata.get("request_start_ns")
        end = metadata.get("request_end_ns")
        if not (complete and finishes == ["stop"] and not thought and not refused and begin and end
                and compare_answer(answer,label["answer"])[0]):
            continue
        for entry in persisted:
            ack = entry["published_before_ns"]
            if answer != entry["text"] or ack < begin:
                continue
            key = (label["anchor"],scopes,answer)
            candidates[key].append({"redis_key":entry["key"],"persisted_value_sha256":entry["value_sha256"],
                                    "origin_session_id":metadata["conversation_id"],
                                    "origin_gateway_request_id":header.get("x-request-id"),
                                    "published_before_ns":ack,"origin_end_ns":end,
                                    "ready_before_ns":max(end,ack)})
    for values in candidates.values():
        values.sort(key=lambda row: row["ready_before_ns"])
    return candidates
