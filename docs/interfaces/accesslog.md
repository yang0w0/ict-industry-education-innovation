# 接口文档 · M1 结构化日志

## 职责与边界

负责**把一条结构化记录按 JSON 单行写出**，并按级别过滤。仅此而已。

本模块刻意不定义「有哪些日志字段」——字段的命名、含义与组装全部由调用方（主要是 M11 接入层）负责。这样新增一个日志字段不需要动 M1，也不会有两处定义漂移。

| 路径 | 允许读写 |
| --- | --- |
| `internal/accesslog/accesslog.go` | ✅ 本模块 |
| `internal/accesslog/*_test.go` | ✅ 本模块 |
| `internal/api/` | ❌ 调用方（组装字段在这里） |
| `internal/collector/` | ❌ 调用方 |
| `cmd/gateway/` | ❌ 调用方（构造 `Logger`） |
| 其他一切路径 | ❌ 越界 |

> **判断字段属于谁**：想问「这个字段叫什么名字、什么含义」→ 去问字段的组装方（`docs/interfaces/api.md`）。想问「级别怎么控、输出格式是什么、并发安全吗」→ 问本文档。

## 对外接口

### 级别

```go
type Level int

const (
    LevelDebug Level = iota // 0
    LevelInfo               // 1
    LevelWarn               // 2
    LevelError              // 3
)
```

| 接口 | 语义 |
| --- | --- |
| `ParseLevel(s string) Level` | 把配置字符串转级别。**未知字符串一律回落 `LevelInfo`**，不报错——配置里写错级别不应该让进程起不来 |
| `(Level) String() string` | 级别名。零值以外的未知值回落 `"info"` |

**过滤方向**：日志级别是「数值越大越严重」，输出的条件是 `level >= logger.level`。所以设置 `warn` 会输出 warn 与 error，不输出 info。

### `Logger`

| 接口 | 语义 |
| --- | --- |
| `New(out io.Writer, level Level) *Logger` | 创建日志器。**`out == nil` 时回落到 `os.Stdout`**（不是 `io.Discard`，也不是 panic） |
| `Default() *Logger` | 等价于 `New(os.Stdout, LevelInfo)` |
| `(Logger) Enabled(level Level) bool` | 该级别是否会被输出。**`l == nil` 时返回 false** |
| `(Logger) Log(level Level, msg string, fields map[string]any)` | 写一条 |
| `(Logger) Debug / Info / Warn / Error(msg string, fields map[string]any)` | `Log` 的便捷包装 |

### 输出格式

每条日志是**一行** JSON，字段顺序不保证（Go map 序列化顺序随机，解析方不得依赖顺序）：

```json
{"level":"info","msg":"gateway_started","ts":"2026-09-20T14:09:48.123456789+08:00","listen":"127.0.0.1:8080"}
```

| 字段 | 来源 | 说明 |
| --- | --- | --- |
| `ts` | M1 写入 | `time.RFC3339Nano` |
| `level` | M1 写入 | `debug` / `info` / `warn` / `error` |
| `msg` | 调用方入参 | 事件名，建议 snake_case |
| 其余 | 调用方 `fields` | 业务字段 |

**冲突规则**：调用方 `fields` 里若出现 `ts` / `level` / `msg`，**会覆盖 M1 写入的值**（先填 M1 的，再遍历 `fields` 覆盖）。不要在 `fields` 里用这三个键。

### 关键语义

| 语义 | 说明 |
| --- | --- |
| 并发安全 | ✅ `Logger` 内部用互斥锁保护一次写入，并发调用不会让两行交错 |
| 写入单位 | 一次 `Write` 调用写完整行（含换行符），因此输出流上永远是完整的行 |
| 序列化失败 | 若 `json.Marshal` 失败（例如 `fields` 里放了 `func` 或 `chan`），**降级写出一条固定的错误行**，不返回错误、不 panic、不丢主链路 |
| `nil` 接收者 | `Enabled` 对 `nil` 安全；其余方法在 `nil` 上会 panic。**约定：不装配日志器就传 `accesslog.Default()`，不要传 nil** |
| 副作用 | 只写 `out`。不读磁盘、不起 goroutine、不缓冲 |
| 刷新 | **不做任何缓冲与 flush**。若 `out` 是带缓冲的 `bufio.Writer`，调用方自己负责 flush |

### 运行时开关

M1 **没有**热切换级别的接口。级别在 `New` 时固定，`Logger.level` 不导出。需要改级别只有重启进程（改 `logging.level` 后重启）。

