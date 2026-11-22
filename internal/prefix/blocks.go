package prefix

import (
	"encoding/binary"
	"encoding/json"
	"math"
	"strconv"
	"time"
	"unicode/utf8"

	"github.com/cespare/xxhash/v2"
)

const maxPrefixBlocks = 256

type BlockChain struct {
	blocks []prefixBlock
	total  int
}

type prefixBlock struct {
	key   string
	runes int
}

// Blocks hashes normalized messages without splitting UTF-8 or concatenating
// across message boundaries. Hashes are chained and namespaced by engine model.
func (d *Directory) Blocks(normalized []byte, model string) BlockChain {
	if d == nil || d.blockRunes <= 0 || model == "" || !utf8.Valid(normalized) {
		return BlockChain{}
	}
	var messages []json.RawMessage
	if json.Unmarshal(normalized, &messages) != nil {
		return BlockChain{}
	}
	chain := BlockChain{blocks: make([]prefixBlock, 0, min(len(messages), maxPrefixBlocks))}
	prev := xxhash.Sum64String(model)
	h := xxhash.New()
	var header [9]byte
	for _, message := range messages {
		for len(message) > 0 {
			if len(chain.blocks) == maxPrefixBlocks {
				chain.total += utf8.RuneCount(message)
				break
			}
			end, count := 0, 0
			for end < len(message) && count < d.blockRunes {
				_, width := utf8.DecodeRune(message[end:])
				end += width
				count++
			}
			chain.total += count
			binary.LittleEndian.PutUint64(header[:8], prev)
			header[8] = 0
			if end == len(message) {
				header[8] = 1
			}
			h.Reset()
			_, _ = h.Write(header[:])
			_, _ = h.Write(message[:end])
			prev = h.Sum64()
			chain.blocks = append(chain.blocks, prefixBlock{"block:" + strconv.FormatUint(prev, 16), chain.total})
			message = message[end:]
		}
	}
	return chain
}

func (d *Directory) BlockMode() bool { return d != nil && d.blockRunes > 0 }

func (d *Directory) ObserveBlocks(chain BlockChain, instanceID string) {
	for _, block := range chain.blocks {
		d.Observe(block.key, instanceID)
	}
}

// BlockWeight evaluates the longest surviving prefix with the most recent KV
// pressure snapshot. A missing block never implies its shorter entries exist.
func (d *Directory) BlockWeight(chain BlockChain, instanceID string, kvUsage float64) float64 {
	if chain.total == 0 || instanceID == "" {
		return 0
	}
	ttl := d.ttl
	if d.adaptiveTTL && !math.IsNaN(kvUsage) {
		kvUsage = max(0, min(1, kvUsage))
		ttl = time.Duration(float64(ttl) * max(0.25, 1-0.75*kvUsage))
	}
	now := time.Now()
	d.lookups.Add(1)
	d.mu.RLock()
	defer d.mu.RUnlock()
	for i := len(chain.blocks) - 1; i >= 0; i-- {
		block := chain.blocks[i]
		at, ok := d.entries[block.key][instanceID]
		if !ok {
			continue
		}
		age := max(0, now.Sub(at))
		if age >= ttl {
			continue
		}
		d.hits.Add(1)
		return float64(block.runes) / float64(chain.total) * math.Exp(-float64(age)/float64(ttl))
	}
	return 0
}
