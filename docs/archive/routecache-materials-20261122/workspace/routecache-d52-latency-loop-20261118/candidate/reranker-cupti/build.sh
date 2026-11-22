#!/usr/bin/env bash
set -euo pipefail

target=/usr/local/cuda-12.8/targets/x86_64-linux
include="$target/include"
lib="$target/lib"
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"

if [[ $# != 1 || $1 != /* || -e $1 || -L $1 ]]; then
    echo "Usage: bash build.sh /absolute/private/job/reranker-cupti.so (new file)" >&2
    exit 2
fi
output=$1
test -f "$include/cupti.h"
test -f "$include/cupti_activity.h"
test -f "$include/cupti_driver_cbid.h"
test -f "$include/cupti_runtime_cbid.h"
test "$(awk '$2=="CUPTI_API_VERSION"{print $3}' "$include/cupti_version.h")" = 26
test "$(readlink -f -- "$lib/libcupti.so")" = "$lib/libcupti.so.2025.1.1"

compile_extra=()
link_extra=()
receipt_extra=()
if [[ -n ${ROUTECACHE_CUPTI_LLAMA_SOURCE:-} ]]; then
    llama="$ROUTECACHE_CUPTI_LLAMA_SOURCE"
    header="$llama/include/llama.h"
    test "$(sha256sum < "$header" | cut -d ' ' -f1)" = f899b22227ac56c53fc4b0fadd16e54356d3faa034a7219aabaca2166ee5a465
    compile_extra=(-DROUTECACHE_LLAMA_CPU -I"$llama/include" -I"$llama/ggml/include")
    link_extra=(-ldl)
    receipt_extra=("$header" "$here/cupti_llama_cpu.inc")
fi

g++ -std=c++17 -O2 -fPIC -shared -pthread -Wall -Wextra \
    -I"$include" "${compile_extra[@]}" "$here/cupti_trace.cpp" -L"$lib" -Wl,-z,defs,-rpath,"$lib" \
    -l:libcupti.so.2025.1.1 "${link_extra[@]}" -o "$output"
sha256sum "$include/cupti.h" "$include/cupti_activity.h" "$include/cupti_version.h" \
    "$include/cupti_driver_cbid.h" "$include/cupti_runtime_cbid.h" \
    "$lib/libcupti.so.2025.1.1" "$here/cupti_trace.cpp" "${receipt_extra[@]}" "$output"
