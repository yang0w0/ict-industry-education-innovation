"""Compare exact dense cosine scores on an already scope-filtered corpus."""

import argparse
from contextlib import ExitStack, contextmanager
import ctypes as ct
import json
import os
from pathlib import Path
from threading import get_ident
from time import perf_counter_ns

import numpy as np


def checked(dll, name, *argument_types):
    call = getattr(dll, name)
    call.argtypes = argument_types
    call.restype = ct.c_int

    def invoke(*arguments):
        status = call(*arguments)
        if status:
            raise RuntimeError(f"{name} returned {status}")

    return invoke


@contextmanager
def resident_dot(vectors, max_queries, *, library_dir, device):
    """Keep one corpus on the selected GPU for a single-threaded caller."""
    if (vectors.ndim != 2 or not all(vectors.shape) or vectors.dtype != np.float32
            or not vectors.flags.c_contiguous or not 1 <= max_queries <= 64):
        raise ValueError("Expected a contiguous float32 corpus and a batch capacity in 1..64")
    ptr, size, integer, scalar = ct.c_void_p, ct.c_size_t, ct.c_int, ct.c_float
    rows, dimensions = vectors.shape
    with ExitStack() as stack:
        if os.name == "nt":
            stack.enter_context(os.add_dll_directory(str(library_dir)))
            runtime = ct.WinDLL(str(library_dir / "cudart64_12.dll"))
            blas = ct.WinDLL(str(library_dir / "cublas64_12.dll"))
        else:
            runtime = ct.CDLL(str(library_dir / "libcudart.so.12"))
            blas = ct.CDLL(str(library_dir / "libcublas.so.12"))

        checked(runtime, "cudaSetDevice", integer)(device)
        malloc = checked(runtime, "cudaMalloc", ct.POINTER(ptr), size)
        free = checked(runtime, "cudaFree", ptr)
        copy = checked(runtime, "cudaMemcpy", ptr, ptr, size, integer)
        handle = ptr()
        checked(blas, "cublasCreate_v2", ct.POINTER(ptr))(ct.byref(handle))
        stack.callback(checked(blas, "cublasDestroy_v2", ptr), handle)
        pedantic_math = 2
        checked(blas, "cublasSetMathMode", ptr, integer)(handle, pedantic_math)
        gemm = checked(blas, "cublasSgemm_v2", ptr, integer, integer, integer,
                       integer, integer, ct.POINTER(scalar), ptr, integer, ptr,
                       integer, ct.POINTER(scalar), ptr, integer)

        def allocate(nbytes):
            address = ptr()
            malloc(ct.byref(address), nbytes)
            stack.callback(free, address)
            return address

        device_vectors = allocate(vectors.nbytes)
        device_queries = allocate(max_queries * dimensions * vectors.itemsize)
        device_scores = allocate(max_queries * rows * vectors.itemsize)
        host_to_device, device_to_host = 1, 2
        copy(device_vectors, vectors.ctypes.data, vectors.nbytes, host_to_device)
        alpha, beta = scalar(1), scalar(0)
        open_context, owner = True, get_ident()

        def score(queries):
            if not open_context or owner != get_ident():
                raise RuntimeError("CUDA scores require the active owning thread")
            if (queries.ndim != 2 or not 0 < len(queries) <= max_queries
                    or queries.shape[1] != dimensions or queries.dtype != np.float32
                    or not queries.flags.c_contiguous):
                raise ValueError("Queries must be contiguous float32 rows within the batch capacity")
            scores = np.empty((len(queries), rows), dtype=np.float32)
            copy(device_queries, queries.ctypes.data, queries.nbytes, host_to_device)
            # Row-major vectors and queries are transpose views in cuBLAS.
            gemm(handle, 1, 0, rows, len(queries), dimensions, ct.byref(alpha),
                 device_vectors, dimensions, device_queries, dimensions,
                 ct.byref(beta), device_scores, rows)
            copy(scores.ctypes.data, device_scores, scores.nbytes, device_to_host)
            return scores

        try:
            yield score
        finally:
            open_context = False


def normalized_rows(values):
    matrix = np.array(values, dtype=np.float32, order="C", copy=True)
    if matrix.ndim != 2 or not all(matrix.shape) or not np.isfinite(matrix).all():
        raise ValueError("Expected a nonempty two-dimensional finite vector matrix")
    lengths = np.linalg.norm(matrix.astype(np.float64), axis=1)
    if np.any(lengths == 0):
        raise ValueError("Cosine scores require nonzero vector rows")
    matrix /= lengths[:, None]
    return matrix


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cuda-library-dir", type=Path, required=True)
    parser.add_argument("--input", type=Path, help="NPZ with prefiltered vectors and query matrices")
    parser.add_argument("--device", type=int, default=0)
    parser.add_argument("--repeats", type=int, default=220)
    args = parser.parse_args()
    if not 1 <= args.repeats <= 10_000:
        parser.error("--repeats must be within 1..10000")
    if args.input is None:
        rng = np.random.default_rng(20261118)
        vectors = normalized_rows(rng.normal(size=(20_000, 512)))
        queries = normalized_rows(rng.normal(size=(16, 512)))
    else:
        with np.load(args.input, allow_pickle=False) as sample:
            vectors = normalized_rows(sample["vectors"])
            queries = normalized_rows(sample["queries"])
    if vectors.shape[1] != queries.shape[1] or len(queries) > 64:
        parser.error("Query width must match the corpus width and each batch supports at most 64 queries")

    transpose = vectors.T
    cpu_ms, gpu_ms = [], []
    with resident_dot(vectors, len(queries), library_dir=args.cuda_library_dir.resolve(strict=True),
                      device=args.device) as score_gpu:
        reference = queries @ transpose
        for _ in range(12):
            measured = score_gpu(queries)
        for iteration in range(args.repeats):
            phases = [(cpu_ms, lambda: queries @ transpose), (gpu_ms, lambda: score_gpu(queries))]
            if iteration % 2:
                phases.reverse()
            for times, operation in phases:
                started = perf_counter_ns()
                operation()
                times.append((perf_counter_ns() - started) / 1_000_000)

    top = min(10, len(vectors))
    cpu_order = np.argsort(-reference, axis=1, kind="stable")[:, :top]
    gpu_order = np.argsort(-measured, axis=1, kind="stable")[:, :top]
    report = dict(input_type="synthetic" if args.input is None else "npz",
                  vectors=len(vectors), queries=len(queries),
                  dimensions=vectors.shape[1], device=args.device,
                  cpu_p50_p99_ms=np.quantile(cpu_ms, [0.50, 0.99]).tolist(),
                  cuda_p50_p99_ms=np.quantile(gpu_ms, [0.50, 0.99]).tolist(),
                  top_k=top, top_k_identical=bool(np.array_equal(cpu_order, gpu_order)),
                  max_absolute_error=float(np.max(np.abs(reference - measured))))
    print(json.dumps(report, allow_nan=False))
    if not report["top_k_identical"] or report["max_absolute_error"] > 2e-6:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
