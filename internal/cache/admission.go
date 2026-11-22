package cache

import "sync"

// L1AdmissionOptions controls the bounded TinyLFU-style admission gate in
// front of L1. It is intentionally separate from eviction: LRU still decides
// which resident is oldest, while this gate decides whether an L2 item is
// valuable enough to displace that resident.
type L1AdmissionOptions struct {
	// Enabled keeps the legacy write-through behaviour when false. It is useful
	// as an ablation baseline.
	Enabled bool
	// MinFrequency is the minimum recent estimated frequency required before an
	// entry can be copied from L2 into L1.
	MinFrequency int
	// Counters is the number of counters in each Count-Min Sketch row. Memory is
	// bounded by four rows times this value; it never grows with request keys.
	Counters int
	// ResetAfter is the number of observed cacheable accesses after which all
	// counters are halved, so old hotspots gradually lose admission priority.
	ResetAfter int
}

// DefaultL1AdmissionOptions returns the conservative production defaults.
func DefaultL1AdmissionOptions() L1AdmissionOptions {
	return L1AdmissionOptions{
		Enabled:      true,
		MinFrequency: 2,
		Counters:     16 * 1024,
		ResetAfter:   100_000,
	}
}

// tinyLFU is a bounded Count-Min Sketch with periodic aging. The mutex covers
// a small fixed-size array only; unlike a map[Key]count it cannot grow under a
// one-time scan workload.
type tinyLFU struct {
	mu         sync.Mutex
	counters   []uint16
	width      int
	resetAfter int
	accesses   int
}

const tinyLFURows = 4

func newTinyLFU(opts L1AdmissionOptions) *tinyLFU {
	opts = normalizeL1AdmissionOptions(opts)
	if !opts.Enabled {
		return nil
	}
	return &tinyLFU{
		counters:   make([]uint16, tinyLFURows*opts.Counters),
		width:      opts.Counters,
		resetAfter: opts.ResetAfter,
	}
}

func normalizeL1AdmissionOptions(opts L1AdmissionOptions) L1AdmissionOptions {
	defaults := DefaultL1AdmissionOptions()
	if opts.MinFrequency <= 0 {
		opts.MinFrequency = defaults.MinFrequency
	}
	if opts.Counters <= 0 {
		opts.Counters = defaults.Counters
	}
	if opts.ResetAfter <= 0 {
		opts.ResetAfter = defaults.ResetAfter
	}
	return opts
}

// Increment records one cacheable lookup and returns the post-increment
// estimate. Count-Min overestimation is acceptable here: it can admit a few
// extra entries, but never affects response correctness.
func (s *tinyLFU) Increment(key string) int {
	if s == nil {
		return 0
	}
	s.mu.Lock()
	defer s.mu.Unlock()

	h := fnv1a64(key)
	min := int(^uint16(0))
	for row := 0; row < tinyLFURows; row++ {
		idx := tinyLFUIndex(h, row, s.width)
		if s.counters[idx] < ^uint16(0) {
			s.counters[idx]++
		}
		if n := int(s.counters[idx]); n < min {
			min = n
		}
	}

	s.accesses++
	if s.accesses >= s.resetAfter {
		for i := range s.counters {
			s.counters[i] >>= 1
		}
		s.accesses = 0
		// Return the post-aging estimate, otherwise a candidate right on the
		// boundary can be admitted using a value no longer present in the sketch.
		min = s.estimateLocked(key)
	}
	return min
}

func (s *tinyLFU) Estimate(key string) int {
	if s == nil {
		return 0
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.estimateLocked(key)
}

func (s *tinyLFU) estimateLocked(key string) int {
	h := fnv1a64(key)
	min := int(^uint16(0))
	for row := 0; row < tinyLFURows; row++ {
		idx := tinyLFUIndex(h, row, s.width)
		if n := int(s.counters[idx]); n < min {
			min = n
		}
	}
	return min
}

func (s *tinyLFU) Reset() {
	if s == nil {
		return
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	clear(s.counters)
	s.accesses = 0
}

func fnv1a64(v string) uint64 {
	const (
		offset = 14695981039346656037
		prime  = 1099511628211
	)
	h := uint64(offset)
	for i := 0; i < len(v); i++ {
		h ^= uint64(v[i])
		h *= prime
	}
	return h
}

func tinyLFUIndex(hash uint64, row, width int) int {
	return row*width + int(mix64(hash+uint64(row)*0x9e3779b97f4a7c15)%uint64(width))
}

func mix64(v uint64) uint64 {
	v ^= v >> 30
	v *= 0xbf58476d1ce4e5b9
	v ^= v >> 27
	v *= 0x94d049bb133111eb
	return v ^ (v >> 31)
}
