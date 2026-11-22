"""Download one completed benchmark without logging binary data or credentials.

Use an already authenticated SSH client. Publish only hash-verified archives.
"""
import hashlib
import json
from pathlib import Path
import shlex

ROOT_FILES = ("preflight.json","deployment.json","stack.json","cleanup.json","final-cleanup.json",
              "runner.log","progress.jsonl","summary.json","ceiling-sweep.csv","workload-manifest.json",
              "download-progress.json","tokenizer-audit.log","download.log","model-metadata.json",
              "storage-preparation.json","chat-template.json","template-offline-check.json","targeted-reference.json",
              "targeted-preflight.json","closed-sweep.json","closed-sweep.csv","closed-plan.json","probe-references.json")
ARM_FILES = ("result.json","cache-before.json","cache-after.json","cache-anchor-texts.json","prefix-reset.json","arm-plan.json",
             "native-receipt.json","archive-sha256.json","requests-verified.csv","aiperf/profile_export_aiperf.json",
             "c64-live-evidence.json","warmup-results.json","warmup-retries.json","telemetry.jsonl",
             "l3-publications.jsonl","l3-persisted.jsonl","l3-audit.json")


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
        service_dirs = sorted(n for n in known if n == "services" or n.startswith("services-attempt-"))
        if "preflight" in known or "targeted-preflight" in known or service_dirs:
            members = [n for n in ("targeted-preflight", "targeted-preflight.json", "preflight", "preflight.json", "deployment.json", "stack.json",
                                   "runner.log", "runner-attempt-1.log", *service_dirs) if n in known]
            archive = "preflight-raw.tar.gz"
            paths = " ".join(map(shlex.quote, members))
            cmd = f"cd {shlex.quote(str(remote))} && tar -czf {archive} {paths} && sha256sum {archive}"
            _, out, err = connection.exec_command(cmd, timeout=45)
            value = out.readline().split()
            if out.channel.recv_exit_status() != 0 or not value:
                raise OSError(err.read().decode(errors="replace"))
            get_file(connection, remote / archive, here / archive, value[0])
            (here / "preflight-raw-sha256.json").write_text(
                json.dumps({archive: value[0]}, indent=2) + "\n", encoding="utf8"
            )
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
            if "raw-aiperf.tar.gz" not in available:
                for log in ("gateway.log","gateway.yaml","check-config.log","aiperf.log","aiperf-command.json"):
                    if log in available:
                        get_file(connection,remote/name/log,here/name/log)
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
