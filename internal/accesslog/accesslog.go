// --- 模块边界声明 ---
// 模块: M1 结构化日志 (internal/accesslog/)
// 职责: 把一条结构化记录按 JSON 单行写出，并按级别过滤。
//       刻意不定义「有哪些日志字段」——字段的命名与组装归调用方。
// 允许修改: 本文件、internal/accesslog/ 下的文件。
// 禁止修改: 调用方（internal/api、internal/collector、cmd/gateway）；不得加缓冲或异步队列、不得做脱敏。
// 接口文档: docs/interfaces/accesslog.md
// 改接口时必须同步: docs/interfaces/accesslog.md 的「对外接口」与「变更记录」
// ---

// Package accesslog 提供请求级结构化日志。
//
// 网关的可观测性底线是"单请求可从入口追到后端"，因此每条请求日志都带
// request_id、模型、选中的后端实例、状态码与耗时。P1 阶段会在此基础上
// 追加路由决策原因（route_reason）与缓存状态（cache_status）。
package accesslog

import (
	"encoding/json"
	"io"
	"os"
	"sync"
	"time"
)

// Level 是日志级别。
type Level int

// 日志级别定义，数值越大越严重。
const (
	LevelDebug Level = iota
	LevelInfo
	LevelWarn
	LevelError
)

// ParseLevel 把配置字符串转换为级别。
func ParseLevel(s string) Level {
	switch s {
	case "debug":
		return LevelDebug
	case "warn":
		return LevelWarn
	case "error":
		return LevelError
	default:
		return LevelInfo
	}
}

// String 返回级别的可读名称。
func (l Level) String() string {
	switch l {
	case LevelDebug:
		return "debug"
	case LevelWarn:
		return "warn"
	case LevelError:
		return "error"
	default:
		return "info"
	}
}

// Logger 是并发安全的 JSON 行日志器。
type Logger struct {
	mu    sync.Mutex
	w     io.Writer
	level Level
}

// New 创建一个写入 out 的日志器。
func New(out io.Writer, level Level) *Logger {
	if out == nil {
		out = os.Stdout
	}
	return &Logger{w: out, level: level}
}

// Default 返回写入标准输出的 info 级日志器。
func Default() *Logger { return New(os.Stdout, LevelInfo) }

// Enabled 判断某级别是否会被输出。
func (l *Logger) Enabled(level Level) bool {
	return l != nil && level >= l.level
}

// Log 写入一条结构化日志。调用方通过 fields 传业务字段。
func (l *Logger) Log(level Level, msg string, fields map[string]any) {
	if !l.Enabled(level) {
		return
	}
	// 先组装再一次性写出，避免并发下多行交错。
	rec := make(map[string]any, len(fields)+3)
	rec["ts"] = time.Now().Format(time.RFC3339Nano)
	rec["level"] = level.String()
	rec["msg"] = msg
	for k, v := range fields {
		rec[k] = v
	}

	buf, err := json.Marshal(rec)
	if err != nil {
		// 结构化失败时退化为纯文本，绝不因为日志问题影响主链路。
		buf = []byte(`{"level":"error","msg":"accesslog marshal failed"}`)
	}
	buf = append(buf, '\n')

	l.mu.Lock()
	_, _ = l.w.Write(buf)
	l.mu.Unlock()
}

// Debug 输出 debug 级日志。
func (l *Logger) Debug(msg string, fields map[string]any) { l.Log(LevelDebug, msg, fields) }

// Info 输出 info 级日志。
func (l *Logger) Info(msg string, fields map[string]any) { l.Log(LevelInfo, msg, fields) }

// Warn 输出 warn 级日志。
func (l *Logger) Warn(msg string, fields map[string]any) { l.Log(LevelWarn, msg, fields) }

// Error 输出 error 级日志。
func (l *Logger) Error(msg string, fields map[string]any) { l.Log(LevelError, msg, fields) }
