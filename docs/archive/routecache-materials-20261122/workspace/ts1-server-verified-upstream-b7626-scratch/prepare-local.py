import json
from pathlib import Path
import runpy
import shutil
import tarfile

here = Path.cwd()
scratch = here / ".server-source"
build = runpy.run_path("build_server_ts1.py")
record = build["load_receipt"](Path("../../analysis/reranker-ts1-build-preflight.safe.json"))
assert build["sha"](scratch / "original.tar.gz") == "00f2d3d4cd19c01e83ecb555fdb2372094fde265d52c20e1726c3ce9acf01e5f"
tree = scratch / "tree"
with tarfile.open(scratch / "original.tar.gz", "r:gz") as files:
    for entry in files:
        path = Path(entry.name)
        name = Path(*path.parts[1:])
        if entry.isfile() and (
            path.suffix in (".h", ".hpp")
            or name.as_posix() in ("tools/server/public/index.html.gz", "tools/server/public/loading.html", "scripts/xxd.cmake")
        ):
            assert not name.is_absolute() and ".." not in name.parts
            output = tree / name
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(files.extractfile(entry).read())
names = build["TOUCHED"]
patched = build["patched_sources"]({n: (scratch / n).read_bytes().decode() for n in names},
                                  (here / "server-ts1.patch").read_bytes().decode())
src = tree / "tools/server"
for name in names:
    (src / name).write_bytes(patched[name].encode())
shutil.copyfile(here / "routecache_ts1_server.h", src / "routecache_ts1_server.h")
for name in ("index.html.gz", "loading.html"):
    blob = (src / "public" / name).read_bytes()
    var = name.replace(".", "_")
    payload = ",\n".join(",".join(hex(x) for x in blob[i:i+16]) for i in range(0, len(blob), 16))
    (src / (name + ".hpp")).write_text(f"unsigned char {var}[] = {{\n{payload}\n}};\nunsigned int {var}_len = {len(blob)};\n")
print("SHA-256-pinned independent b7626 headers and patched sources ready")
