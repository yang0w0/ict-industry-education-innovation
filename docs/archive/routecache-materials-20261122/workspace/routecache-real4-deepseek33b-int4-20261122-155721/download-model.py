from pathlib import Path
import hashlib, json, os, re, shutil, sys, time, urllib.error, urllib.request

root = Path(sys.argv[1])
model = Path(sys.argv[2])
part = model / "model.safetensors.part"
weight = model / "model.safetensors"
progress = root / "download-progress.json"
size = 17399444712
expected = "e00c3c6cab74a1d6fe9a267b47a75c58c6328a4b601700ad2243a27e77abc099"
url = "https://hf-mirror.com/TheBloke/deepseek-coder-33B-instruct-GPTQ/resolve/08372729d98dfc248f9531a412fe69e14e607027/model.safetensors?download=true"

def publish(state, current=0, **extra):
    tmp = progress.with_suffix(".new")
    tmp.write_text(json.dumps(dict(state=state, bytes_on_disk=current, bytes_total=size, unix=time.time(), **extra))+"\n")
    tmp.replace(progress)

if weight.exists():
    raise RuntimeError("Final model file already exists")
if shutil.disk_usage(model).free < size - (part.stat().st_size if part.exists() else 0):
    raise RuntimeError("Insufficient space for the model")
attempts = 0
last_update = 0.0
with part.open("ab", buffering=8*1024**2) as out:
    while (start := out.tell()) < size:
        end = min(size-1, start+256*1024**2-1)
        publish("downloading", start)
        request = urllib.request.Request(url, headers={"Range":f"bytes={start}-{end}", "User-Agent":"routecache-model-download/1.0","Accept-Encoding":"identity"})
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                matcher = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)",response.headers.get("Content-Range",""))
                if (response.status != 206 or not matcher or int(matcher[1]) != start or int(matcher[3]) != size):
                    raise RuntimeError("model range response did not match pinned length and offset")
                remaining = int(matcher[2])-start+1
                while remaining:
                    chunk = response.read(min(4*1024**2,remaining))
                    if not chunk:
                        raise EOFError("weight response ended early")
                    out.write(chunk)
                    remaining -= len(chunk)
                    if time.monotonic()-last_update > 4:
                        out.flush()
                        publish("downloading", out.tell())
                        last_update = time.monotonic()
            out.flush()
            attempts = 0
        except (urllib.error.URLError, TimeoutError, OSError, EOFError, RuntimeError) as e:
            out.flush()
            attempts += 1
            publish("retrying", out.tell(), attempt=attempts, error=type(e).__name__,
                    http_status=getattr(e,"code",None), detail=str(e)[:140])
            if attempts >= 10:
                raise
            time.sleep(min(25,2*attempts))
if part.stat().st_size != size:
    raise RuntimeError("Pinned download size mismatch")
publish("verifying",size)
with part.open("rb") as handle:
    digest = hashlib.file_digest(handle, "sha256").hexdigest()
if digest != expected:
    publish("digest_mismatch",size,sha256=digest)
    raise RuntimeError("Pinned weights digest mismatch")
part.replace(weight)
publish("verified",size,sha256=digest)
