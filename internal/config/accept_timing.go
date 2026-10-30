package config

import (
	"errors"
	"fmt"
	"time"
)

// AcceptTimingConfig 打开「Accept 返回之前」的入口观测层。
//
// 缺省关闭。关闭时不创建监听器包装、不采样内核 accept 队列深度、
// 不往访问日志里多写任何字段，因此对既有行为逐位不变。
//
// 为什么单独一个开关而不是复用 latency_phases：两者的取样对象不同。
// latency_phases 观测的是**一条请求**在网关内的时间构成；
// accept_timing 观测的是**一次连接**在被应用取走之前的那段窗口。
// 后者不依赖请求是否到达（连接可能建立了却从未发请求），
// 因此必须是独立的一层，不能挂在请求级开关下面。
type AcceptTimingConfig struct {
	// Enabled 是否开启 Accept 前窗口观测。
	Enabled bool `yaml:"enabled"`
	// Capacity 是每类样本的环形缓冲大小。0 表示使用 4096。
	Capacity int `yaml:"capacity"`
	// BacklogSampleIntervalMS 是内核 accept 队列深度的采样间隔（毫秒）。
	// 0 表示使用 100；小于 0 视为配置错误。
	BacklogSampleIntervalMS int `yaml:"backlog_sample_interval_ms"`
}

// accept_timing 的缺省值。
//
// 放在 M0 而不是 M11：铁律 6 要求可调参数只从 config.Config 读，
// 缺省值也属于配置语义的一部分。
const (
	DefaultAcceptTimingCapacity                = 4096
	DefaultAcceptTimingBacklogSampleIntervalMS = 100
)

// EffectiveCapacity 返回样本环形缓冲的生效大小。
func (c AcceptTimingConfig) EffectiveCapacity() int {
	if c.Capacity <= 0 {
		return DefaultAcceptTimingCapacity
	}
	return c.Capacity
}

// EffectiveBacklogSampleInterval 返回内核 accept 队列深度的采样间隔。
//
// 间隔为 0 时返回 0，表示**不采样**：调用方据此跳过内核队列探针，
// 而不是悄悄按某个默认值去读 /proc。
func (c AcceptTimingConfig) EffectiveBacklogSampleInterval() time.Duration {
	if c.BacklogSampleIntervalMS <= 0 {
		return 0
	}
	return time.Duration(c.BacklogSampleIntervalMS) * time.Millisecond
}

// ValidateAcceptTiming 校验 Accept 前观测配置。
func (c *Config) ValidateAcceptTiming() []error {
	if c == nil {
		return nil
	}
	var errs []error
	at := c.Metrics.AcceptTiming
	if at.Capacity < 0 {
		errs = append(errs, errors.New("metrics.accept_timing.capacity 不能为负数"))
	}
	if at.BacklogSampleIntervalMS < 0 {
		errs = append(errs, errors.New("metrics.accept_timing.backlog_sample_interval_ms 不能为负数"))
	}
	return errs
}

// AcceptTimingEnabled 返回是否开启 Accept 前窗口观测。
func (c *Config) AcceptTimingEnabled() bool {
	if c == nil {
		return false
	}
	return c.Metrics.AcceptTiming.Enabled
}

// String 给出配置摘要（不含任何凭据）。
func (c AcceptTimingConfig) String() string {
	if !c.Enabled {
		return "off(accept_timing_disabled)"
	}
	return fmt.Sprintf("on(capacity=%d,backlog_sample_interval_ms=%d)",
		c.EffectiveCapacity(), c.BacklogSampleIntervalMS)
}