## 禁止事项

1. **不得在 M1 里定义业务字段名。** 不在 `accesslog` 包里出现 `request_id`、`cache_status`、`route_reason` 之类的常量。字段归调用方。
2. **不得改变已输出的字段名或格式。** `ts` / `level` / `msg` 以及「一行一 JSON」是日志采集侧（`tests/diag-timeseries.ps1` 等脚本会解析）依赖的契约。改它们属于破坏性变更。
3. **不得加缓冲或异步队列。** 本项目用「一次 Write 写完整行」保证压测期日志可读且不丢。异步队列会在进程被 kill 时丢日志，而排查死锁恰恰最需要最后的日志。
4. **不得在 M1 里做脱敏。** 脱敏是**写入方**的责任（谁组装字段谁脱敏，规则见铁律 8）。M1 无法知道哪个字段是密钥。
5. **不得让日志失败影响主链路。** 任何新增逻辑都必须保持「日志问题不返回错误」这一性质。

越界时应怎么办：需要新增日志字段 → 改 M11 的 `logAccess`（见 `docs/interfaces/api.md`），不需要动 M1。需要新的日志传输目标（例如同时写文件）→ 在本文档「变更记录」登记需求，由 M1 提供；调用方可以用 `New(io.MultiWriter(...))` 自行组合，这是 `io.Writer` 入参的既有能力，不需要改 M1。

## 变更记录

| 日期 | 变更 |
| --- | --- |
| 2026-09-27 | **M1 的契约本身无改动**（`Level`、`New` / `Log` / `Enabled` 语义、一行一 JSON 的输出格式、并发安全、无缓冲、不脱敏全部一字未改），记录本条只为与同批改动对齐：本轮 M11 的访问日志新增 19 个键（冻结 §1 的 `decode_observation` / `decode_observation_reason` / `tpot_pure_valid` / `tpot_caliber`；冻结 §2 的十个决策字段；冻结 §5 的四元组与 `guard_reason_text`；以及三个 `*_source` 来源标注），并由 `logAccess` 增加一次**幂等**的兜底（`finalizeDecodeCaliber`），保证**每一条**请求（含非流式、客户端取消、缓存回放、选点失败）都带 `tpot_caliber` + `tpot_pure_valid` + `decode_observation_reason`——"没有 TPOT 样本"这件事因此有了一个**可判定的原因**，而不是只能靠猜。**既有字段一字未改**（`tpot_ms` 仍是含网关排队的口径、`decode_ms` / `tpot_pure_ms` 的含义不变、算不出来时字段不存在而不是写 0）。**字段的命名、含义与组装仍全部归调用方（M11）**，因此完整字段表登记在 `docs/interfaces/api.md`，本文档按既有边界**不重复定义业务字段名**（禁止事项 1：在这里定义字段名会让同一个口径出现两处定义并必然漂移）。M1 侧不需要任何改动。 |
| 2026-09-26 | **M1 的契约本身无改动**（`Level`、`New` / `Log` / `Enable` 语义、一行一 JSON 的输出格式、并发安全、无缓冲、不脱敏全部一字未改），记录本条只为与同批改动对齐：本轮 M11 的访问日志新增两个字段 `decode_ms`（**纯解码**时长，毫秒，首 Token → 末 Token，已扣除网关排队等待）与 `tpot_pure_ms`（**纯解码** TPOT，毫秒/输出 Token），**只在算得出来时写入**（输出 Token 数 > 1 且剥离排队后仍为正），算不出来时**字段不存在**而不是写 0——写 0 会把"测不出来"混进"解码耗时为零"；既有 `tpot_ms`（口径**含**网关排队）与 `queue_wait_ms` 的语义一字未改。**字段的命名、含义与组装仍全部归调用方（M11）**，因此字段表登记在 `docs/interfaces/api.md`，本文档按既有边界**不重复定义业务字段名**（禁止事项 1：在这里定义字段名会让同一个口径出现两处定义并必然漂移）。M1 侧不需要任何改动。 |
| 2026-09-20 | 首次编写。冻结契约：`Level` 四个级别与 `>=` 过滤语义；`New(nil, ...)` 回落 stdout；`fields` 中的 `ts`/`level`/`msg` 会覆盖 M1 写入的同名键；一行一 JSON（`ts` 用 RFC3339Nano）；`json.Marshal` 失败降级为固定错误行且不影响主链路；并发安全；无缓冲、无热切换级别、不做脱敏。 |
