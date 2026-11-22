import ctypes.util
import json
import pathlib
import subprocess

out = {"binaries": {}, "libraries": {name: ctypes.util.find_library(name) for name in ["gomp", "stdc++", "jemalloc", "lzf", "lua5.1", "ssl", "atomic"]}}
for path in ["/usr/bin/redis-server", "/usr/bin/redis-cli", "/usr/bin/apt-get", "/usr/bin/apt-cache", "/usr/bin/dpkg-deb", "/usr/bin/gcc"]:
    out["binaries"][path] = pathlib.Path(path).exists()
if pathlib.Path("/usr/bin/apt-cache").exists():
    for args in [["policy", "redis-server"], ["depends", "redis-server"], ["show", "redis-server"]]:
        p = subprocess.run(["/usr/bin/apt-cache", *args], capture_output=True, text=True, timeout=30)
        out["apt_" + args[0]] = {"exit": p.returncode, "stdout": p.stdout[:6000], "stderr": p.stderr[-1000:]}
print(json.dumps(out), flush=True)
