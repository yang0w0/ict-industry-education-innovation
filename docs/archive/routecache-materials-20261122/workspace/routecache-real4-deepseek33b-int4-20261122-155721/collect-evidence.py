"""Download one completed benchmark without logging binary data or credentials.

Use an already authenticated SSH client. Publish only hash-verified archives.
"""
import hashlib
import json
from pathlib import Path
import shlex

ROOT_FILES = ("preflight.json","deployment.json","stack.json","cleanup.json","final-cleanup.json",
              "runner.log","progress.jsonl","summary.json","ceiling-sweep.csv","workload-manifest.json",
              "download-progress.json","tokenizer-audit.log","download-parallel.log","model-metadata.json")
ARM_FILES = ("result.json","cache-before.json","cache-after.json","prefix-reset.json","arm-plan.json",
             "native-receipt.json","archive-sha256.json","requests-verified.csv","aiperf/profile_export_aiperf.json",
             "c64-live-evidence.json","warmup-results.json","warmup-retries.json","telemetry.jsonl")


def get_file(connection, remote, dest, expected=None):
    if dest.is_file() and expected:
        with dest.open("rb") as handle:
            if hashlib.file_digest(handle,"sha256").hexdigest() == expected:
                return
    dest.parent.mkdir(parents=True,exist_ok=True)
    part = dest.with_suffix(dest.suffix+".part")
    h = hashlib.sha256()
    channel = connection.get_transport().open_session(window_size=16*1024*1024,timeout=20)
    channel.settimeout(45)
    channel.exec_command("cat -- "+shlex.quote(str(remote)))
    try:
        with part.open("wb") as stream:
            while chunk := channel.recv(256*1024):
                stream.write(chunk)
                h.update(chunk)
        if channel.recv_exit_status() != 0:
            raise OSError(f"Remote file unavailable: {remote}")
        if expected and h.hexdigest() != expected:
            raise ValueError(f"Archive digest mismatch: {remote}")
        part.replace(dest)
    finally:
        channel.close()


def pull(connection, remote, here):
    from pathlib import PurePosixPath
    remote = PurePosixPath(remote)
    with connection.open_sftp() as s:
        known = set(s.listdir(str(remote)))
        for name in ROOT_FILES:
            if name in known:
                get_file(connection,remote/name,here/name)
        if "preflight" in known:
            cmd = f"cd {shlex.quote(str(remote))} && tar -czf preflight-raw.tar.gz preflight preflight.json deployment.json stack.json services"
            i,o,e = connection.exec_command(cmd,timeout=35)
            assert o.channel.recv_exit_status()==0
            get_file(connection,remote/"preflight-raw.tar.gz",here/"preflight-raw.tar.gz")
        arms = sorted(n for n in known if n.startswith(("1A-","1B-","2A-","2B-","2C-")))
        for name in arms:
            available = set(s.listdir(str(remote/name)))
            for file in ARM_FILES:
                if file.split("/")[0] not in available:
                    continue
                if "/" in file:
                    try:
                        s.stat(str(remote/name/file))
                    except OSError:
                        continue
                get_file(connection,remote/name/file,here/name/file)
            if "raw-aiperf.tar.gz" in available:
                expected = json.loads((here/name/"archive-sha256.json").read_text(encoding="utf8"))["raw-aiperf.tar.gz"]
                get_file(connection,remote/name/"raw-aiperf.tar.gz",here/name/"raw-aiperf.tar.gz",expected)
                print(f"{name} raw archive verified {expected}",flush=True)
        if "workloads" in known and "cleanup.json" in known:
            cmd = f"cd {shlex.quote(str(remote))} && tar -I 'gzip -1' -cf open-workloads.tar.gz workloads && sha256sum open-workloads.tar.gz"
            i,o,e=connection.exec_command(cmd,timeout=120)
            value=o.readline().split()
            if o.channel.recv_exit_status()==0 and value:
                get_file(connection,remote/"open-workloads.tar.gz",here/"open-workloads.tar.gz",value[0])
        return arms
