# D52 ts1 隔离构建配方

本次核验限于读取。下面是四时间戳源码完成后的构建配方。共享头的类型布局、声明和内联实现保持一致时，最小范围为三个翻译单元。

## 输入与对象归属

- 源码固定为 b7626 `4974bf53cf14073c7b66e1151348156aabd42cb8`。将修改后的三个 `.cpp` 和试验专用头放在 `local-input/src`。原 CMake 的 include 顺序与定义保持原样。
- `server-http.cpp.o` 直接参与可执行文件链接。重编 `server-context.cpp.o` 和 `server-queue.cpp.o` 后，依原顺序与原 `server-task.cpp.o`、`server-common.cpp.o` 组装私有 `libserver-context.a`。原归档四个成员与独立对象的 SHA-256 逐一一致。
- 复用原 `server.cpp.o`、`server-models.cpp.o`、`libcommon.a`、`libcpp-httplib.a` 和六个 llama/ggml 共享库。HTTP 的 `index.html.gz.hpp` 和 `loading.html.hpp` 直接读取原构建目录。
- 共享头若改变类型布局、声明或内联实现，按 JSON 的 `.o.d` 依赖表扩大重编范围。`server-http.h` 和 `server-task.h` 各有四个对象引用。

## 命令与检查

这些命令假定短目录已建为 0700，试验源码已核验。先按 JSON 复核原对象、源文件和库的哈希，确认输出路径是新文件。

```bash
set -euo pipefail
umask 077
cd local-input/latency-loop-ts1
mkdir -m 700 -- obj tmp
export TMPDIR=local-input/tmp
/usr/bin/c++ -DGGML_BACKEND_SHARED -DGGML_SHARED -DGGML_USE_CPU -DGGML_USE_CUDA -DLLAMA_SHARED -DLLAMA_USE_HTTPLIB -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c/tools/server -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama-cuda-build/tools/server -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c/tools/server/../mtmd -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c/common/. -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c/common/../vendor -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c/src/../include -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c/ggml/src/../include -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c/tools/mtmd/. -O3 -DNDEBUG -Wmissing-declarations -Wmissing-noreturn -Wall -Wextra -Wpedantic -Wcast-qual -Wno-unused-function -Wno-array-bounds -Wextra-semi -o local-input/server-http.cpp.o -c local-input/server-http.cpp
/usr/bin/c++ -DGGML_BACKEND_SHARED -DGGML_SHARED -DGGML_USE_CPU -DGGML_USE_CUDA -DLLAMA_SHARED -DLLAMA_USE_HTTPLIB -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c/tools/server -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama-cuda-build/tools/server -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c/tools/server/../mtmd -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c/common/. -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c/common/../vendor -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c/src/../include -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c/ggml/src/../include -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c/tools/mtmd/. -O3 -DNDEBUG -fPIC -Wmissing-declarations -Wmissing-noreturn -Wall -Wextra -Wpedantic -Wcast-qual -Wno-unused-function -Wno-array-bounds -Wextra-semi -o local-input/server-context.cpp.o -c local-input/server-context.cpp
/usr/bin/c++ -DGGML_BACKEND_SHARED -DGGML_SHARED -DGGML_USE_CPU -DGGML_USE_CUDA -DLLAMA_SHARED -DLLAMA_USE_HTTPLIB -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c/tools/server -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama-cuda-build/tools/server -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c/tools/server/../mtmd -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c/common/. -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c/common/../vendor -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c/src/../include -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c/ggml/src/../include -I/root/autodl-tmp/routecache-two-per-gpu-20261117/llama.cpp-4974bf53c/tools/mtmd/. -O3 -DNDEBUG -fPIC -Wmissing-declarations -Wmissing-noreturn -Wall -Wextra -Wpedantic -Wcast-qual -Wno-unused-function -Wno-array-bounds -Wextra-semi -o local-input/server-queue.cpp.o -c local-input/server-queue.cpp
/usr/bin/ar qc local-input/libserver-context.a local-input/server-task.cpp.o local-input/server-queue.cpp.o local-input/server-common.cpp.o local-input/server-context.cpp.o
/usr/bin/ranlib local-input/libserver-context.a
/usr/bin/c++ -O3 -DNDEBUG local-input/server.cpp.o local-input/server-http.cpp.o local-input/server-models.cpp.o -o local-input/llama-server -Wl,-rpath,local-input/bin: local-input/libserver-context.a local-input/libcommon.a local-input/libcpp-httplib.a local-input/libmtmd.so.0.0.0 local-input/libllama.so.0.0.0 local-input/libggml.so.0.9.5 local-input/libggml-cpu.so.0.9.5 local-input/libggml-cuda.so.0.9.5 local-input/libggml-base.so.0.9.5
/usr/bin/readelf -d local-input/llama-server
/usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2 --list local-input/llama-server
```

所有新对象和临时文件均写入私有目录。链接保留原 CMake RUNPATH 和库顺序。加载器清单应解析到回执记录的 SONAME 和实际库路径。

## 磁盘和口径

- 按原尺寸估算，三个新对象、私有归档和新可执行文件共 12,817,962 字节。算上三份源码，保留产物约 12.41 MiB。补丁增量和 GCC/链接临时文件峰值待实测。
- `/usr/bin/c++` 为 GCC 11.4.0，binutils 为 2.38。七个服务器对象的原依赖文件均可读，原 CUDA 库和实际 SONAME 解析已核对。
- cl1 第 96 次请求的前一批 465 tokens decode 墙钟为 263.62 ms，调用线程 CPU 时间为 261.92 ms。这些值来自完整调用。四时间戳用于继续定位该调用内部时间。
- 完整参数、编译器及库 SHA-256、头文件权限和盘余量见同目录 `reranker-ts1-build-preflight.safe.json`。
