"""Read-only loaded-system-module export confirmation and audit closure."""
import ctypes
import json
import time
import winreg
from pathlib import Path
from pe_static import PE
from prepare_audit import read, save, sha, filemap

E = Path(__file__).resolve().parent
intake = read(E / "window-intake.json")
result = read(E / "static-audit-result.json")
assert time.monotonic() < intake["end_monotonic"]
kernel = ctypes.WinDLL("kernel32", use_last_error=True)
kernel.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
kernel.GetModuleHandleW.restype = ctypes.c_void_p
kernel.GetModuleFileNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint]
kernel.GetProcAddress.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
kernel.GetProcAddress.restype = ctypes.c_void_p
symbols = ["WaitOnAddress", "WakeByAddressAll", "WakeByAddressSingle"]
loaded = []
for name in ("kernel32.dll", "kernelbase.dll"):
    handle = kernel.GetModuleHandleW(name)
    assert handle
    buffer = ctypes.create_unicode_buffer(32768)
    assert kernel.GetModuleFileNameW(handle, buffer, len(buffer))
    path = Path(buffer.value)
    loaded.append(dict(module=name, actual_loaded_path=str(path), sha256=sha(path), machine=PE(path).machine,
         symbols=[dict(name=symbol, actual_GetProcAddress_present=bool(kernel.GetProcAddress(handle, symbol.encode())),
                       static_export_present=symbol in PE(path).exports()) for symbol in symbols]))
assert all(not symbol["actual_GetProcAddress_present"] and not symbol["static_export_present"] for symbol in loaded[0]["symbols"])
known = {}
with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\KnownDLLs", 0, winreg.KEY_READ) as key:
    for index in range(winreg.QueryInfoKey(key)[1]):
        name, value, kind = winreg.EnumValue(key, index)
        if isinstance(value, str) and value.lower() in ("kernel32.dll", "kernelbase.dll"):
            known[name] = value
assert "kernel32.dll" in (value.lower() for value in known.values())
result["loaded_system_export_confirmation"] = loaded
result["KnownDLLs_read_only"] = known
result["actual_missing_imports"] = dict(importer=result["test_binary"], DLL=loaded[0]["actual_loaded_path"],
    DLL_sha256=loaded[0]["sha256"], symbols=symbols,
    evidence="Race test PE import table requests these three names from kernel32; actual loaded System32 kernel32 GetProcAddress and static exports both lack all three")
result["loader_analysis"] = dict(status="SPECIFIC_MISSING_SYSTEM_DLL_EXPORTS_CONFIRMED_NO_AUTHORIZED_LOCAL_REPAIR",
    exact_pretest_status="0xc0000139", consistent_with_failure=True,
    limitation="Original failing process loader event was not captured; symbol-level evidence is from compiled retained binary and actual loaded system exports, not a reconstructed original loader trace",
    existing_other_module=loaded[1],
    repair_gate="NOT_SATISFIED: kernel32 is KnownDLL, so child PATH cannot substitute kernelbase or repair its export table; no matching authorized kernel32 runtime demonstrated",
    not_changed=["source", "test binary imports", "toolchain", "compiler DLLs", "system DLLs", "global PATH", "registry", "ACL", "security settings"],
    targeted_race="NOT_RUN_NO_PROVED_AUTHORIZED_REPAIR", data_race_result="UNKNOWN")
result["status"] = "RACE_UNKNOWN_MISSING_KERNEL32_EXPORTS_CONFIRMED_NO_SAFE_PATH_REPAIR"
result["targeted_race"] = "NOT_RUN"
result["original_pretest_failure_preserved"] = sha(E.parent / "build-validation.json") == intake["original_failed_receipt_sha256"]
assert result["original_pretest_failure_preserved"]
result["source_copy_unchanged"] = filemap(Path(intake["source_copy"])) == intake["full_source_pins"]
assert result["source_copy_unchanged"]
result["elapsed_seconds"] = time.monotonic() - intake["start_monotonic"]
result["within_240s"] = result["elapsed_seconds"] <= 240
result["window_state"] = "RETURNED"
result["no_remaining_owned_jobs"] = all(step["closure"]["job_after"]["active_processes"] == 0 and not step["closure"]["forced"] for step in result["steps"])
assert result["no_remaining_owned_jobs"]
save(E / "race-startup-audit-result.json", result)
save(E / "window-return.json", dict(state="RETURNED", status=result["status"], elapsed_seconds=result["elapsed_seconds"], within_240s=result["within_240s"], no_remaining_owned_jobs=True,
    targeted_race="NOT_RUN_NO_PROVED_AUTHORIZED_LOCAL_REPAIR", services_HTTP_C32_C256="NOT_RUN", next="Coordinator review; no automatic native continuation"))
save(E / "artifact-manifest.json", dict(files={p.relative_to(E).as_posix(): sha(p) for p in E.rglob("*") if p.is_file() and p.name != "artifact-manifest.json" and "__pycache__" not in p.parts},
    command_logs=[dict(name=s["name"], path=s["log"], sha256=s["log_sha256"], exit_code=s["exit_code"]) for s in result["steps"]], test_binary=result["test_binary"]))
print(json.dumps(dict(status=result["status"], loaded_modules=loaded, known_DLL=known, elapsed_seconds=result["elapsed_seconds"], within_240s=result["within_240s"], no_jobs=True)))
