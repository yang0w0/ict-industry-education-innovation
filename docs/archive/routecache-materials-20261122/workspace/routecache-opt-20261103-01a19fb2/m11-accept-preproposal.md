# M11 Accept preproposal

Status: read-only review; no admitted optimization candidate. Owner writes only this file. No service, load, source/config/Mock/client change or tests. M8 v7 and dirty main remain untouched. This is not admission or performance acceptance.

## Scope

Read AGENTS.md, INTERFACES task routing, api.md and gateway.md contracts. Business implementation reads stayed in internal/api; local Go standard library was separately reviewed. Current HEAD: 2c4bdebb1a6efdbe46070e05ae35f86b4d6475ac. Source review alone does not establish the frozen executable's provenance.

## M11 source findings

Paths below are relative to the integration checkout's internal/api/:
- accept_timing.go:324-348 calls underlying Accept before taking l.mu. After return: lastReturn lock, counter lock, two bounded ring locks and small object allocations. No lock spans underlying Accept; no sort, logging, network I/O or request handling occurs there.
- ingress_timing.go:31-59 runs synchronously in ConnContext: clock allocation/time sample, one ring add, sync.Map.Store and context.WithValue. StateNew returns at :66-67; StateActive uses a per-connection lock at :69-75. Handler timing consumption runs later in the connection goroutine (:81-110).
- accept_timing.go:100-110 copies ring data under lock and sorts after unlocking. Backlog interval is zero in 001; no sampler work occurs. Windows queue telemetry is unsupported, not an observed empty queue.
- server.go:187-194 constructs AcceptTiming only when enabled. Removing optional observation work cannot explain an uninstrumented run without verifying its switches.

## Go 1.27.1 Windows path

Paths below are relative to local toolchain src/:
- net/http/server.go:3551,3572-3581: serial Accept -> synchronous ConnContext -> newConn -> StateNew -> go c.serve. StateNew calls trackConn (:1868; :3732-3742), briefly holding Server.mu; its magnitude is unmeasured separately.
- internal/poll/fd_windows.go:1133-1148 holds exclusive readLock through acceptOne; fd_mutex.go:125-156 serializes competing readers. Multiple Accept goroutines on one TCPListener cannot provide simultaneous AcceptEx calls.
- Each default accept includes WSASocket, zero-receive-length AcceptEx, SO_UPDATE_ACCEPT_CONTEXT, IOCP/address setup, TCP_NODELAY and keepalive settings (net/sock_windows.go:20; internal/poll/fd_windows.go:1112,1122,1141; net/fd_windows.go:213-227; net/tcpsock.go:289-302). These steps are not established waste.
- net/sock_windows.go:13-17 passes SOMAXCONN; syscall/types_windows.go:649 defines 0x7fffffff. Windows selects a reasonable maximum; fixed backlog 128 is unjustified.
- net/http/server.go:3556-3566 backs off on temporary Accept errors. Closed 001 gateway.stderr.log.gz has zero "http: Accept error" occurrences (139 decoded characters).

## One hypothesis and current result

H11: synchronous M11 bookkeeping between underlying Accept calls materially delays issuing the next Accept; removing it would reduce connection tails.

Existing direct observable, per sample i:
  application_gap_i = gateway_accept_gap_ns_i - gateway_accept_wait_ns_i
This equals begin_i - end_(i-1), from the same server-local samples. It includes previous wrapper bookkeeping, entire ConnContext and net/http setup before the next call. Exclude the listener's first sample (gap is defined as zero). Subtract samples, never quantiles; missing stays missing. This does not measure work inside underlying Accept or separate kernel, socket setup and scheduling.

Bounded offline read of closed diagnostic-connection-001 gateway.stdout.log.gz: 1157 first-chat connection samples, distinct from 1153 business-joined connections. Differences: 1144 zero, 13 positive, 0 negative. Nearest-rank ms: P50=0, P90=0, P99=0.507, max=1.5211, mean=0.0079745. Quantized zero does not prove zero work. The first-listener sentinel is not identified by request-completion order; retain the exclusion rule for future reporting.

These limited results reject H11 as an evidenced explanation for the 500-1500 ms connection bands. They identify neither SYN retransmission, handshake completion nor kernel-queue residency. 001 remains failed/incomplete after debug401; its 500-second charge and invalid score status remain intact.

## Smallest next validation

Close planned 002 with unchanged frozen executable, existing Accept/phase switches, correct debug authentication and complete before/after captures. Recompute application_gap per observed first connection; report missing/sentinel exclusions, signed wallclock pairings and raw quantized zeros. Check Accept errors and source/binary/config binding. If small gaps persist, do not spend a performance candidate on moving these locks or adding Accept goroutines. No M11 production optimization is justified here; deeper Windows accept attribution needs separately scoped evidence.
