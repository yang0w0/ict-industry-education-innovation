# Q02 helper revision, offline only

`mechanism_controller_v2.py` differs from sealed v1 only in importing/binding `mechanism_windows_v2.py`. The v2 Windows file changes only the inline console signal helper. Business requests, binaries, configuration, flag group, concurrency/count, fixture/cleanup failure policy and180s bounds remain unchanged.

The helper declares all WinAPI signatures. It logs original inherited handle, expected/actual creation FILETIME, liveness wait and PID, calls FreeConsole on itself before one AttachConsole attempt, and records each API result and immediately captured real WinError. It logs handler/signal/final detach results. A failed stage returns failure without retry or access to another process. The signal target still comes only from the inherited original owned handle.

Eight pure mocked tests passed (`python -X utf8 -B -m unittest test_mechanism_v2 -v`). They test detach order, simulated errors5/6/87, identity/liveness rejection, Free/Attach/handler/signal branches, explicit signatures, default no-execution and preserved v1/business code. These simulated codes do not identify Q01's actual Windows error. No new process, Job, console, socket or HTTP operation ran.

Q01 remains FAILED_OR_INCOMPLETE: OFF32 complete/lineage issues0, five helpers exit4, five services forced; ON32 not dispatched. Job active0, original Job handle closed and five ports FREE_AT_CHECK are retained in its cleanup. The v1 helper did not capture GetLastError, so the exact Q01 cause is UNKNOWN. The controller separately reported both PE Subsystem values3; this does not establish the missing error code.

The [AttachConsole documentation](https://learn.microsoft.com/en-us/windows/console/attachconsole) distinguishes an already attached caller from a target without a console. [FreeConsole](https://learn.microsoft.com/en-us/windows/console/freeconsole) detaches the caller. Those semantics motivate this revision; they are not retrospective proof of Q01's error.

Q02 must bind `mechanism-bindings-v2.json`, name the sole executor and use a new output directory and active full180s ticket. Frozen plan/config hashes remain unchanged. Do not reuse Q01 or retry it. Native behavior remains NOT_RUN until Q02 is authorized.
