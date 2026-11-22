# Private C256 timing diagnosis

M13-only diagnostic copy of the frozen shared-GPU simulator. The original source,
gateway, profile, capacity, timing cells and SSE payload remain unchanged.

`-iteration-trace PATH -iteration-trace-cap 50000` enables bounded per-GPU memory
records of planned wait, actual wait, planning and mutex/commit durations. Records
are written once after graceful shutdown. Default off adds no timers or records.
Request-stage logs gain same-process monotonic submit/admit/first-content/finish
offsets only while tracing. No prompt, answer, credential or GT is recorded.

The trace measures timer-return delay and lock/processing spans. It does not
identify OS ready-time causes or actual GPU utilization. No profile/capacity
optimization or formal performance acceptance is implied.
