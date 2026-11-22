package routing

import "time"

func (q *Queue) inputTier(tokens int) int {
	switch {
	case q.cfg.InputWeights[0] <= 0 || tokens < q.cfg.InputBuckets[0]:
		return 0
	case tokens < q.cfg.InputBuckets[1]:
		return 1
	default:
		return 2
	}
}

func (q *Queue) InputLane(class OutputClass, tokens int) QueryLane {
	if q.cfg.InputWeights[0] <= 0 {
		return LaneOf(class)
	}
	if q.inputTier(tokens) == 2 {
		return LaneLong
	}
	return LaneShort
}

// popWeighted uses unit dispatch costs and promotes one tier per aging interval.
func (q *Queue) popWeighted(blindGate bool) *queueWaiter {
	type position struct {
		items *[]*queueWaiter
		index int
		at    time.Time
	}
	var heads [3]position
	now := time.Now()
	pollDelay := time.Duration(q.cfg.RetryIntervalMS) * time.Millisecond
	aging := time.Duration(q.cfg.AgingMS) * time.Millisecond
	for _, items := range []*[]*queueWaiter{&q.short, &q.long} {
		for i, w := range *items {
			wait := now.Sub(w.enqueuedAt)
			if blindGate && wait < pollDelay {
				continue
			}
			tier := w.inputTier
			if aging > 0 {
				tier = max(0, tier-int(max(0, wait)/aging))
			}
			if heads[tier].items == nil || w.enqueuedAt.Before(heads[tier].at) {
				heads[tier] = position{items, i, w.enqueuedAt}
			}
		}
	}
	tier := q.inputCursor
	for range len(heads) {
		if heads[tier].items != nil {
			break
		}
		q.inputCredits[tier] = 0
		tier = (tier + 1) % len(heads)
	}
	q.inputCursor = tier
	pick := heads[tier]
	if pick.items == nil {
		return nil
	}
	if q.inputCredits[tier] == 0 {
		q.inputCredits[tier] = q.cfg.InputWeights[tier]
	}
	q.inputCredits[tier]--
	if q.inputCredits[tier] == 0 {
		q.inputCursor = (tier + 1) % len(heads)
	}
	items := *pick.items
	w := items[pick.index]
	copy(items[pick.index:], items[pick.index+1:])
	items[len(items)-1] = nil
	*pick.items = items[:len(items)-1]
	q.granted++
	q.lastGranted = w.lane
	if w.lane == LaneLong {
		q.longGranted++
	} else {
		q.shortGranted++
	}
	if tier < w.inputTier {
		q.agedGrants++
		if w.lane == LaneShort {
			q.shortAged++
		}
	}
	w.state = waiterDispatching
	return w
}
